"""GUI BBox Coordinate Normalizer across VLM, logical, HiDPI, and virtual desktop spaces."""
from .core import (
    BBox,
    CoordinateError,
    CoordinateSpace,
    GroundingAuditReport,
    MonitorSpec,
    Point,
    audit_grounding_payload,
    bbox_center,
    bbox_iou,
    convert_bbox,
    convert_point,
    map_virtual_point_to_monitor,
)

__version__ = "0.1.0"
__all__ = [
    "BBox",
    "CoordinateError",
    "CoordinateSpace",
    "GroundingAuditReport",
    "MonitorSpec",
    "Point",
    "audit_grounding_payload",
    "bbox_center",
    "bbox_iou",
    "convert_bbox",
    "convert_point",
    "map_virtual_point_to_monitor",
]
