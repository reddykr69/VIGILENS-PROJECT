"""
VigiLens PDD — Geometry Utilities

Bounding box math: IoU, centroid/bottom distance, composite proximity.
All coordinates are in pixel space unless noted otherwise.
"""

import math
import numpy as np
from typing import Tuple, List


# ---------------------------------------------------------------------------
# Basic bbox helpers
# ---------------------------------------------------------------------------

def bbox_center(bbox: Tuple[float, float, float, float]) -> Tuple[float, float]:
    """Return (cx, cy) — the centre point of a bounding box."""
    x1, y1, x2, y2 = bbox
    return ((x1 + x2) / 2.0, (y1 + y2) / 2.0)


def bottom_center(bbox: Tuple[float, float, float, float]) -> Tuple[float, float]:
    """Return the bottom-centre point (useful for ground-plane proximity)."""
    x1, y1, x2, y2 = bbox
    return ((x1 + x2) / 2.0, y2)


def bbox_area(bbox: Tuple[float, float, float, float]) -> float:
    """Area of a bounding box (0 if degenerate)."""
    return max(0.0, bbox[2] - bbox[0]) * max(0.0, bbox[3] - bbox[1])


def normalize_bbox(
    bbox: Tuple[float, float, float, float],
    frame_width: int,
    frame_height: int,
) -> Tuple[float, float, float, float]:
    """Normalise pixel bbox to (x, y, w, h) in [0, 1]."""
    x1, y1, x2, y2 = bbox
    return (
        x1 / frame_width,
        y1 / frame_height,
        (x2 - x1) / frame_width,
        (y2 - y1) / frame_height,
    )


# ---------------------------------------------------------------------------
# Distance metrics
# ---------------------------------------------------------------------------

def centroid_distance(
    bbox1: Tuple[float, float, float, float],
    bbox2: Tuple[float, float, float, float],
) -> float:
    """Euclidean distance between the centres of two bounding boxes."""
    cx1, cy1 = bbox_center(bbox1)
    cx2, cy2 = bbox_center(bbox2)
    return math.sqrt((cx1 - cx2) ** 2 + (cy1 - cy2) ** 2)


def bottom_distance(
    bbox1: Tuple[float, float, float, float],
    bbox2: Tuple[float, float, float, float],
) -> float:
    """
    Distance between the bottom-centre points of two bboxes.

    More robust than centroid distance for person–object association
    because bags on the floor appear near a person's feet, not their
    centroid.
    """
    bc1 = bottom_center(bbox1)
    bc2 = bottom_center(bbox2)
    return math.sqrt((bc1[0] - bc2[0]) ** 2 + (bc1[1] - bc2[1]) ** 2)


def composite_distance(
    bag_bbox: Tuple[float, float, float, float],
    person_bbox: Tuple[float, float, float, float],
) -> float:
    """
    Combined proximity metric for bag→person distance.

    Returns the **minimum** of:
    * ``bottom_distance``  — best for bags resting on the floor near feet
    * ``centroid_distance`` — best for bags held in hand / placed on tables

    This makes association robust to bag position regardless of context.
    """
    return min(
        bottom_distance(bag_bbox, person_bbox),
        centroid_distance(bag_bbox, person_bbox),
    )


# ---------------------------------------------------------------------------
# IoU
# ---------------------------------------------------------------------------

def bbox_iou(
    bbox1: Tuple[float, float, float, float],
    bbox2: Tuple[float, float, float, float],
) -> float:
    """Intersection-over-Union of two bounding boxes."""
    x1 = max(bbox1[0], bbox2[0])
    y1 = max(bbox1[1], bbox2[1])
    x2 = min(bbox1[2], bbox2[2])
    y2 = min(bbox1[3], bbox2[3])

    intersection = max(0.0, x2 - x1) * max(0.0, y2 - y1)
    area1 = bbox_area(bbox1)
    area2 = bbox_area(bbox2)
    union  = area1 + area2 - intersection

    return float(intersection / union) if union > 0 else 0.0


# ---------------------------------------------------------------------------
# Spatial queries
# ---------------------------------------------------------------------------

def is_center_region(
    bbox: Tuple[float, float, float, float],
    frame_width: int,
    frame_height: int,
    margin_ratio: float = 0.25,
) -> bool:
    """Return True if the bbox centre is in the middle area of the frame."""
    cx, cy = bbox_center(bbox)
    x_margin = frame_width  * margin_ratio
    y_margin = frame_height * margin_ratio
    return (
        x_margin <= cx <= frame_width  - x_margin and
        y_margin <= cy <= frame_height - y_margin
    )


def any_person_nearby(
    bag_bbox: Tuple[float, float, float, float],
    persons: list,           # List[TrackedObject] — need only .bbox
    threshold_px: float,
) -> bool:
    """
    Return True if ANY person is within *threshold_px* of the bag
    (uses composite_distance).

    Safety net used by AbandonmentDetector: even if the recorded owner
    is gone, don't start the timer while another person stands nearby.
    """
    for p in persons:
        if composite_distance(bag_bbox, p.bbox) < threshold_px:
            return True
    return False
