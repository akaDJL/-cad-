"""几何自检与实体有效性校验（v1.6 新增）。

针对机械建模专项检查暴露的一类根本问题：模型"看起来画出来了"，
但尺寸、单位、实体数、装配关系全部错误，而代码里没有任何断言去发现它。

本模块提供三层校验，供 CLI（`envcad verify`）与 pytest 调用：

L1 图纸级：单位是否 mm、$INSUNITS 是否 4、图元是否在合理量级
L2 零件级：关键尺寸是否等于输入值（直径/长度/高度/凸起数/齿槽贯穿…）
L3 实体级：STEP 实体数量、包围盒、有效性（is_valid）

用法：
    from envcad.engine.geometry_check import check_drawing, check_step_shape

    report = check_drawing("part_gear.dxf")
    report.ok            # bool
    report.failures      # [(检查项, 期望, 实测), ...]
"""
from __future__ import annotations

import math
import os
from dataclasses import dataclass, field
from typing import Any, List, Optional, Tuple


@dataclass
class CheckResult:
    """一组检查的汇总结果。"""
    name: str = ""
    passed: int = 0
    failures: List[Tuple[str, Any, Any]] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)

    def expect(self, label: str, actual: Any, expected: Any,
               tol: float = 1e-6, rel: Optional[float] = None):
        """断言 actual ≈ expected，失败记入 failures。"""
        if actual is None:
            self.failures.append((label, expected, "None（未取到值）"))
            return False
        try:
            a = float(actual)
            e = float(expected)
        except (TypeError, ValueError):
            ok = actual == expected
            if ok:
                self.passed += 1
            else:
                self.failures.append((label, expected, actual))
            return ok
        limit = abs(e) * rel if rel is not None else tol
        if abs(a - e) <= max(limit, tol):
            self.passed += 1
            return True
        self.failures.append((label, expected, actual))
        return False

    def expect_true(self, label: str, cond: bool, detail: str = ""):
        if cond:
            self.passed += 1
            return True
        self.failures.append((label, "True", detail or "False"))
        return False

    def warn(self, msg: str):
        self.warnings.append(msg)

    @property
    def ok(self) -> bool:
        return not self.failures

    def summary(self) -> str:
        head = f"[{self.name}] 通过 {self.passed} 项"
        if self.failures:
            head += f"，失败 {len(self.failures)} 项"
            for label, exp, act in self.failures:
                head += f"\n  ✗ {label}: 期望 {exp}，实测 {act}"
        else:
            head += "，全部通过"
        for w in self.warnings:
            head += f"\n  ! {w}"
        return head


# ══════════════════════════════════════════════════════════
#  L1 图纸级校验
# ══════════════════════════════════════════════════════════

# AutoCAD $INSUNITS 定义（Autodesk DXF 参考）
INSUNITS_NAMES = {
    0: "无单位", 1: "英寸", 2: "英尺", 3: "英里", 4: "毫米", 5: "厘米",
    6: "米", 7: "公里", 8: "微英寸", 9: "密尔", 10: "码", 11: "埃",
    12: "纳米", 13: "微米", 14: "分米", 15: "十米", 16: "百米",
    17: "百万公里", 18: "天文单位", 19: "光年", 20: "秒差距",
}

MAX_REASONABLE_MM = 100_000.0   # 单张零件图不应超过 100 m


def check_drawing(path: str, expect_units: int = 4) -> CheckResult:
    """校验 DXF 图纸的单位与坐标量级。

    expect_units: 期望的 $INSUNITS（4 = 毫米）。
    """
    import ezdxf

    r = CheckResult(name=f"图纸 {os.path.basename(path)}")
    if not os.path.exists(path):
        r.failures.append(("文件存在", True, "不存在"))
        return r
    doc = ezdxf.readfile(path)

    r.expect("$INSUNITS（4=毫米）", doc.header.get("$INSUNITS"), expect_units)
    r.expect("ezdxf doc.units", doc.units, expect_units)

    # v1.6.1：空白图纸不能通过自检（原实现只看单位头，空 DXF 也会 PASS）。
    entities = list(doc.modelspace())
    r.expect_true("模型空间非空（至少 1 个图元）", len(entities) > 0,
                  f"模型空间 0 个图元（空白图纸）")
    if not entities:
        return r

    # 坐标量级：找出所有图元的最大坐标，防止「毫米画成米」或「微米量级」
    max_abs = 0.0
    for e in doc.modelspace():
        t = e.dxftype()
        try:
            if t == "LWPOLYLINE":
                for x, y in e.get_points("xy"):
                    max_abs = max(max_abs, abs(x), abs(y))
            elif t == "LINE":
                for p in (e.dxf.start, e.dxf.end):
                    max_abs = max(max_abs, abs(p.x), abs(p.y))
            elif t in ("CIRCLE", "ARC"):
                c, rad = e.dxf.center, e.dxf.radius
                max_abs = max(max_abs, abs(c.x) + rad, abs(c.y) + rad)
            elif t in ("TEXT", "MTEXT"):
                ip = e.dxf.insert
                max_abs = max(max_abs, abs(ip.x), abs(ip.y))
        except Exception:
            continue

    if max_abs > MAX_REASONABLE_MM:
        r.failures.append((
            "坐标量级(mm)", f"≤{MAX_REASONABLE_MM:.0f}",
            f"{max_abs:.1f}（疑为把 mm 乘了出图比例）"))
    elif 0 < max_abs < 1.0:
        r.warn(f"最大坐标仅 {max_abs:.4f}，若按 mm 出图会几乎不可见"
               f"（疑为单位错位）")
    else:
        r.passed += 1
    return r


# ══════════════════════════════════════════════════════════
#  L2 零件级校验（直接调 2D 绘图函数，量实际几何）
# ══════════════════════════════════════════════════════════

def _new_ms(scale: float = 1.0):
    from .dxf_base import new_drawing
    return new_drawing(scale)[0].modelspace()


def check_spur_gear_2d(m: float = 5.0, z: int = 20) -> CheckResult:
    """直齿轮：齿顶圆直径必须 = m(z+2)，且与 scale 无关。"""
    from ..standards import mechanical as mech
    r = CheckResult(name=f"2D 直齿轮 m={m} z={z}")
    da_expected = m * (z + 2)
    for sc in (1, 5, 100):
        ms = _new_ms(sc)
        mech.draw_spur_gear(ms, (0, 0), m=m, z=z, scale=sc)
        circles = list(ms.query("CIRCLE"))
        if not circles:
            r.failures.append((f"scale={sc} 齿顶圆", "存在", "无 CIRCLE"))
            continue
        da = max(c.dxf.radius * 2 for c in circles)
        r.expect(f"scale={sc} 齿顶圆直径", da, da_expected, tol=0.01)
    return r


def check_stepped_shaft_2d(diameters=None, lengths=None) -> CheckResult:
    """阶梯轴：总长 = Σlengths、键槽随 origin 平移、中心线覆盖全长。"""
    from ..standards import mechanical as mech
    diameters = diameters or [40, 55, 40, 30]
    lengths = lengths or [60, 35, 45, 25]
    total = sum(lengths)
    r = CheckResult(name="2D 阶梯轴")

    def build(y0):
        ms = _new_ms(1)
        mech.draw_stepped_shaft(ms, (0, y0), diameters=diameters,
                                lengths=lengths, scale=1)
        return ms

    ms = build(0)
    polys = list(ms.query("LWPOLYLINE"))
    xs = [p[0] for p in polys[0]]
    r.expect("总长", max(xs) - min(xs), total, tol=0.01)

    # 键槽随动
    def keyway_y(y0):
        ps = list(build(y0).query("LWPOLYLINE"))
        return min(float(p[1]) for p in ps[1])

    dy = keyway_y(200) - keyway_y(0)
    r.expect("键槽随 origin 平移", dy, 200.0, tol=0.01)

    # 中心线覆盖全长
    axes = list(ms.query('LINE[layer=="中心线"]'))
    covered = any(
        min(e.dxf.start.x, e.dxf.end.x) <= 0
        and max(e.dxf.start.x, e.dxf.end.x) >= total
        and abs(e.dxf.start.y - e.dxf.end.y) < 1e-9
        for e in axes)
    r.expect_true("中心线覆盖全长", covered,
                  f"轴线={[(round(min(e.dxf.start.x,e.dxf.end.x),1), round(max(e.dxf.start.x,e.dxf.end.x),1)) for e in axes]}")
    return r


def check_cam_lobes(n_lobes: int = 4, r_base: float = 30.0,
                    r_lobe: float = 45.0) -> CheckResult:
    """盘形凸轮：凸起数必须等于 n_lobes。"""
    from ..standards import mechanical as mech
    r = CheckResult(name=f"2D 盘形凸轮 n_lobes={n_lobes}")
    ms = _new_ms(1)
    mech.draw_cam_disk(ms, (0, 0), r_base=r_base, r_lobe=r_lobe,
                       n_lobes=n_lobes, scale=1)
    circles = list(ms.query("CIRCLE"))
    polys = list(ms.query("LWPOLYLINE"))
    if not circles or not polys:
        r.failures.append(("图元", "圆+轮廓", f"圆{len(circles)} 轮廓{len(polys)}"))
        return r
    center = circles[0].dxf.center
    pts = [tuple(p) for p in polys[0].get_points("xy")]
    if len(pts) > 1 and pts[0] == pts[-1]:
        pts.pop()
    thr = (r_base + r_lobe) / 2
    high = [math.hypot(x - center.x, y - center.y) > thr for x, y in pts]
    lobes = sum(1 for i, v in enumerate(high) if v and not high[i - 1])
    r.expect("凸起数", lobes, n_lobes, tol=0)
    return r


def check_bearing_balls() -> CheckResult:
    """滚动轴承：滚珠中心必须互不重合，且任意两圆不得相交（圆心距 ≥ 半径之和）。"""
    from ..standards import mechanical as mech
    r = CheckResult(name="2D 滚动轴承")
    ms = _new_ms(1)
    mech.draw_rolling_bearing(ms, (0, 0), scale=1)
    balls = list(ms.query("CIRCLE"))
    centers = [tuple(round(c, 6) for c in e.dxf.center) for e in balls]
    r.expect_true("滚珠中心互不重合",
                  len(set(centers)) == len(centers),
                  f"{len(centers)} 个圆 / {len(set(centers))} 个唯一位置")
    # v1.6.1：新增相邻圆不相交检查（原报告：球径 11.2 mm、中心距仅 6 mm）
    worst = None
    for i in range(len(balls)):
        for j in range(i + 1, len(balls)):
            a, b = balls[i], balls[j]
            dist = a.dxf.center.distance(b.dxf.center)
            gap = dist - (a.dxf.radius + b.dxf.radius)
            if worst is None or gap < worst[0]:
                worst = (gap, dist, a.dxf.radius + b.dxf.radius)
    if worst is not None:
        r.expect_true("任意两圆不相交（圆心距 ≥ 半径之和）", worst[0] >= -1e-6,
                      f"最小间距 {worst[0]:.3f} mm（圆心距 {worst[1]:.3f} < 半径和 {worst[2]:.3f}）")
    # 截面不越出边界：滚珠必须完整落在轴承外圈矩形内（x 向宽度、y 向直径）
    rects = [list(p.get_points("xy")) for p in ms.query("LWPOLYLINE")]
    if rects and balls:
        xs = [q[0] for r_ in rects for q in r_]
        ys = [q[1] for r_ in rects for q in r_]
        bx0, bx1, by0, by1 = min(xs), max(xs), min(ys), max(ys)
        outside = []
        for c in balls:
            cx, cy, rad = c.dxf.center.x, c.dxf.center.y, c.dxf.radius
            if (cx - rad < bx0 - 1e-6 or cx + rad > bx1 + 1e-6
                    or cy - rad < by0 - 1e-6 or cy + rad > by1 + 1e-6):
                outside.append((round(cx, 2), round(cy, 2), round(rad, 2)))
        r.expect_true("滚珠不越出轴承边界", not outside,
                      f"{len(outside)} 个圆越界（外框 x[{bx0:.1f},{bx1:.1f}] y[{by0:.1f},{by1:.1f}]）：{outside[:3]}")
    return r


def check_bolt_assembly() -> CheckResult:
    """螺栓装配：垫圈贴板面、螺杆进入螺母。"""
    from ..standards import mechanical as mech
    r = CheckResult(name="2D 螺栓装配")
    ms = _new_ms(1)
    mech.draw_bolt_connection(ms, (0, 0), scale=1)
    ents = list(ms.query("LWPOLYLINE"))
    if len(ents) < 6:
        r.failures.append(("轮廓数", "6（板1/板2/头/杆/垫/母）", len(ents)))
        return r

    def yr(e):
        ys = [p[1] for p in e]
        return min(ys), max(ys)

    plate2, rod, washer, nut = ents[1], ents[3], ents[4], ents[5]
    p2, rd, ws, nt = yr(plate2), yr(rod), yr(washer), yr(nut)
    r.expect("垫圈底面贴合板2顶面", ws[0], p2[1], tol=0.01)
    r.expect_true("螺杆进入螺母（杆顶 > 螺母底）", rd[1] > nt[0],
                  f"杆 y={rd} / 螺母 y={nt}")
    return r


def check_key_length(k_type: str = "B", L: float = 40.0) -> CheckResult:
    """平键：轮廓长度必须严格等于 L。"""
    from ..standards import mechanical as mech
    r = CheckResult(name=f"2D 平键 {k_type} L={L}")
    ms = _new_ms(1)
    mech.draw_key(ms, (0, 0), k_type=k_type, L=L, scale=1)
    from ezdxf import bbox
    bounds = bbox.extents(ms.query('*[layer=="粗实线"]'))
    if not bounds.has_data:
        r.failures.append(("轮廓", "存在", "无"))
        return r
    r.expect("键长", bounds.size.x, L, tol=0.01)
    return r


def check_bevel_axes() -> CheckResult:
    """锥齿轮副：两轴夹角必须为 90°。"""
    from ..standards import mechanical as mech
    r = CheckResult(name="2D 锥齿轮副")
    ms = _new_ms(1)
    mech.draw_bevel_gear_pair(ms, (0, 0), scale=1)
    axes = list(ms.query('LINE[layer=="中心线"]'))
    if len(axes) < 2:
        r.failures.append(("中心线数", 2, len(axes)))
        return r
    a, b = axes[0], axes[1]
    va = (a.dxf.end - a.dxf.start).normalize()
    vb = (b.dxf.end - b.dxf.start).normalize()
    r.expect("两轴点积（正交→0）", va.dot(vb), 0.0, tol=1e-6)
    return r


def check_spring_coils(n: int = 8, d: float = 6.0, D: float = 60.0,
                       free_length: float = 80.0) -> CheckResult:
    """压缩弹簧：圈数生效（截面数随 n 变化）、簧丝不重叠。"""
    from ..standards import mechanical as mech

    r = CheckResult(name=f"2D 压缩弹簧 n={n}")
    ms = _new_ms(1)
    try:
        mech.draw_compression_spring(ms, (0, 0), d=d, D=D, n=n,
                                     free_length=free_length, scale=1)
    except ValueError as exc:
        r.expect_true("弹簧尺寸可实现", False, str(exc))
        return r
    circles = list(ms.query("CIRCLE"))
    r.expect_true("簧丝截面数", len(circles) == 2 * n, f"{len(circles)} 个，预期 {2*n}")
    r.expect_true("簧丝直径", all(abs(2 * c.dxf.radius - d) < 1e-6 for c in circles),
                  f"预期 {d} mm")
    worst = None
    for i in range(len(circles)):
        for j in range(i + 1, len(circles)):
            a, b = circles[i], circles[j]
            gap = a.dxf.center.distance(b.dxf.center) - (a.dxf.radius + b.dxf.radius)
            if worst is None or gap < worst[0]:
                worst = (gap, a.dxf.center.distance(b.dxf.center),
                         a.dxf.radius + b.dxf.radius)
    if worst is not None:
        r.expect_true("簧丝截面不相交（圆心距 ≥ 半径之和）", worst[0] >= -1e-6,
                      f"最小间距 {worst[0]:.3f} mm（圆心距 {worst[1]:.3f} < 半径和 {worst[2]:.3f}）")
    # 截面不越出边界：簧丝圆必须落在自由高度 [0, free_length] 内
    if circles:
        outside = [c for c in circles
                   if c.dxf.center.x - c.dxf.radius < -1e-6
                   or c.dxf.center.x + c.dxf.radius > free_length + 1e-6]
        r.expect_true("簧丝截面不越出自由高度边界", not outside,
                      f"{len(outside)} 个圆越界（[0, {free_length}]）")
    return r


def check_pulley_is_not_spring() -> CheckResult:
    """带轮：必须是带轮特征（轮缘+轮毂+轴孔），不能是弹簧。"""
    from ..standards import mechanical as mech
    r = CheckResult(name="2D V带轮")
    ms = _new_ms(1)
    fn = getattr(mech, "draw_pulley", None)
    if fn is None:
        r.failures.append(("draw_pulley 存在", True, "未实现（曾用弹簧冒充）"))
        return r
    fn(ms, (0, 0), scale=1)
    polys = list(ms.query("LWPOLYLINE"))
    r.expect_true("至少 3 个矩形轮廓（轮缘/轮毂/轴孔）", len(polys) >= 3,
                  f"实际 {len(polys)} 个")
    # 弹簧冒充的特征是大量小圆，带轮不应有
    circles = list(ms.query("CIRCLE"))
    r.expect_true("不是弹簧（无簧丝小圆）", len(circles) == 0,
                  f"实际有 {len(circles)} 个圆")
    return r


# ══════════════════════════════════════════════════════════
#  L3 STEP 实体级校验
# ══════════════════════════════════════════════════════════

def check_step_shape(shape, name: str = "STEP 实体",
                     expect_size: Optional[Tuple[float, float, float]] = None,
                     expect_solids: int = 1,
                     tol: float = 0.01) -> CheckResult:
    """校验 STEP 实体：有效性、实体数、包围盒尺寸。"""
    r = CheckResult(name=name)
    try:
        solids = shape.solids()
    except Exception as e:
        r.failures.append(("取实体", "成功", f"异常 {e}"))
        return r
    r.expect("实体数", len(solids), expect_solids, tol=0)

    if expect_size is not None:
        try:
            size = tuple(shape.bounding_box().size)
            for i, (axis, exp) in enumerate(zip("XYZ", expect_size)):
                if exp is None:
                    continue
                r.expect(f"包围盒 {axis}", size[i], exp,
                         tol=max(abs(exp) * 1e-4, tol))
        except Exception as e:
            r.failures.append(("包围盒", "可读", f"异常 {e}"))

    if solids:
        try:
            # build123d 0.11 起 is_valid 是属性，更早版本是方法
            def _valid(s):
                v = s.is_valid
                return v() if callable(v) else bool(v)
            invalid = [s for s in solids if not _valid(s)]
            r.expect_true("实体有效性(is_valid)", not invalid,
                          f"{len(invalid)} 个无效实体")
        except Exception as e:
            r.warn(f"is_valid 检查不可用：{e}")
    return r


def check_gear_slot_through(b: float = 25.0, m: float = 4.0,
                            z: int = 20) -> CheckResult:
    """三维齿轮：齿槽必须沿齿宽贯穿（近端面截面外边界须离开齿顶圆）。"""
    from . import step_bridge as st
    bd = st._bd()
    r = CheckResult(name=f"3D 齿轮齿槽贯穿 b={b}")
    try:
        gear = st.make_spur_gear_3d(m=m, z=z, b=b)
    except Exception as e:
        r.failures.append(("生成齿轮", "成功", f"异常 {e}"))
        return r
    ra = m * (z + 2) / 2
    try:
        sec = bd.section(gear, section_by=bd.Plane.XY.offset(b / 2 - 0.1))
        outer = max(sec.faces(), key=lambda f: f.area).outer_wire()
        radii = [math.hypot(v.X, v.Y) for v in outer.vertices()]
        min_r = min(radii)
        r.expect("齿根圆半径", min_r, m * (z - 2.5) / 2, tol=0.001)
        r.expect("齿顶圆半径", max(radii), ra, tol=0.001)
        # 若齿槽贯穿，近端面必然出现齿槽缺口 → 最小半径明显小于齿顶圆
        r.expect_true("齿槽贯穿到端面",
                      min_r < ra * 0.99,
                      f"近端面最小半径 {min_r:.2f}，齿顶圆 {ra:.2f}"
                      f"（若不小于则齿槽未贯穿，形成封闭孔）")
    except Exception as e:
        r.failures.append(("截面分析", "成功", f"异常 {e}"))
    return r


# ══════════════════════════════════════════════════════════
#  汇总入口
# ══════════════════════════════════════════════════════════

def run_all_mechanical_checks() -> List[CheckResult]:
    """跑一遍全部机械建模自检，返回结果列表（供 CLI 与测试复用）。"""
    results: List[CheckResult] = [
        check_spur_gear_2d(),
        check_stepped_shaft_2d(),
        check_cam_lobes(4),
        check_cam_lobes(1),
        check_bearing_balls(),
        check_bolt_assembly(),
        check_key_length("A", 40),
        check_key_length("B", 40),
        check_key_length("C", 40),
        check_bevel_axes(),
        check_spring_coils(8),
        check_pulley_is_not_spring(),
    ]
    # 3D 部分需要 build123d，未装则跳过（但必须给出可见提示，不能静默）
    try:
        from . import step_bridge as st
        bd = st._bd()
    except ImportError as e:
        r = CheckResult(name="3D STEP 实体（build123d）")
        r.warn(f"跳过 3D 检查：{e}")
        results.append(r)
        return results

    # v1.6.1：圆锥检查改走 StepAssembly.add_cone（原直接 bd.Cone(10,5,30)
    # 绕过了 add_cone 的参数修正逻辑，测的不是产品代码路径）
    try:
        asm = st.StepAssembly("cone-check")
        cone = asm.add_cone(10, 30)
        results.append(check_step_shape(
            cone, "3D 圆锥 r=10 h=30", expect_size=(20, 20, 30)))
    except Exception as e:
        rc = CheckResult(name="3D 圆锥 r=10 h=30")
        rc.failures.append(("生成圆锥", "成功", f"异常 {e}"))
        results.append(rc)

    for _fn, _args, _name, _kw in [
        (st.make_stepped_shaft_3d, ([40, 55, 40, 30], [60, 35, 45, 25]),
         "3D 阶梯轴 165×55×55", {"expect_size": (165, 55, 55)}),
        (st.make_key_3d, ("A", 8, 7, 32),
         "3D 圆头平键 32×8×7", {"expect_size": (32, 8, 7)}),
        (st.make_cyl_tank_3d, (100, 200), "3D 圆筒罐 D100 H200",
         {"expect_solids": 1}),
    ]:
        try:
            results.append(check_step_shape(_fn(*_args), _name, **_kw))
        except Exception as e:
            rc = CheckResult(name=_name)
            rc.failures.append(("生成实体", "成功", f"异常 {e}"))
            results.append(rc)
    for b in (25.0, 6.0):
        try:
            results.append(check_gear_slot_through(b))
        except Exception as e:
            rc = CheckResult(name=f"3D 齿轮齿槽贯穿 b={b}")
            rc.failures.append(("齿槽贯穿检查", "成功", f"异常 {e}"))
            results.append(rc)
    return results


def format_report(results: List[CheckResult]) -> str:
    """把结果列表渲染成便于阅读的文本报告。"""
    lines = []
    total_pass = sum(r.passed for r in results)
    failed = [r for r in results if not r.ok]
    lines.append(f"机械建模自检：{len(results)} 组，断言 {total_pass} 项通过，"
                 f"{len(failed)} 组失败")
    lines.append("=" * 58)
    for r in results:
        mark = "PASS" if r.ok else "FAIL"
        lines.append(f"[{mark}] {r.summary()}")
    return "\n".join(lines)


if __name__ == "__main__":
    print(format_report(run_all_mechanical_checks()))
