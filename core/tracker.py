"""
VigiLens PDD — YOLOv8 + ByteTrack Tracking  (v2 — ported from VIGILENS)

Improvements over the original PDD detection.py:
- Per-class confidence thresholds: stricter for persons (60%) to eliminate
  ghost detections (curtains, walls, reflections misclassified as people).
- Slightly permissive for bags (40%) so partially-occluded items aren't lost.
- Temporal person verification: a person track_id must appear in N consecutive
  frames before being treated as a real person.
- Typed TrackedObject dataclass for safe field access across the pipeline.
"""

import logging
import torch
import numpy as np
from collections import defaultdict
from dataclasses import dataclass
from typing import List, Dict

from ultralytics import YOLO
import config

logger = logging.getLogger("vigilens.core.tracker")


@dataclass
class TrackedObject:
    """Snapshot of a single tracked object at a given frame."""
    track_id:   int
    class_id:   int
    class_name: str
    confidence: float
    bbox:       tuple          # (x1, y1, x2, y2) — pixel coords, original frame scale
    is_person:  bool
    is_object:  bool           # True for bags (backpack / handbag / suitcase)


class ObjectTracker:
    """
    YOLOv8 + ByteTrack with false-positive mitigations.

    Public API
    ----------
    track(frame) → List[TrackedObject]
    reset()      — clear ByteTrack state without reloading weights
    """

    # Per-class confidence gates (applied AFTER YOLO's base gate)
    _PERSON_CONF_MIN  = config.PERSON_CONFIDENCE_THRESHOLD
    _OBJECT_CONF_MIN  = config.OBJECT_CONFIDENCE_THRESHOLD
    _PERSON_MIN_FRAMES = config.PERSON_TEMPORAL_FRAMES

    def __init__(self, model_path: str = None, tracker_config: str = None) -> None:
        self.model_path     = model_path     or config.MODEL_PATH
        self.tracker_config = tracker_config or config.TRACKER_CONFIG

        # YOLO's internal gate: keep it no higher than the most permissive
        # class threshold so lower-confidence bags aren't silently dropped.
        self.base_confidence = min(
            config.DETECTION_CONFIDENCE,
            self._PERSON_CONF_MIN,
            self._OBJECT_CONF_MIN,
        )
        self.imgsz      = config.FRAME_RESIZE_WIDTH
        self.device     = "cuda" if torch.cuda.is_available() else "cpu"
        self.use_half   = (self.device == "cuda")

        # track_id → consecutive frame count (temporal person verification)
        self._person_frame_counts: Dict[int, int] = defaultdict(int)
        self._first_frame_processed = False

        try:
            logger.info(
                f"Loading YOLOv8 model: {self.model_path} | "
                f"device={self.device} | base_conf={self.base_confidence:.2f}"
            )
            self.model = YOLO(self.model_path)
            self.model.to(self.device)
            logger.info("ObjectTracker initialised successfully.")
        except Exception as exc:
            logger.error(f"Failed to initialise tracker: {exc}")
            raise

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def track(self, frame: np.ndarray) -> List[TrackedObject]:
        """
        Run YOLO + ByteTrack on *frame* and return filtered results.

        Args:
            frame: BGR numpy array (original display-size frame).

        Returns:
            List[TrackedObject] — persons and bags that pass all filters.
        """
        try:
            results = self.model.track(
                frame,
                persist=True,
                tracker=self.tracker_config,
                conf=self.base_confidence,
                classes=config.TARGET_ALL_CLASSES,
                imgsz=self.imgsz,
                half=self.use_half,
                device=self.device,
                verbose=False,
            )
            if not self._first_frame_processed:
                logger.info("First frame processed successfully.")
                self._first_frame_processed = True
        except Exception as exc:
            logger.error(f"Tracker inference error: {exc}")
            return []

        if not results or not len(results[0].boxes) or results[0].boxes.id is None:
            return []

        boxes = results[0].boxes
        raw: List[TrackedObject] = []

        for i in range(len(boxes)):
            if boxes.id is None or i >= len(boxes.id):
                continue

            cls_id   = int(boxes.cls[i].item())
            track_id = int(boxes.id[i].item())
            conf     = float(boxes.conf[i].item())
            x1, y1, x2, y2 = boxes.xyxy[i].tolist()

            is_person = (cls_id == config.CLASS_PERSON)
            is_object = (cls_id in config.TARGET_OBJECT_CLASSES)

            # Per-class confidence gate
            if is_person and conf < self._PERSON_CONF_MIN:
                logger.debug(
                    f"[FP] Person track {track_id} dropped: "
                    f"conf {conf:.2f} < {self._PERSON_CONF_MIN}"
                )
                continue
            if is_object and conf < self._OBJECT_CONF_MIN:
                logger.debug(
                    f"[FP] Object ({config.CLASS_NAMES.get(cls_id)}) track {track_id} "
                    f"dropped: conf {conf:.2f} < {self._OBJECT_CONF_MIN}"
                )
                continue

            raw.append(TrackedObject(
                track_id=track_id,
                class_id=cls_id,
                class_name=config.CLASS_NAMES.get(cls_id, f"Class{cls_id}"),
                confidence=conf,
                bbox=(x1, y1, x2, y2),
                is_person=is_person,
                is_object=is_object,
            ))

        return self._apply_temporal_filter(raw)

    def reset(self) -> None:
        """Clear ByteTrack state without reloading model weights."""
        logger.info("Resetting tracker state (no model reload).")
        self._person_frame_counts.clear()
        self._first_frame_processed = False
        try:
            self.model.predictor = None   # forces ByteTrack re-init on next call
        except Exception as exc:
            logger.warning(f"Could not clear predictor ({exc}); reloading model.")
            self.model = YOLO(self.model_path)

    # ------------------------------------------------------------------
    # Private helpers
    # ------------------------------------------------------------------

    def _apply_temporal_filter(self, objects: List[TrackedObject]) -> List[TrackedObject]:
        """
        Suppress persons that have not been tracked for _PERSON_MIN_FRAMES
        consecutive frames.  Bags pass immediately (they don't cause FP
        ownership assignments that could suppress the abandonment timer).
        """
        current_person_ids = {o.track_id for o in objects if o.is_person}

        # Reset counters for persons no longer in frame
        for pid in set(self._person_frame_counts) - current_person_ids:
            self._person_frame_counts[pid] = 0

        # Increment counters for visible persons
        for obj in objects:
            if obj.is_person:
                self._person_frame_counts[obj.track_id] += 1

        result = []
        for obj in objects:
            if obj.is_person:
                frames_seen = self._person_frame_counts[obj.track_id]
                if frames_seen >= self._PERSON_MIN_FRAMES:
                    result.append(obj)
                else:
                    logger.debug(
                        f"[Temporal] Person {obj.track_id} suppressed "
                        f"({frames_seen}/{self._PERSON_MIN_FRAMES} frames)."
                    )
            else:
                result.append(obj)

        return result
