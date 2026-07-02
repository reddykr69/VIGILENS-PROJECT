# VigiLens PDD — utils package
from .geometry import (
    bbox_center, centroid_distance, bottom_center, bottom_distance,
    composite_distance, any_person_nearby, bbox_iou, bbox_area,
    normalize_bbox, is_center_region,
)

__all__ = [
    "bbox_center", "centroid_distance", "bottom_center", "bottom_distance",
    "composite_distance", "any_person_nearby", "bbox_iou", "bbox_area",
    "normalize_bbox", "is_center_region",
]
