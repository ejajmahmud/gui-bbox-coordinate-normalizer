"""Core coordinate conversion, HiDPI scaling, clamping, and multi-monitor routing."""
import math
from dataclasses import asdict, dataclass
from enum import Enum
from typing import Any, Dict, Iterable, List, Optional, Tuple


class CoordinateError(ValueError):
    """Raised when coordinate geometry, monitor metadata, or space names are invalid."""


class CoordinateSpace(str, Enum):
    """Supported GUI coordinate spaces."""

    NORM_1000 = "norm_1000"
    NORM_1 = "norm_1"
    LOGICAL_PX = "logical_px"
    PHYSICAL_PX = "physical_px"
    VIRTUAL_DESKTOP = "virtual_desktop"


@dataclass(frozen=True)
class MonitorSpec:
    """Display geometry in logical desktop coordinates and HiDPI device pixel ratio."""

    id: str
    x_offset: float
    y_offset: float
    logical_width: float
    logical_height: float
    dpr: float = 1.0

    def __post_init__(self) -> None:
        if not self.id or not isinstance(self.id, str):
            raise CoordinateError("Monitor id must be a non-empty string.")
        for val_name, val in (
            ("x_offset", self.x_offset),
            ("y_offset", self.y_offset),
            ("logical_width", self.logical_width),
            ("logical_height", self.logical_height),
            ("dpr", self.dpr),
        ):
            if not math.isfinite(val):
                raise CoordinateError(f"Monitor {val_name} must be finite.")
        if self.logical_width <= 0 or self.logical_height <= 0:
            raise CoordinateError("Monitor logical dimensions must be positive.")
        if self.dpr <= 0:
            raise CoordinateError("Monitor dpr must be positive.")

    @property
    def physical_width(self) -> float:
        return self.logical_width * self.dpr

    @property
    def physical_height(self) -> float:
        return self.logical_height * self.dpr

    def contains_virtual_point(self, x: float, y: float) -> bool:
        return (
            self.x_offset <= x < self.x_offset + self.logical_width
            and self.y_offset <= y < self.y_offset + self.logical_height
        )

    def to_dict(self) -> Dict[str, Any]:
        data = asdict(self)
        data["physical_width"] = self.physical_width
        data["physical_height"] = self.physical_height
        return data


@dataclass(frozen=True)
class Point:
    """2D coordinate point."""

    x: float
    y: float

    def __post_init__(self) -> None:
        if not (math.isfinite(self.x) and math.isfinite(self.y)):
            raise CoordinateError("Point coordinates must be finite numbers.")

    def to_dict(self) -> Dict[str, float]:
        return {"x": self.x, "y": self.y}


@dataclass(frozen=True)
class BBox:
    """Axis-aligned bounding box [x1, y1, x2, y2]."""

    x1: float
    y1: float
    x2: float
    y2: float

    def __post_init__(self) -> None:
        for val in (self.x1, self.y1, self.x2, self.y2):
            if not math.isfinite(val):
                raise CoordinateError("BBox coordinates must be finite numbers.")
        if self.x1 > self.x2 or self.y1 > self.y2:
            raise CoordinateError(f"Inverted BBox coordinates: ({self.x1}, {self.y1}, {self.x2}, {self.y2}).")

    @property
    def width(self) -> float:
        return self.x2 - self.x1

    @property
    def height(self) -> float:
        return self.y2 - self.y1

    @property
    def area(self) -> float:
        return self.width * self.height

    def to_dict(self) -> Dict[str, float]:
        return {"x1": self.x1, "y1": self.y1, "x2": self.x2, "y2": self.y2}


@dataclass(frozen=True)
class GroundingAuditReport:
    """Batch conversion summary for points and bounding boxes."""

    source_space: str
    target_space: str
    monitor_id: str
    clamped_count: int
    converted_boxes: List[Dict[str, Any]]
    converted_points: List[Dict[str, Any]]

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


def _coerce_space(space: Any) -> CoordinateSpace:
    if isinstance(space, CoordinateSpace):
        return space
    if isinstance(space, str):
        try:
            return CoordinateSpace(space)
        except ValueError as exc:
            raise CoordinateError(f"Unsupported coordinate space: {space}") from exc
    raise CoordinateError(f"Invalid coordinate space type: {type(space).__name__}")


def _space_bounds(space: CoordinateSpace, monitor: MonitorSpec) -> Tuple[float, float, float, float]:
    if space == CoordinateSpace.NORM_1000:
        return (0.0, 0.0, 1000.0, 1000.0)
    if space == CoordinateSpace.NORM_1:
        return (0.0, 0.0, 1.0, 1.0)
    if space == CoordinateSpace.LOGICAL_PX:
        return (0.0, 0.0, monitor.logical_width, monitor.logical_height)
    if space == CoordinateSpace.PHYSICAL_PX:
        return (0.0, 0.0, monitor.physical_width, monitor.physical_height)
    return (
        monitor.x_offset,
        monitor.y_offset,
        monitor.x_offset + monitor.logical_width,
        monitor.y_offset + monitor.logical_height,
    )


def _to_norm1(x: float, y: float, space: CoordinateSpace, monitor: MonitorSpec) -> Tuple[float, float]:
    if space == CoordinateSpace.NORM_1000:
        return (x / 1000.0, y / 1000.0)
    if space == CoordinateSpace.NORM_1:
        return (x, y)
    if space == CoordinateSpace.LOGICAL_PX:
        return (x / monitor.logical_width, y / monitor.logical_height)
    if space == CoordinateSpace.PHYSICAL_PX:
        return (x / monitor.physical_width, y / monitor.physical_height)
    return (
        (x - monitor.x_offset) / monitor.logical_width,
        (y - monitor.y_offset) / monitor.logical_height,
    )


def _from_norm1(nx: float, ny: float, space: CoordinateSpace, monitor: MonitorSpec) -> Tuple[float, float]:
    if space == CoordinateSpace.NORM_1000:
        return (nx * 1000.0, ny * 1000.0)
    if space == CoordinateSpace.NORM_1:
        return (nx, ny)
    if space == CoordinateSpace.LOGICAL_PX:
        return (nx * monitor.logical_width, ny * monitor.logical_height)
    if space == CoordinateSpace.PHYSICAL_PX:
        return (nx * monitor.physical_width, ny * monitor.physical_height)
    return (
        monitor.x_offset + nx * monitor.logical_width,
        monitor.y_offset + ny * monitor.logical_height,
    )


def _clamp(val: float, low: float, high: float) -> float:
    return max(low, min(high, val))


def convert_point(
    point: Point,
    src_space: CoordinateSpace,
    dst_space: CoordinateSpace,
    monitor: MonitorSpec,
    clamp: bool = True,
    round_ints: bool = False,
) -> Point:
    """Convert a Point from src_space to dst_space on the given monitor."""
    src = _coerce_space(src_space)
    dst = _coerce_space(dst_space)
    nx, ny = _to_norm1(point.x, point.y, src, monitor)
    tx, ty = _from_norm1(nx, ny, dst, monitor)
    if clamp:
        min_x, min_y, max_x, max_y = _space_bounds(dst, monitor)
        tx = _clamp(tx, min_x, max_x)
        ty = _clamp(ty, min_y, max_y)
    if round_ints:
        tx = float(round(tx))
        ty = float(round(ty))
    return Point(round(tx, 6), round(ty, 6))


def convert_bbox(
    bbox: BBox,
    src_space: CoordinateSpace,
    dst_space: CoordinateSpace,
    monitor: MonitorSpec,
    clamp: bool = True,
    round_ints: bool = False,
) -> BBox:
    """Convert a BBox from src_space to dst_space on the given monitor."""
    p1 = convert_point(Point(bbox.x1, bbox.y1), src_space, dst_space, monitor, clamp=clamp, round_ints=round_ints)
    p2 = convert_point(Point(bbox.x2, bbox.y2), src_space, dst_space, monitor, clamp=clamp, round_ints=round_ints)
    return BBox(min(p1.x, p2.x), min(p1.y, p2.y), max(p1.x, p2.x), max(p1.y, p2.y))


def bbox_center(bbox: BBox, round_ints: bool = False) -> Point:
    """Compute the midpoint of a bounding box."""
    cx = (bbox.x1 + bbox.x2) / 2.0
    cy = (bbox.y1 + bbox.y2) / 2.0
    if round_ints:
        return Point(float(round(cx)), float(round(cy)))
    return Point(round(cx, 6), round(cy, 6))


def bbox_iou(a: BBox, b: BBox) -> float:
    """Compute Intersection-over-Union between two bounding boxes."""
    ix1 = max(a.x1, b.x1)
    iy1 = max(a.y1, b.y1)
    ix2 = min(a.x2, b.x2)
    iy2 = min(a.y2, b.y2)
    inter = max(0.0, ix2 - ix1) * max(0.0, iy2 - iy1)
    union = a.area + b.area - inter
    if union <= 0.0:
        return 0.0
    return round(inter / union, 6)


def map_virtual_point_to_monitor(x: float, y: float, monitors: Iterable[MonitorSpec]) -> Tuple[MonitorSpec, Point]:
    """Locate the MonitorSpec containing virtual desktop point (x, y) and return local logical coordinates."""
    if not (math.isfinite(x) and math.isfinite(y)):
        raise CoordinateError("Virtual point coordinates must be finite.")
    monitor_list = list(monitors)
    if not monitor_list:
        raise CoordinateError("At least one MonitorSpec must be provided.")
    for mon in monitor_list:
        if mon.contains_virtual_point(x, y):
            return mon, Point(round(x - mon.x_offset, 6), round(y - mon.y_offset, 6))
    raise CoordinateError(f"Virtual point ({x}, {y}) falls outside all configured monitors.")


def audit_grounding_payload(payload: Dict[str, Any]) -> GroundingAuditReport:
    """Convert and validate a JSON grounding payload containing monitor, boxes, and points."""
    if not isinstance(payload, dict):
        raise CoordinateError("Payload must be a JSON object.")
    mon_raw = payload.get("monitor")
    if not isinstance(mon_raw, dict):
        raise CoordinateError("Payload must contain a 'monitor' object.")
    monitor = MonitorSpec(
        id=str(mon_raw.get("id", "primary")),
        x_offset=float(mon_raw.get("x_offset", 0.0)),
        y_offset=float(mon_raw.get("y_offset", 0.0)),
        logical_width=float(mon_raw["logical_width"]),
        logical_height=float(mon_raw["logical_height"]),
        dpr=float(mon_raw.get("dpr", 1.0)),
    )
    src = _coerce_space(payload.get("source_space", CoordinateSpace.NORM_1000.value))
    dst = _coerce_space(payload.get("target_space", CoordinateSpace.VIRTUAL_DESKTOP.value))
    clamp = bool(payload.get("clamp", True))
    round_ints = bool(payload.get("round_ints", False))

    clamped_count = 0
    boxes_out: List[Dict[str, Any]] = []
    for item in payload.get("boxes", []):
        if isinstance(item, dict):
            raw_coords = [item["x1"], item["y1"], item["x2"], item["y2"]]
            label = str(item.get("label", ""))
        elif isinstance(item, (list, tuple)) and len(item) == 4:
            raw_coords = list(item)
            label = ""
        else:
            raise CoordinateError("Each box must be [x1, y1, x2, y2] or {x1, y1, x2, y2}.")
        src_box = BBox(*(float(v) for v in raw_coords))
        unclamped = convert_bbox(src_box, src, dst, monitor, clamp=False, round_ints=False)
        dst_box = convert_bbox(src_box, src, dst, monitor, clamp=clamp, round_ints=round_ints)
        if clamp and (
            abs(unclamped.x1 - dst_box.x1) > 1e-6
            or abs(unclamped.y1 - dst_box.y1) > 1e-6
            or abs(unclamped.x2 - dst_box.x2) > 1e-6
            or abs(unclamped.y2 - dst_box.y2) > 1e-6
        ):
            clamped_count += 1
        boxes_out.append(
            {
                "label": label,
                "bbox": dst_box.to_dict(),
                "center": bbox_center(dst_box, round_ints=round_ints).to_dict(),
            }
        )

    points_out: List[Dict[str, Any]] = []
    for item in payload.get("points", []):
        if isinstance(item, dict):
            px, py = float(item["x"]), float(item["y"])
            label = str(item.get("label", ""))
        elif isinstance(item, (list, tuple)) and len(item) == 2:
            px, py = float(item[0]), float(item[1])
            label = ""
        else:
            raise CoordinateError("Each point must be [x, y] or {x, y}.")
        src_pt = Point(px, py)
        unclamped_pt = convert_point(src_pt, src, dst, monitor, clamp=False, round_ints=False)
        dst_pt = convert_point(src_pt, src, dst, monitor, clamp=clamp, round_ints=round_ints)
        if clamp and (abs(unclamped_pt.x - dst_pt.x) > 1e-6 or abs(unclamped_pt.y - dst_pt.y) > 1e-6):
            clamped_count += 1
        points_out.append({"label": label, "point": dst_pt.to_dict()})

    return GroundingAuditReport(
        source_space=src.value,
        target_space=dst.value,
        monitor_id=monitor.id,
        clamped_count=clamped_count,
        converted_boxes=boxes_out,
        converted_points=points_out,
    )
