"""机械出图、参数识别和图幅回归。"""
import inspect
import json
from itertools import combinations

import ezdxf
import pytest

from envcad import cli
from envcad.engine import geometry_check as gc, parametric_bridge as pb, step_bridge
from envcad.standards import mechanical as mech


def model(name, **kw):
    m = ezdxf.new(units=4).modelspace()
    getattr(mech, "draw_" + name)(m, (0, 0), scale=1, **kw)
    return m


@pytest.mark.parametrize("name", sorted(pb.PARAM_REGISTRY["mechanical"]))
def test_registered_defaults(name, tmp_path):
    path = cli._run_domain_drawing("mechanical", name, pb.get_params("mechanical", name), str(tmp_path))
    assert path and len(ezdxf.readfile(path).modelspace()) > 0


@pytest.mark.parametrize("text", [
    "齿轮齿数19", "轴长150mm", "平键宽度10", "轴承内径30mm", "带轮直径200",
    "斜齿轮齿数30", "锥齿轮模数4", "蜗轮模数4", "花键轴齿数8", "压缩弹簧圈数8",
    "拉伸弹簧圈数8", "凸轮凸起数4", "链轮齿数20", "联轴器长度150mm",
])
def test_param_file(text, tmp_path):
    assert cli.main(["param", text, "--out", str(tmp_path)]) == 0
    files = list(tmp_path.glob("*.dxf"))
    assert len(files) == 1 and len(ezdxf.readfile(files[0]).modelspace()) > 0


def test_unrecognized_returns_failure(tmp_path):
    assert cli.main(["param", "无法识别的文本", "--out", str(tmp_path)]) != 0


@pytest.mark.parametrize("name", ["rolling_bearing", "compression_spring", "extension_spring"])
def test_section_clearance(name):
    for a, b in combinations(model(name).query("CIRCLE"), 2):
        assert a.dxf.center.distance(b.dxf.center) + 1e-6 >= a.dxf.radius + b.dxf.radius


def test_bolt_responds_to_length():
    def top(length):
        outlines = model("bolt_connection", L=length).query("LWPOLYLINE")
        return max(y for e in outlines for x, y in e.get_points("xy"))
    assert top(80) - top(50) == pytest.approx(30)


def test_2d_shaft_lengths():
    with pytest.raises(ValueError):
        model("stepped_shaft", diameters=[40, 55], lengths=[60, 35, 45])


def test_empty_is_not_valid(tmp_path):
    p = tmp_path / "empty.dxf"
    ezdxf.new(units=4).saveas(p)
    assert not gc.check_drawing(str(p)).ok


def test_title(tmp_path):
    p = cli._run_domain_drawing("mechanical", "spur_gear", {}, str(tmp_path))
    titles = [t.dxf.text for t in ezdxf.readfile(p).modelspace().query("TEXT")]
    assert titles.count("mechanical.spur_gear") == 1


@pytest.mark.parametrize("name", ["gear", "pulley", "bearing", "shaft", "key"])
def test_part_resources(name, tmp_path):
    cli.main(["part", "--type", name, "--out", str(tmp_path)])
    d = ezdxf.readfile(tmp_path / ("part_" + name + ".dxf"))
    audit = d.audit()
    assert not audit.errors and not audit.fixes


@pytest.mark.parametrize("name,args", [
    ("add_box", (100, 50, 20)), ("add_cylinder", (10, 20)), ("add_sphere", (10,)),
])
def test_legacy_positional_api(name, args):
    # 仅检查旧调用能否绑定形参，无需加载三维内核。
    inspect.signature(getattr(step_bridge.StepAssembly, name)).bind(None, *args)


@pytest.mark.parametrize("text,param,value", [
    ("轴长15厘米", "length", 150), ("轴长0.15m", "length", 150),
    ("斜齿轮螺旋角-25°", "beta", -25), ("轴段数4", "n_steps", 4),
    ("带轮槽角40°", "groove_angle", 40), ("弹簧丝径6mm", "d", 6),
    ("弹簧中径50mm", "D", 50), ("轴键槽宽9", "keyway_width", 9),
])
def test_mechanical_units(text, param, value):
    result = pb.resolve_intent(text)
    assert (result["param"], result["value"]) == (param, value)


@pytest.mark.parametrize("text", ["齿轮齿数2.5", "轴长-1", "齿轮齿数19mm", "轴长20直径5", "弹簧圈数0"])
def test_reject_bad_intent(text):
    assert pb.resolve_intent(text) is None


@pytest.mark.parametrize("name", sorted(cli.DOMAIN_REGISTRY["mechanical"]["functions"]))
def test_sheet_bounds(name, tmp_path):
    from ezdxf import bbox
    from envcad.standards import frame
    path = cli._run_domain_drawing("mechanical", name, {}, str(tmp_path))
    doc = ezdxf.readfile(path)
    audit = doc.audit()
    assert not audit.errors and not audit.fixes
    ms = list(doc.modelspace())
    start = next(i for i, e in enumerate(ms) if e.dxf.layer == "图框")
    paper, inner = ms[start:start + 2]
    size = frame.get_default_paper_size()
    width, height = frame.PAPER_BASE[size]
    if frame.get_default_orientation() == "portrait":
        width, height = height, width
    ratio = float(next(e.dxf.text[2:] for e in ms if e.dxftype() == "TEXT"
                       and e.dxf.text.startswith("1:")))
    assert tuple(bbox.extents([paper]).size) == pytest.approx((width * ratio, height * ratio, 0))
    area = bbox.extents([inner])
    part = bbox.extents(ms[:start])
    assert area.extmin.x < part.extmin.x < part.extmax.x < area.extmax.x
    assert area.extmin.y + frame.TITLE_H * frame.TITLE_SCALE[size] * ratio < part.extmin.y
    assert part.extmax.y < area.extmax.y


def test_reject_bad_batch(tmp_path):
    config = tmp_path / "bad.json"
    tasks = [{"domain": "mechanical", "function": "shaft", "params": {"lenght": 7}},
             {"domain": "mechanical", "function": "compression_spring", "params": {"d": 20}},
             {"domain": "mechanical", "function": "key", "filename": "valid.dxf"}]
    config.write_text(json.dumps(tasks), encoding="utf-8")
    assert cli.main(["batch", "--config", str(config), "--out", str(tmp_path)]) != 0
    assert [p.name for p in tmp_path.glob("*.dxf")] == ["valid.dxf"]


def test_part_dxf_version(tmp_path):
    assert cli.main(["part", "--ver", "R2010", "--out", str(tmp_path)]) == 0
    assert ezdxf.readfile(tmp_path / "part_gear.dxf").dxfversion == "AC1024"


def test_large_shaft_scale(tmp_path):
    path = cli._run_domain_drawing("mechanical", "shaft", {"length": 1500}, str(tmp_path))
    ms = ezdxf.readfile(path).modelspace()
    xs = [p[0] for p in ms.query("LWPOLYLINE")[0]]
    assert max(xs) - min(xs) == pytest.approx(1500)
    assert any(t.dxf.text == "1:5" for t in ms.query("TEXT"))
    assert cli._run_domain_drawing("mechanical", "shaft", {"length": 1500},
                                   str(tmp_path), scale=1) is None


def test_invalid_part(tmp_path):
    assert cli.main(["part", "--teeth", "0", "--out", str(tmp_path)]) == 1
    assert not list(tmp_path.glob("*.dxf"))
