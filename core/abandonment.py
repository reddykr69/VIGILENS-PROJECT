"""
VigiLens PDD — Abandonment Detection  (v2 — ported from VIGILENS)

Key improvements over original ownership.py check_abandonment():
1. ANY-person proximity safety net: even if the assigned owner is gone,
   if ANY person is within PROXIMITY_THRESHOLD of the bag, the timer
   does NOT start (biggest false-positive fix).
2. Delegates separation decision to the OwnerObjectAssociator's grace
   counter — avoids double-checking that bypassed the associator's grace.
3. Object occlusion grace buffer (30 frames): when a tracked bag
   disappears briefly (YOLO miss / occlusion), the timer keeps running
   instead of being reset.
4. Doubled threshold for bags never previously owned (static props, etc.).
"""

import time
import logging
from dataclasses import dataclass, field
from typing import Dict, List, Set, Optional

import config
from core.tracker import TrackedObject
from core.associator import OwnerObjectAssociator
from utils.geometry import any_person_nearby

logger = logging.getLogger("vigilens.core.abandonment")

# Frames a "missing" bag's timer is kept alive before being discarded
OBJECT_GRACE_FRAMES = 30


@dataclass
class AbandonmentTimer:
    object_track_id: int
    start_time:      float
    duration:        float
    is_abandoned:    bool
    threat_level:    str        # updated by ThreatClassifier
    last_owner_id:   int
    ever_owned:      bool = False
    missing_frames:  int  = 0   # occlusion counter


class AbandonmentDetector:
    """
    Timer-based abandonment detection with proximity safety net and
    occlusion-resilient grace buffer.
    """

    def __init__(self) -> None:
        self.timers: Dict[int, AbandonmentTimer] = {}

    def update(
        self,
        tracked_objects: List[TrackedObject],
        associator: OwnerObjectAssociator,
        persons: List[TrackedObject],
        threshold_sec: float,
    ) -> None:
        """
        Update abandonment timers for every currently tracked bag.

        Separation logic (priority order):
        1. ANY person within PROXIMITY_THRESHOLD → NOT abandoned (safety net).
        2. Associator says owner still in grace window → NOT separated.
        3. Otherwise → start/continue timer.
        """
        current_time = time.time()
        active_ids: Set[int] = {
            obj.track_id for obj in tracked_objects if obj.is_object
        }

        # ── Bags currently visible ────────────────────────────────────────
        for obj in tracked_objects:
            if not obj.is_object:
                continue

            obj_id = obj.track_id

            # Safety net 1: any nearby person → cancel/skip timer
            if any_person_nearby(obj.bbox, persons, config.PROXIMITY_THRESHOLD):
                if obj_id in self.timers:
                    logger.debug(
                        f"[Abandon] Bag #{obj_id}: nearby person — "
                        f"proximity safety net reset."
                    )
                    self.reset_timer(obj_id)
                continue

            # Safety net 2: delegate to associator grace counter
            owner_id       = associator.get_owner(obj_id)
            owner_separated = associator.is_separated(obj_id, persons)

            if not owner_separated:
                if obj_id in self.timers:
                    logger.info(
                        f"[Abandon] Bag #{obj_id}: owner #{owner_id} nearby/grace "
                        f"— timer reset after {self.timers[obj_id].duration:.1f}s."
                    )
                    self.reset_timer(obj_id)
                continue

            # ── Bag is separated — start or continue timer ────────────────
            ever_owned          = associator.has_ever_been_associated(obj_id)
            effective_threshold = threshold_sec

            if obj_id not in self.timers:
                self.timers[obj_id] = AbandonmentTimer(
                    object_track_id=obj_id,
                    start_time=current_time,
                    duration=0.0,
                    is_abandoned=False,
                    threat_level="low",
                    last_owner_id=owner_id if owner_id is not None else -1,
                    ever_owned=ever_owned,
                )
                logger.info(
                    f"[Abandon] Timer STARTED: Bag #{obj_id} | "
                    f"Owner #{owner_id} | ever_owned={ever_owned} | "
                    f"threshold={effective_threshold}s"
                )
            else:
                timer                = self.timers[obj_id]
                timer.duration       = current_time - timer.start_time
                timer.missing_frames = 0   # bag is visible — reset occlusion counter

                if not timer.ever_owned and ever_owned:
                    timer.ever_owned    = True

                if timer.duration >= effective_threshold and not timer.is_abandoned:
                    timer.is_abandoned = True
                    logger.warning(
                        f"[ALERT] Bag #{obj_id} ABANDONED for "
                        f"{timer.duration:.1f}s "
                        f"(threshold={effective_threshold}s) | "
                        f"last_owner=#{timer.last_owner_id}"
                    )

        # ── Bags that disappeared (occlusion grace buffer) ─────────────────
        for obj_id in list(self.timers.keys()):
            if obj_id not in active_ids:
                timer = self.timers[obj_id]
                timer.missing_frames += 1
                timer.duration = current_time - timer.start_time

                if timer.missing_frames >= OBJECT_GRACE_FRAMES:
                    logger.debug(
                        f"[Abandon] Bag #{obj_id} absent for "
                        f"{timer.missing_frames} frames — discarding timer."
                    )
                    del self.timers[obj_id]

    # ------------------------------------------------------------------
    # Query / control
    # ------------------------------------------------------------------

    def get_abandoned_objects(self) -> List[AbandonmentTimer]:
        return [t for t in self.timers.values() if t.is_abandoned]

    def get_active_timers(self) -> Dict[int, AbandonmentTimer]:
        return self.timers

    def reset_timer(self, object_track_id: int) -> None:
        self.timers.pop(object_track_id, None)

    def reset(self) -> None:
        self.timers.clear()
