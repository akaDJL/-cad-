"""从导出文件量取直齿轮、阶梯轴和平键尺寸，验证失败回滚。"""
import json
import math
from pathlib import Path

import ezdxf
from ezdxf import bbox
import pytest

from envcad import cli
from envcad.engine import model_export as models, step_bridge
from envcad.engine.parametric_bridge import resolve_intent


@pytest.fixture
def bd():
    return pytest.importorskip("build123d")


def read_dxf(path):
    doc = ezdxf.readfile(path)
    assert doc.units == ezdxf.units.MM
    audit = doc.audit()
    assert not audit.errors and not audit.fixes
    return doc.modelspace()


@pytest.mark.parametrize("z", [19, 20, 50])
def test_involute_profile_without_step(tmp_path, z, monkeypatch):
    monkeypatch.setattr(step_bridge, "_bd", lambda: pytest.fail("不应加载三维内核"))
    params = dict(m=3, z=z, b=18, bore=14)
    assert cli.main(["model", "spur_gear", "--params", json.dumps(params),
                     "--out", str(tmp_path), "--format", "dxf"]) == 0
    ms = read_dxf(tmp_path / "spur_gear.dxf")
    contour, side = ms.query('LWPOLYLINE[layer=="粗实线"]')
    center = ms.query('CIRCLE[layer=="中心线"]')[0].dxf.center
    assert contour.closed
    points = list(contour.get_points("xyb"))
    assert sum(bulge > 0 for _, _, bulge in points) == 2 * z
    radii = [math.hypot(x - center.x, y - center.y) for x, y, _ in points]
    assert min(radii) == pytest.approx(1.5 * (z - 2.5))
    assert max(radii) == pytest.approx(1.5 * (z + 2))
    assert sum(abs(r - 1.5 * z) < 1e-6 for r in radii) == 2 * z
    assert tuple(bbox.extents([side]).size) == pytest.approx((18, 3 * (z + 2), 0))
    assert ms.query('CIRCLE[layer=="粗实线"]')[0].dxf.radius == 7
    assert not (tmp_path / "spur_gear.step").exists()


def test_gear_slot_matches_step(tmp_path, bd):
    params = dict(m=4, z=20, bore=30, b=32, keyway_width=8, keyway_depth=3.3)
    dxf, step = models.export_model("spur_gear", params, tmp_path)
    ms = read_dxf(dxf)
    outline, hole, side = ms.query('LWPOLYLINE[layer=="粗实线"]')
    center = ms.query('CIRCLE[layer=="中心线"]')[0].dxf.center
    # 读取实际圆弧，避免 ezdxf 包围盒将圆弧近似为三次贝塞尔曲线。
    arcs = [e for e in hole.virtual_entities() if e.dxftype() == "ARC"]
    assert len(arcs) == 2
    for arc in arcs:
        assert arc.dxf.radius * 2 == pytest.approx(30, abs=1e-6)
        assert arc.dxf.center.distance(center) < 1e-6
    assert max(y for x, y in hole.get_points("xy")) - center.y == pytest.approx(18.3)
    gear = bd.import_step(str(step))
    assert gear.bounding_box().size.Z == pytest.approx(32, abs=1e-5)
    section = bd.section(gear, section_by=bd.Plane.XY.offset(15.9)).faces()[0]
    inner, = section.inner_wires()
    assert tuple(inner.bounding_box().size) == pytest.approx((30, 33.3, 0), abs=1e-5)
    for x, y in hole.get_points("xy"):
        assert inner.distance_to(bd.Vector(x - center.x, y - center.y, 15.9)) < 1e-5
    # 同一齿的两条齿面都经过二维图的采样点。
    outer = section.outer_wire()
    for x, y in list(outline.get_points("xy"))[:52:4]:
        assert outer.distance_to(bd.Vector(x - center.x, y - center.y, 15.9)) < 1e-4


def test_shaft_slot_matches_step(tmp_path, bd):
    cfg = tmp_path / "shaft.json"
    cfg.write_text(json.dumps(dict(diameters=[30, 40, 24], lengths=[40, 60, 35],
                                   keyway_width=8, keyway_depth=4, keyway_length=24,
                                   keyway_segment=3)), encoding="utf-8-sig")
    assert cli.main(["model", "stepped_shaft", "--config", str(cfg),
                     "--out", str(tmp_path)]) == 0
    ms = read_dxf(tmp_path / "stepped_shaft.dxf")
    shaft, slot, plan = list(ms.query("LWPOLYLINE"))[:3]
    origin = bbox.extents([shaft]).extmin.x
    assert bbox.extents([slot]).center.x - origin == pytest.approx(117.5)
    assert tuple(bbox.extents([slot]).size) == pytest.approx((24, 4, 0))
    assert tuple(bbox.extents([plan]).size) == pytest.approx((24, 8, 0))
    solid = bd.import_step(str(tmp_path / "stepped_shaft.step"))
    assert tuple(solid.bounding_box().size) == pytest.approx((135, 40, 40))
    # 槽底的四个角点对应 x=中心±半槽长，y=±半槽宽，z=半径-深度。
    floor = [v for v in solid.vertices() if abs(v.Z - 8) < 1e-5]
    assert sorted((round(v.X, 5), round(v.Y, 5)) for v in floor) == [
        (105.5, -4), (105.5, 4), (129.5, -4), (129.5, 4)]


@pytest.mark.parametrize("kind,ends", [("A", 2), ("B", 0), ("C", 1)])
def test_key_dimensions_volume(tmp_path, bd, kind, ends):
    params = dict(key_type=kind, length=32, width=8, height=7)
    dxf, step = models.export_model("key", params, tmp_path)
    ms = read_dxf(dxf)
    assert len(ms.query("ARC")) == ends
    key = bd.import_step(str(step))
    assert tuple(key.bounding_box().size) == pytest.approx((32, 8, 7))
    assert key.volume == pytest.approx((32 * 8 - ends * (32 - 8 * math.pi)) * 7)


@pytest.mark.parametrize("kind,params", [
    ("stepped_shaft", {"keyway_segment": 0}),
    ("stepped_shaft", {"keyway_length": 36}),
    ("stepped_shaft", {"keyway_width": 50}),
    ("stepped_shaft", {"keyway_width": 6, "with_keyway": False}),
    ("spur_gear", {"bore": 0, "keyway_width": 4, "keyway_depth": 1}),
    ("spur_gear", {"bore": 20, "keyway_width": 4}),
    ("spur_gear", {"bore": 60, "keyway_width": 20, "keyway_depth": 4}),
    ("key", {"length": 15, "L": 40}), ("key", {"widht": 8}), ("key", []),
])
def test_bad_parameters_no_files(tmp_path, kind, params):
    assert cli.main(["model", kind, "--params", json.dumps(params), "--out", str(tmp_path)]) == 1
    assert not list(tmp_path.iterdir())


def test_missing_step_preserves_previous_pair(tmp_path, monkeypatch):
    def missing():
        raise ImportError("build123d")
    monkeypatch.setattr(step_bridge, "_bd", missing)
    for ext in ("dxf", "step"):
        (tmp_path / f"key.{ext}").write_bytes(b"old")
    assert cli.main(["model", "key", "--out", str(tmp_path)]) == 1
    assert sorted(p.read_bytes() for p in tmp_path.iterdir()) == [b"old", b"old"]


def test_rollback_locked_second_file(tmp_path, monkeypatch):
    original = tmp_path / "key.dxf"
    original.write_bytes(b"old")
    step_file = tmp_path / "key.step"
    step_file.write_bytes(b"locked")
    replace = Path.replace

    def simulate_lock(source, target):
        if target == step_file:
            raise PermissionError("目标文件已锁定")
        return replace(source, target)

    monkeypatch.setattr(Path, "replace", simulate_lock)
    monkeypatch.setattr(models, "_write_step", lambda k, v, p: p.write_bytes(b"test"))
    assert cli.main(["model", "key", "--out", str(tmp_path)]) == 1
    assert original.read_bytes() == b"old"
    assert step_file.read_bytes() == b"locked"


@pytest.mark.parametrize("text,param,value", [
    ("齿轮轴孔0", "bore", 0), ("直齿轮压力角25°", "pressure_angle", 25),
    ("轴键槽长3厘米", "keyway_length", 30), ("轴键槽段号3", "keyway_segment", 3),
])
def test_parameter_names(text, param, value):
    result = resolve_intent(text)
    assert (result["param"], result["value"]) == (param, value)


def test_assembled_step_positions(tmp_path, bd):
    from examples.keyed_drive.assemble import main
    main(tmp_path)
    parts = bd.import_step(str(tmp_path / "keyed_drive.step")).solids()
    gear, shaft, key = sorted(parts, key=lambda s: s.volume, reverse=True)
    for item, size, pos in [(gear, (32, 88, 88), (54, 0, 0)),
                            (shaft, (145, 38, 38), (72.5, 0, 0)),
                            (key, (32, 8, 7), (54, 0, 14.5))]:
        bounds = item.bounding_box()
        assert tuple(bounds.size) == pytest.approx(size, abs=1e-5)
        assert tuple(bounds.center()) == pytest.approx(pos, abs=1e-5)
    for a, b in ((shaft, key), (key, gear), (shaft, gear)):
        assert a.distance_to(b) < 1e-5
