"""
VigiLens PDD — Owner-Object Association  (v2 — ported from VIGILENS)

Key improvements over original ownership.py:
1. Composite distance (min of bottom_distance + centroid_distance) — works
   for bags on the floor AND bags held in hand / placed on a table.
2. Re-ID recovery: when the assigned owner's track ID is lost and the grace
   period expires, check if ANY nearby person can adopt the bag before
   releasing the association (handles ByteTrack re-ID after occlusion).
3. Grace period (20 frames) for owner disappearance — avoids false alerts
   from momentary occlusion.
4. `ever_associated` set so AbandonmentDetector can apply a stricter threshold
   for bags that were never claimed by a person.
"""

import logging
from dataclasses import dataclass
from typing import Dict, List, Optional, Set

import config
from utils.geometry import composite_distance
from core.tracker import TrackedObject

logger = logging.getLogger("vigilens.core.associator")

# Consecutive frames an owner may be absent before the association is released
GRACE_FRAMES = 20


@dataclass
class OwnershipRecord:
    object_track_id:     int
    owner_track_id:      int
    first_seen_frame:    int
    stable:              bool
    frames_associated:   int
    frames_owner_absent: int   = 0
    last_known_dist:     float = 0.0


class OwnerObjectAssociator:
    """
    Associates each detected bag with its nearest person (owner).

    Design goals
    ------------
    * One owner per bag (nearest-person assignment).
    * Sticky: once assigned, only released after GRACE_FRAMES of absence
      and a failed re-ID attempt.
    * Re-ID: after grace period, check if a new person is close enough
      to adopt the bag (handles ByteTrack track-ID change).
    * Exposes nearest_person_dist so AbandonmentDetector can apply a
      proximity safety-net independently of ownership.
    """

    def __init__(self) -> None:
        self.ownership_map:    Dict[int, OwnershipRecord] = {}
        self.nearest_person_dist: Dict[int, float]        = {}
        self.ever_associated:  Set[int]                   = set()

    # ------------------------------------------------------------------
    # Core update (called once per frame)
    # ------------------------------------------------------------------

    def update(
        self,
        persons: List[TrackedObject],
        objects: List[TrackedObject],
        frame_count: int,
    ) -> None:
        """Update all bag→person associations for the current frame."""
        active_object_ids: Set[int] = {obj.track_id for obj in objects}
        person_dict: Dict[int, TrackedObject] = {p.track_id: p for p in persons}

        # Compute nearest-person distance for every object (used independently
        # by AbandonmentDetector as a safety net regardless of ownership).
        self.nearest_person_dist.clear()
        for obj in objects:
            if persons:
                self.nearest_person_dist[obj.track_id] = min(
                    composite_distance(obj.bbox, p.bbox) for p in persons
                )
            else:
                self.nearest_person_dist[obj.track_id] = float("inf")

        for obj in objects:
            if obj.track_id in self.ownership_map:
                self._update_existing(obj, person_dict, persons, frame_count)
            else:
                self._assign_new_owner(obj, persons, frame_count)

        self._cleanup(active_object_ids)

    # ------------------------------------------------------------------
    # Public query methods
    # ------------------------------------------------------------------

    def get_owner(self, object_track_id: int) -> Optional[int]:
        rec = self.ownership_map.get(object_track_id)
        return rec.owner_track_id if rec else None

    def get_owner_distance(self, object_track_id: int) -> Optional[float]:
        rec = self.ownership_map.get(object_track_id)
        return rec.last_known_dist if rec else None

    def get_nearest_person_dist(self, object_track_id: int) -> float:
        return self.nearest_person_dist.get(object_track_id, float("inf"))

    def has_ever_been_associated(self, object_track_id: int) -> bool:
        return object_track_id in self.ever_associated

    def is_separated(self, object_track_id: int, persons: List[TrackedObject]) -> bool:
        """
        True when the bag is considered separated from its owner.
        Uses the grace counter so brief occlusion doesn't trigger a false alert.
        """
        rec = self.ownership_map.get(object_track_id)
        if rec is None:
            return True   # no known owner → treat as unattended
        return rec.frames_owner_absent >= GRACE_FRAMES

    def reset(self) -> None:
        self.ownership_map.clear()
        self.nearest_person_dist.clear()
        self.ever_associated.clear()

    # ------------------------------------------------------------------
    # Private helpers
    # ------------------------------------------------------------------

    def _update_existing(
        self,
        obj: TrackedObject,
        person_dict: Dict[int, TrackedObject],
        persons: List[TrackedObject],
        frame_count: int,
    ) -> None:
        record   = self.ownership_map[obj.track_id]
        owner_id = record.owner_track_id

        if owner_id in person_dict:
            dist = composite_distance(obj.bbox, person_dict[owner_id].bbox)
            record.last_known_dist = dist

            if dist < config.FAR_THRESHOLD:
                record.frames_associated   += 1
                record.frames_owner_absent  = 0
                if (record.frames_associated >= config.OWNERSHIP_LOCK_FRAMES
                        and not record.stable):
                    record.stable = True
                    logger.debug(
                        f"[Assoc] Bag {obj.track_id} ↔ Person {owner_id} "
                        f"STABLE after {record.frames_associated} frames."
                    )
            else:
                record.frames_owner_absent += 1
        else:
            record.frames_owner_absent += 1
            if record.frames_owner_absent >= GRACE_FRAMES:
                if not self._attempt_reid(obj, persons, frame_count):
                    logger.info(
                        f"[Assoc] Bag {obj.track_id}: owner #{owner_id} gone "
                        f"({record.frames_owner_absent} frames), no re-ID — releasing."
                    )
                    del self.ownership_map[obj.track_id]

    def _assign_new_owner(
        self,
        obj: TrackedObject,
        persons: List[TrackedObject],
        frame_count: int,
    ) -> None:
        nearest_id = None
        min_dist   = float("inf")
        for p in persons:
            d = composite_distance(obj.bbox, p.bbox)
            if d < min_dist:
                min_dist   = d
                nearest_id = p.track_id

        if nearest_id is not None and min_dist < config.PROXIMITY_THRESHOLD:
            self.ownership_map[obj.track_id] = OwnershipRecord(
                object_track_id=obj.track_id,
                owner_track_id=nearest_id,
                first_seen_frame=frame_count,
                stable=False,
                frames_associated=1,
                last_known_dist=min_dist,
            )
            self.ever_associated.add(obj.track_id)
            logger.info(
                f"[Assoc] Person #{nearest_id} → Bag #{obj.track_id} "
                f"(dist={min_dist:.0f}px)"
            )

    def _attempt_reid(
        self,
        obj: TrackedObject,
        persons: List[TrackedObject],
        frame_count: int,
    ) -> bool:
        """Try to find a nearby person to re-assign after the owner's ID changed."""
        nearest_id = None
        min_dist   = float("inf")
        for p in persons:
            d = composite_distance(obj.bbox, p.bbox)
            if d < min_dist:
                min_dist   = d
                nearest_id = p.track_id

        if nearest_id is not None and min_dist < config.PROXIMITY_THRESHOLD:
            old_owner = self.ownership_map[obj.track_id].owner_track_id
            self.ownership_map[obj.track_id] = OwnershipRecord(
                object_track_id=obj.track_id,
                owner_track_id=nearest_id,
                first_seen_frame=frame_count,
                stable=False,
                frames_associated=1,
                last_known_dist=min_dist,
            )
            logger.info(
                f"[Re-ID] Bag #{obj.track_id}: owner "
                f"#{old_owner} → #{nearest_id} (dist={min_dist:.0f}px)"
            )
            return True
        return False

    def _cleanup(self, active_object_ids: Set[int]) -> None:
        stale = [k for k in self.ownership_map if k not in active_object_ids]
        for k in stale:
            del self.ownership_map[k]
        stale_d = [k for k in self.nearest_person_dist if k not in active_object_ids]
        for k in stale_d:
            del self.nearest_person_dist[k]
        self.ever_associated -= (self.ever_associated - active_object_ids)
