"""
VigiLens PDD — Object Detection  (v2 — delegates to core.tracker)

Public API is unchanged (detect(frame) → persons, bags) so server.py
needs no modifications.

Internally, this now uses the upgraded ObjectTracker which provides:
  • Per-class confidence thresholds (60% persons / 40% bags)
  • Temporal person verification (5-frame minimum)
  • ByteTrack re-ID stability
"""

import logging
import numpy as np

from core.tracker import ObjectTracker, TrackedObject
from typing import List, Dict, Tuple

logger = logging.getLogger("vigilens.detection")


class ObjectDetector:
    """
    Thin wrapper that adapts the new core.ObjectTracker output into
    the legacy dict format expected by server.py and ownership.py.

    Legacy format (person/bag dict):
        {
          "label":    str,
          "box":      (x1, y1, x2, y2),
          "center":   (cx, cy),
          "conf":     float,
          "track_id": int,
        }
    """

    def __init__(self, conf_threshold: float = 0.50):
        # conf_threshold is kept for API compatibility (used by /api/settings)
        # The new tracker uses per-class thresholds from config.py, but we
        # also honour the user's slider by patching config at runtime.
        import config
        self.conf_threshold = conf_threshold
        config.DETECTION_CONFIDENCE = conf_threshold

        self._tracker = ObjectTracker()
        logger.info("ObjectDetector (v2) initialised.")

    # ------------------------------------------------------------------
    # Public API — identical to original detection.py
    # ------------------------------------------------------------------

    def detect(self, frame: np.ndarray) -> Tuple[List[Dict], List[Dict]]:
        """
        Run tracking on *frame*.

        Returns:
            (persons, bags) — lists of legacy dicts compatible with
            ownership.py and server.py.
        """
        tracked: List[TrackedObject] = self._tracker.track(frame)

        persons = []
        bags    = []

        for obj in tracked:
            x1, y1, x2, y2 = map(int, obj.bbox)
            cx = (x1 + x2) // 2
            cy = (y1 + y2) // 2

            d = {
                "label":    obj.class_name.lower(),   # keep lowercase for compatibility
                "box":      (x1, y1, x2, y2),
                "center":   (cx, cy),
                "conf":     obj.conf if hasattr(obj, "conf") else obj.confidence,
                "track_id": obj.track_id,
                # Extra fields available to upgraded callers
                "_tracked": obj,                      # original TrackedObject
            }

            if obj.is_person:
                persons.append(d)
            else:
                bags.append(d)

        return persons, bags

    # ------------------------------------------------------------------
    # Settings hot-patch (called by /api/settings endpoint)
    # ------------------------------------------------------------------

    @property
    def conf_threshold(self) -> float:
        return self._conf_threshold

    @conf_threshold.setter
    def conf_threshold(self, value: float) -> None:
        self._conf_threshold = value
        import config
        config.DETECTION_CONFIDENCE = value