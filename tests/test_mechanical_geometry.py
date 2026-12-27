"""机械建模专项回归。仓库根目录执行 python -m pytest -q 本文件路径。
无用户文件读写、无 CAD 启动。STEP 测试需要 build123d。
"""
import math

import ezdxf
import pytest
from envcad import cli
from envcad.engine import step_bridge as step
from envcad.engine.dxf_base import new_drawing
from envcad.engine.parametric_bridge import resolve_intent
from envcad.standards import mechanical as mech, custom


def model(name, origin=(0, 0), **kw):
    doc, _ = new_drawing(1)
    getattr(mech, "draw_" + name)(doc.modelspace(), origin, scale=1, **kw)
    return doc.modelspace()


def test_domain_mm():
    assert new_drawing(1)[0].units == ezdxf.units.MM


def test_part_mm(tmp_path):
    cli.main(["part", "--type", "gear", "--out", str(tmp_path)])
    assert ezdxf.readfile(tmp_path / "part_gear.dxf").units == ezdxf.units.MM


@pytest.mark.parametrize("scale", [1, 5, 100])
def test_gear_model_diameter(scale):
    doc, _ = new_drawing(scale)
    ms = doc.modelspace()
    mech.draw_spur_gear(ms, (0, 0), m=5, z=20, scale=scale)
    assert max(c.dxf.radius*2 for c in ms.query("CIRCLE")) == pytest.approx(110)


def test_shaft_keyway_translation():
    def keyway_y(y):
        polys = model("stepped_shaft", (0, y)).query("LWPOLYLINE")
        return min(float(p[1]) for p in polys[1])
    assert keyway_y(200) - keyway_y(0) == pytest.approx(200)


@pytest.mark.parametrize("part,length", [("thread", 40), ("spline_shaft", 80),
                                         ("stepped_shaft", 165), ("compression_spring", 80),
                                         ("extension_spring", 100)])
def test_centerline_reaches_end(part, length):
    axes = model(part).query('LINE[layer=="中心线"]')
    assert any(min(e.dxf.start.x, e.dxf.end.x) <= 0 and max(e.dxf.start.x, e.dxf.end.x) >= length
               and e.dxf.start.y == e.dxf.end.y == 0 for e in axes)


def test_bevel_axis():
    a, b = model("bevel_gear_pair").query('LINE[layer=="中心线"]')
    assert (a.dxf.end - a.dxf.start).normalize().dot((b.dxf.end - b.dxf.start).normalize()) == pytest.approx(0, abs=1e-6)


def test_bearing_unique_centers():
    balls = model("rolling_bearing").query("CIRCLE")
    assert len({tuple(round(c, 6) for c in e.dxf.center) for e in balls}) == len(balls)


def test_cam_four_lobes():
    ms = model("cam_disk", n_lobes=4)
    center = ms.query("CIRCLE")[0].dxf.center
    pts = list(ms.query("LWPOLYLINE")[0].get_points("xy"))
    if tuple(pts[0]) == tuple(pts[-1]):
        pts.pop()
    high = [math.hypot(x - center.x, y - center.y) > 37.5 for x, y in pts]
    assert sum(v and not high[i-1] for i, v in enumerate(high)) == 4


def test_key_length():
    poly = model("key", k_type="B", L=40).query("LWPOLYLINE")[0]
    xs = [p[0] for p in poly]
    assert max(xs) - min(xs) == pytest.approx(40)


def test_bolt_contact():
    # 用当前六个轮廓分别识别第二块板、杆、垫、螺母。
    _, plate, _, rod, washer, nut = model("bolt_connection").query("LWPOLYLINE")
    def yr(e):
        return min(p[1] for p in e), max(p[1] for p in e)
    assert yr(rod)[1] > yr(nut)[0]
    assert yr(plate)[1] == pytest.approx(yr(washer)[0])


def test_param_shaft_length():
    intent = resolve_intent("轴长150mm")
    assert intent["value"] == 150


def test_helical_intent():
    assert resolve_intent("斜齿轮齿数30")["function"] == "helical_gear"


def test_custom_spline():
    m = new_drawing(1)[0].modelspace()
    custom.draw_spline_outline(m, [(0, 0), (2, 5), (4, 3)], scale=1)
    assert len(m.query("SPLINE")) == 1


def test_custom_assembly_callback():
    m = new_drawing(1)[0].modelspace()
    custom.draw_custom_assembly(m, [{"origin": (100, 200), "draw_fn": mech.draw_stepped_shaft}], scale=1)
    assert len(m) > 0


@pytest.fixture
def bd():
    return pytest.importorskip("build123d")


def readback(bd, tmp_path, shape):
    p = step.save_step([shape], str(tmp_path / "out.step"))
    return bd.import_step(p)


def test_cone_dimensions(bd, tmp_path):
    shape = readback(bd, tmp_path, step.StepAssembly().add_cone(10, 30))
    size = shape.bounding_box().size
    assert tuple(size) == pytest.approx((20, 20, 30), abs=1e-5)


def test_assembly_example(bd):
    step.StepAssembly().add_box("底板", 200, 300, 20, pos=(100, 150, 10))


def test_shaft_length(bd, tmp_path):
    shaft = step.make_stepped_shaft_3d([40, 55, 40, 30], [60, 35, 45, 25])
    shape = readback(bd, tmp_path, shaft)
    assert tuple(shape.bounding_box().size) == pytest.approx((165, 55, 55))
    assert len(shape.solids()) == 1


def test_shaft_input_lengths(bd):
    with pytest.raises(ValueError):
        step.make_stepped_shaft_3d([40, 55], [60, 35, 45])


@pytest.mark.parametrize("b", [6, 25])
def test_slot_open_to_outside(bd, tmp_path, b):
    gear = readback(bd, tmp_path, step.make_spur_gear_3d(m=4, z=20, b=b))
    # 接近端面的截面，外边界必须离开齿顶圆。
    sec = bd.section(gear, section_by=bd.Plane.XY.offset(b/2 - .1))
    outer = max(sec.faces(), key=lambda f: f.area).outer_wire()
    radii = [math.hypot(v.X, v.Y) for v in outer.vertices()]
    assert min(radii) == pytest.approx(35, abs=1e-5)
    assert max(radii) == pytest.approx(44, abs=1e-5)
    assert len(gear.solids()) == 1
    assert gear.bounding_box().size.Z == pytest.approx(b, abs=1e-5)
    assert sum(abs(r - 44) < 1e-5 for r in radii) == 40
    # 分度圆上每齿的半角为 π/(2z)，两侧齿面均应经过对应点。
    angle = math.pi / 40
    for sign in (-1, 1):
        point = bd.Vector(40 * math.cos(angle), sign * 40 * math.sin(angle), b/2 - .1)
        assert outer.distance_to(point) < 1e-4


def test_tank_plates(bd, tmp_path):
    shape = readback(bd, tmp_path, step.make_cyl_tank_3d(100, 200))
    assert len(shape.solids()) == 1


def test_frame_box(bd, tmp_path):
    shape = readback(bd, tmp_path, step.make_rect_tube_frame_3d(1000, 500))
    assert tuple(shape.bounding_box().size) == pytest.approx((1000, 500, 50))


@pytest.mark.parametrize("name", ["compression_spring", "extension_spring"])
def test_spring_wire_size(name):
    ms = model(name, d=8, n=10, free_length=80)
    circles = list(ms.query("CIRCLE"))
    assert len(circles) == 20
    assert all(c.dxf.radius == 4 for c in circles)
    with pytest.raises(ValueError):
        model(name, d=8, n=10, free_length=79)


@pytest.mark.parametrize("angle", [32, 38, 60])
def test_groove_angle(angle):
    ms = model("pulley", groove_angle=angle, n_grooves=4)
    grooves = ms.query('LWPOLYLINE[layer=="细实线"]')
    assert len(grooves) == 8
    for groove in grooves:
        a, b, c = groove.get_points("xy")
        measured = math.degrees(2 * math.atan2(abs(a[0] - b[0]), abs(a[1] - b[1])))
        assert measured == pytest.approx(angle)


@pytest.mark.parametrize("angle", [-30, 0, 20])
def test_helix_angle(angle):
    lines = model("helical_gear", beta=angle).query('LINE[layer=="细实线"]')
    assert len(lines) == 3
    for line in lines:
        v = line.dxf.end - line.dxf.start
        assert math.degrees(math.atan2(v.x, v.y)) == pytest.approx(angle)


def test_shaft_dimensions():
    from ezdxf import bbox
    ms = model("stepped_shaft", diameter=30, length=120, n_steps=4,
               keyway_width=9, keyway_depth=3)
    shaft, slot, plan, _ = ms.query("LWPOLYLINE")
    assert bbox.extents([shaft]).size.x == pytest.approx(120)
    assert bbox.extents([slot]).size.y == pytest.approx(3)
    assert bbox.extents([plan]).size.y == pytest.approx(9)
    assert bbox.extents([slot]).center.x == pytest.approx(45)


@pytest.mark.parametrize("kind,arcs", [("A", 2), ("B", 0), ("C", 1)])
def test_key_views(kind, arcs):
    from ezdxf import bbox
    ms = model("key", k_type=kind, width=12, height=7, length=50)
    assert len(ms.query("ARC")) == arcs
    views = list(ms.query('*[layer=="粗实线"]'))
    assert tuple(bbox.extents(views[:-1]).size) == pytest.approx((50, 12, 0))
    assert tuple(bbox.extents(views[-1:]).size) == pytest.approx((50, 7, 0))


@pytest.mark.parametrize("kw", [{"bore": 70}, {"b": 0}, {"pressure_angle": 90}, {"z": 19.5}])
def test_invalid_gear(kw):
    with pytest.raises(ValueError):
        step.make_spur_gear_3d(**kw)


def test_bolt_too_short():
    with pytest.raises(ValueError, match="螺栓长度不足"):
        model("bolt_connection", L=20)


def test_many_teeth_root_above_base_circle(bd):
    gear = step.make_spur_gear_3d(m=2, z=50, b=12, bore=0)
    assert len(gear.solids()) == 1
    assert gear.bounding_box().size.Z == pytest.approx(12, abs=1e-5)
    assert min(math.hypot(v.X, v.Y) for v in gear.vertices()) == pytest.approx(47.5)
