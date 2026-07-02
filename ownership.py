"""
VigiLens PDD — Ownership / Abandonment  (v2 — delegates to core)

Public API is mostly unchanged so server.py needs minimal modifications:
  - check_abandonment(bags, persons) → alerts list
  - abandoned_timers dict (bag_id → start_time) — still available
  - reset(bag_id=None, cooldown_seconds=30)

Internally uses:
  - core.OwnerObjectAssociator (composite distance + grace + re-ID)
  - core.AbandonmentDetector   (proximity safety net + occlusion buffer)

Alert dict now includes a "threat_level" field.
"""

import time
import logging
from typing import Dict, List, Optional

import config
from core.tracker import TrackedObject
from core.associator import OwnerObjectAssociator
from core.abandonment import AbandonmentDetector
from core.threat_classifier import ThreatClassifier

logger = logging.getLogger("vigilens.ownership")


def _dict_to_tracked(d: dict, is_person: bool) -> TrackedObject:
    """Convert a legacy server.py dict into a TrackedObject."""
    x1, y1, x2, y2 = d["box"]
    return TrackedObject(
        track_id   = d.get("track_id", -1),
        class_id   = config.CLASS_PERSON if is_person else config.CLASS_BACKPACK,
        class_name = d.get("label", "person" if is_person else "backpack"),
        confidence = d.get("conf", 0.5),
        bbox       = (float(x1), float(y1), float(x2), float(y2)),
        is_person  = is_person,
        is_object  = not is_person,
    )


class OwnershipTracker:
    """
    Drop-in replacement for the original OwnershipTracker.

    Wraps the new v2 associator + abandonment detector while exposing
    the same attributes server.py reads:
      - self.abandoned_timers  — {bag_id_str: start_timestamp}
      - check_abandonment()    — returns list of alert dicts
      - reset()                — clears all state
    """

    def __init__(
        self,
        distance_threshold: int = 200,
        time_threshold: int = 15,
    ) -> None:
        # Legacy attributes (used by server.py for settings)
        self.distance_threshold = distance_threshold
        self.time_threshold     = time_threshold

        # New v2 engine
        self._associator        = OwnerObjectAssociator()
        self._abandonment       = AbandonmentDetector()
        self._threat_classifier = ThreatClassifier()
        self._frame_count       = 0

        # Legacy dict still exposed for server.py (bag_id_str → start_time)
        self.abandoned_timers: Dict[str, float] = {}

        # Cooldown tracking (operator reset per-bag)
        self._cooldown_until: Dict[str, float] = {}

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def check_abandonment(
        self,
        bags: List[dict],
        persons: List[dict],
    ) -> List[dict]:
        """
        Update the tracking pipeline for one frame.

        Args:
            bags:    list of bag dicts from ObjectDetector.detect()
            persons: list of person dicts from ObjectDetector.detect()

        Returns:
            List of alert dicts for bags that are fully abandoned.
            Each dict: {
                "bag":          bag_dict,
                "elapsed":      float  (seconds),
                "distance":     float  (px, nearest person),
                "threat_level": str    ("low"|"medium"|"high"|"critical"),
            }
        """
        self._frame_count += 1

        # Convert to TrackedObject for the new core
        tracked_persons = [_dict_to_tracked(d, is_person=True)  for d in persons]
        tracked_bags    = [_dict_to_tracked(d, is_person=False) for d in bags]
        all_tracked     = tracked_persons + tracked_bags

        # Honour operator cooldowns — skip bags in cooldown
        active_bags = []
        for b, tb in zip(bags, tracked_bags):
            bag_id = self._bag_key(b)
            if time.time() < self._cooldown_until.get(bag_id, 0):
                continue
            active_bags.append((b, tb))

        filtered_tracked_bags = [tb for _, tb in active_bags]
        filtered_tracked = tracked_persons + filtered_tracked_bags

        # Update associator
        self._associator.update(tracked_persons, filtered_tracked_bags, self._frame_count)

        # Update abandonment detector
        self._abandonment.update(
            filtered_tracked,
            self._associator,
            tracked_persons,
            float(self.time_threshold),
        )

        # Sync legacy abandoned_timers dict for server.py
        self.abandoned_timers.clear()
        for obj_id, timer in self._abandonment.get_active_timers().items():
            bag_id_str = str(obj_id)
            self.abandoned_timers[bag_id_str] = timer.start_time

        # Build alert list for fully abandoned objects
        alerts = []
        for timer in self._abandonment.get_abandoned_objects():
            # Find the matching bag dict
            bag = next(
                (b for b, tb in active_bags if tb.track_id == timer.object_track_id),
                None,
            )
            if bag is None:
                continue

            threat_level = self._threat_classifier.classify(
                duration_sec=timer.duration,
                object_class_id=timer.object_track_id,
                num_persons=len(tracked_persons),
            )
            timer.threat_level = threat_level

            nearest_dist = self._associator.get_nearest_person_dist(timer.object_track_id)

            alerts.append({
                "bag":          bag,
                "elapsed":      timer.duration,
                "distance":     nearest_dist if nearest_dist != float("inf") else 9999.0,
                "threat_level": threat_level,
            })

        return alerts

    def reset(self, bag_id: Optional[str] = None, cooldown_seconds: int = 30) -> None:
        """
        Reset alerts. If bag_id is given, apply a per-bag cooldown so the
        same bag doesn't immediately re-trigger after operator dismissal.
        """
        if bag_id:
            self._cooldown_until[bag_id] = time.time() + cooldown_seconds
            # Reset the abandonment timer for this bag only
            try:
                obj_id = int(bag_id)
                self._abandonment.reset_timer(obj_id)
            except (ValueError, KeyError):
                pass
        else:
            self._associator.reset()
            self._abandonment.reset()
            self.abandoned_timers.clear()
            self._cooldown_until.clear()
            self._frame_count = 0

    # ------------------------------------------------------------------
    # Private helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _bag_key(bag: dict) -> str:
        tid = bag.get("track_id", -1)
        return str(tid) if tid != -1 else str(bag.get("box", ""))