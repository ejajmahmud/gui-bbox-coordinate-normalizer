import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

from gui_bbox_coordinate_normalizer import (
    BBox,
    CoordinateError,
    CoordinateSpace,
    MonitorSpec,
    Point,
    audit_grounding_payload,
    bbox_center,
    bbox_iou,
    convert_bbox,
    convert_point,
    map_virtual_point_to_monitor,
)
from gui_bbox_coordinate_normalizer.cli import main


class TestGuiBboxCoordinateNormalizer(unittest.TestCase):
    def setUp(self):
        self.primary = MonitorSpec("primary", 0, 0, 1920, 1080, dpr=1.0)
        self.retina = MonitorSpec("retina", -1440, 0, 1440, 900, dpr=2.0)

    def test_norm1000_to_physical_and_virtual(self):
        pt = Point(500, 500)
        phys = convert_point(pt, CoordinateSpace.NORM_1000, CoordinateSpace.PHYSICAL_PX, self.retina)
        self.assertEqual(phys, Point(1440.0, 900.0))
        virt = convert_point(pt, CoordinateSpace.NORM_1000, CoordinateSpace.VIRTUAL_DESKTOP, self.retina)
        self.assertEqual(virt, Point(-720.0, 450.0))

    def test_clamping_out_of_bounds(self):
        box = BBox(-100, -50, 1200, 1100)
        clamped = convert_bbox(box, CoordinateSpace.NORM_1000, CoordinateSpace.LOGICAL_PX, self.primary, clamp=True)
        self.assertEqual(clamped, BBox(0.0, 0.0, 1920.0, 1080.0))

    def test_center_and_iou(self):
        a = BBox(0, 0, 100, 100)
        b = BBox(50, 50, 150, 150)
        self.assertEqual(bbox_center(a), Point(50.0, 50.0))
        self.assertAlmostEqual(bbox_iou(a, b), 2500.0 / 17500.0, places=5)
        self.assertEqual(bbox_iou(a, BBox(200, 200, 300, 300)), 0.0)

    def test_multi_monitor_routing_with_negative_offset(self):
        mon, local = map_virtual_point_to_monitor(-440, 300, [self.primary, self.retina])
        self.assertEqual(mon.id, "retina")
        self.assertEqual(local, Point(1000.0, 300.0))
        with self.assertRaises(CoordinateError):
            map_virtual_point_to_monitor(5000, 5000, [self.primary, self.retina])

    def test_invalid_inputs_raise_coordinate_error(self):
        with self.assertRaises(CoordinateError):
            BBox(100, 10, 50, 20)
        with self.assertRaises(CoordinateError):
            MonitorSpec("bad", 0, 0, 0, 900, dpr=1.0)
        with self.assertRaises(CoordinateError):
            convert_point(Point(1, 1), "unknown_space", CoordinateSpace.NORM_1, self.primary)

    def test_cli_demo_and_input_json(self):
        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = main(["--demo", "--json"])
        self.assertEqual(rc, 0)
        out = json.loads(buf.getvalue())
        self.assertEqual(out["clamped_count"], 1)

        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "payload.json"
            p.write_text(
                json.dumps(
                    {
                        "monitor": {"id": "m1", "logical_width": 1000, "logical_height": 800, "dpr": 1.5},
                        "source_space": "norm_1",
                        "target_space": "physical_px",
                        "boxes": [[0.1, 0.2, 0.5, 0.8]],
                    }
                ),
                encoding="utf-8",
            )
            buf2 = io.StringIO()
            with redirect_stdout(buf2):
                rc2 = main(["--input", str(p), "--json"])
            self.assertEqual(rc2, 0)
            rep = json.loads(buf2.getvalue())
            self.assertEqual(rep["converted_boxes"][0]["bbox"]["x2"], 750.0)
