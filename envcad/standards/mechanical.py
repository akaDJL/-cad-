"""机械制造制图 v1.0（GB/T 4459.2 / 4459.3 / 4459.4 / 4459.5）。

齿轮、轴系、轴承、连接件、弹簧、工艺结构——核心机械零件简图。
纯 ezdxf，零新依赖。所有参数由 Agent 搜索后传入。

## 6 大类 19 函数：
  传动件: spur_gear / helical_gear / bevel_gear_pair / worm_gear_pair
          cam_disk / chain_sprocket / coupling / pulley
  轴系:   stepped_shaft / spline_shaft
  轴承:   rolling_bearing
  连接件: key / thread / bolt_connection
  弹簧:   compression_spring / extension_spring
  附件:   circlip / oil_seal / center_hole
"""
from __future__ import annotations

import math
from typing import List, Optional, Tuple

from ezdxf.enums import TextEntityAlignment

from ..utils import _r, _tri
from ..engine.part_geometry import bore_slot, gear_profile, shaft_geometry, key_dimensions


def _positive(**dimensions):
    for name, value in dimensions.items():
        if not math.isfinite(value) or value <= 0:
            raise ValueError(f"{name} 必须是有限正数")


def _count(value, name, minimum=1):
    if not isinstance(value, int) or isinstance(value, bool) or value < minimum:
        raise ValueError(f"{name} 必须是 ≥ {minimum} 的整数")


def _add_params_text(msp, items, ox, oy, s):
    """在指定位置添加参数文本。"""
    y = oy
    for k, v in (items or {}).items():
        t = msp.add_text(f"{k}: {v}", dxfattribs={
            "layer": "文字", "height": 2.0 * s, "style": "HZ"})
        t.set_placement((ox, y), align=TextEntityAlignment.TOP_LEFT)
        y -= 2.5 * s


def _center_line(msp, cx, cy, length, direction="h", s=100.0):
    """画中心线（点画线）。"""
    hl = length / 2
    if direction == "h":
        msp.add_line((cx - hl, cy), (cx + hl, cy),
                     dxfattribs={"layer": "中心线", "linetype": "CENTER"})
    else:
        msp.add_line((cx, cy - hl), (cx, cy + hl),
                     dxfattribs={"layer": "中心线", "linetype": "CENTER"})


# ═══════════════════════════════════════════════
# 齿轮 — GB/T 4459.2
# ═══════════════════════════════════════════════

def _gear_outline(msp, cx, cy, profile, layer):
    """齿面用渐开线插值点连线，齿顶与齿根用 DXF bulge 精确表示圆弧。"""
    points = []

    def vertex(radius, angle, sweep=0):
        points.append((cx + radius * math.cos(angle), cy + radius * math.sin(angle),
                       math.tan(sweep / 4)))

    for i in range(profile.teeth):
        a = i * profile.pitch
        root = profile.root_angle
        if profile.radial_transition:
            vertex(profile.rf, a - root)
        for r, theta in profile.flank[:-1]:
            vertex(r, a - theta)
        tip = profile.flank[-1][1]
        vertex(profile.ra, a - tip, 2 * tip)
        for r, theta in reversed(profile.flank[1:]):
            vertex(r, a + theta)
        if profile.radial_transition:
            vertex(profile.rb, a + root)
        vertex(profile.rf, a + root, profile.pitch - 2 * root)
    msp.add_lwpolyline(points, format="xyb", close=True, dxfattribs={"layer": layer})


def draw_spur_gear(msp, origin, m=5.0, z=20, b=25.0,
                   scale=100.0, label="", params=None,
                   layer="粗实线", tracker=None, bore=None, pressure_angle=20.0,
                   detailed=False, keyway_width=None, keyway_depth=None):
    """直齿轮端视图和轴向视图。bore=0 表示实心，detailed=True 绘制渐开线轮廓。"""
    s = scale
    before = len(msp)
    ox, oy = _r(*origin)
    profile = gear_profile(m, z, b, bore, pressure_angle)
    r, ra, rf = profile.rp, profile.ra, profile.rf
    if params and any(name in params for name in ("d", "da", "df")):
        # 兼容旧简图的自定义直径，仅适用于简化模式。
        if detailed:
            raise ValueError("详细齿形由模数和齿数确定，不能另行覆盖直径")
        r = params.get("d", 2 * r) / 2
        ra = params.get("da", 2 * ra) / 2
        rf = params.get("df", 2 * rf) / 2
        if not profile.bore / 2 < rf < r < ra:
            raise ValueError("应满足 轴孔直径 < 齿根圆直径 < 分度圆直径 < 齿顶圆直径")
    slot = bore_slot(profile.bore, rf, keyway_width, keyway_depth)
    cx, cy = ox + ra + 5 * s, oy
    _center_line(msp, cx, cy, 2 * ra + 4 * s, "h", s)
    _center_line(msp, cx, cy, 2 * ra + 4 * s, "v", s)
    if detailed:
        _gear_outline(msp, cx, cy, profile, layer)
    else:
        msp.add_circle((cx, cy), ra, dxfattribs={"layer": layer})
        msp.add_circle((cx, cy), rf, dxfattribs={"layer": "细实线"})
    msp.add_circle((cx, cy), r, dxfattribs={"layer": "中心线", "linetype": "CENTER"})
    if slot:
        w, y, top = slot.half_width, slot.chord_y, slot.top_y
        bulge = math.tan((math.pi - math.atan2(w, y)) / 4)
        msp.add_lwpolyline([(cx - w, cy + y, bulge), (cx, cy - profile.bore / 2, bulge),
                            (cx + w, cy + y, 0), (cx + w, cy + top, 0), (cx - w, cy + top, 0)],
                           format="xyb", close=True, dxfattribs={"layer": layer})
    elif profile.bore:
        msp.add_circle((cx, cy), profile.bore / 2, dxfattribs={"layer": layer})

    # 右侧轴向视图：宽度 b、高度 da，孔的投影为两条虚线。
    x = cx + ra + 10 * s
    msp.add_lwpolyline([(x, cy - ra), (x + b, cy - ra),
                        (x + b, cy + ra), (x, cy + ra)],
                       close=True, dxfattribs={"layer": layer})
    _center_line(msp, x + b / 2, cy, b + 4 * s, "h", s)
    for sign in (-1, 1):
        for radius, style in ((r, "CENTER"), (rf, "CONTINUOUS"), (profile.bore / 2, "DASHED")):
            if radius:
                y = cy + sign * radius
                msp.add_line((x, y), (x + b, y), dxfattribs={
                    "layer": "中心线" if style == "CENTER" else "细实线", "linetype": style})

    if slot:
        y = cy + slot.top_y
        msp.add_line((x, y), (x + b, y), dxfattribs={"layer": "细实线", "linetype": "DASHED"})

    if label:
        t = msp.add_text(label, dxfattribs={
            "layer": "文字-标题", "height": 3 * s, "style": "HZ"})
        t.set_placement((cx, cy - ra - 4 * s), align=TextEntityAlignment.MIDDLE_CENTER)
    notes = {"m": m, "z": z, "b": b, "轴孔": f"{profile.bore:g}", "压力角": f"{pressure_angle:g}°"}
    if slot:
        notes.update({"槽宽": keyway_width, "槽深": keyway_depth})
    if params:
        notes.update({k: v for k, v in params.items() if k not in notes})
    _add_params_text(msp, notes, cx - ra, cy + ra + (len(notes) * 2.5 + 4) * s, s)
    _track_new_entities(tracker, msp, before)
    return (x + b + 4 * s, cy - ra - 10 * s)


def draw_helical_gear(msp, origin, m=5.0, z=20, b=25.0, beta=15.0,
                      scale=100.0, label="", params=None,
                      layer="粗实线", tracker=None):
    """斜齿圆柱齿轮简化画法（侧视图+三条螺旋角示意线）。
    m=模数 z=齿数 b=齿宽(mm) beta=螺旋角(°)。

    v1.6.1：补 b 参数（参数化注册表传 b，原签名缺 b → TypeError）；
    齿宽参与示意图宽度，并在参数文字中体现。
    """
    s = scale
    before = len(msp)
    ox, oy = _r(*origin)
    _count(z, "齿数", 3)
    _positive(m=m, b=b)
    d = m * z; da = d + 2 * m
    if params:
        da = params.get("da", da); d = params.get("d", d)
    if not 0 < d < da or not -90 < beta < 90:
        raise ValueError("斜齿轮直径或螺旋角无效")
    r, ra = d / 2, da / 2          # 实物半径（mm）
    cx, cy = ox + ra + 5 * s, oy

    _center_line(msp, cx, cy, da + 4 * s, "h", s)
    _center_line(msp, cx, cy, da + 4 * s, "v", s)
    msp.add_circle((cx, cy), ra, dxfattribs={"layer": layer})
    msp.add_circle((cx, cy), r, dxfattribs={"layer": "中心线", "linetype": "CENTER"})
    # 三条螺旋斜线：倾角随 beta 变化，长度随齿宽 b 占直径的比例变化
    angle = math.radians(beta)
    half_length = min(b / (2 * math.cos(angle)), ra - 0.4 * r)
    dx, dy = half_length * math.sin(angle), half_length * math.cos(angle)
    for sign in [-1, 0, 1]:
        x0 = cx + sign * r * 0.4
        msp.add_line((x0 - dx, cy - dy), (x0 + dx, cy + dy),
                     dxfattribs={"layer": "细实线"})

    if label:
        t = msp.add_text(label, dxfattribs={
            "layer": "文字-标题", "height": 3 * s, "style": "HZ"})
        t.set_placement((cx, cy - ra - 4 * s),
                        align=TextEntityAlignment.MIDDLE_CENTER)
    _add_params_text(msp, {"m": m, "z": z, "b": b, "beta": beta},
                     cx - ra, cy + ra + 13 * s, s)
    _track_new_entities(tracker, msp, before)
    return (cx + ra + 5 * s, cy - ra - 8 * s)


def draw_bevel_gear_pair(msp, origin, m=5.0, z1=20, z2=30,
                         scale=100.0, label="", params=None,
                         layer="粗实线", tracker=None):
    """锥齿轮副简化画法（正交轴，两轴严格 90°）。

    v1.6 修复：原两条中心线一条是斜线（连接到 cx2+..., cy2-r2*0.5），
    点积 -0.11 → 夹角 96.4°。改为：水平轴过锥顶，竖直轴过锥顶，正交。
    几何 1:1 毫米。
    """
    s = scale
    before = len(msp)
    ox, oy = _r(*origin)
    _count(z1, "小齿轮齿数", 3)
    _count(z2, "大齿轮齿数", 3)
    _positive(m=m)
    r1 = m * z1 / 2; r2 = m * z2 / 2          # 实物半径（mm）
    # 锥顶（两轴交点）
    cx, cy = ox + r1, oy + r1

    # 小锥齿轮（左，轴线水平）：以锥顶为右端点的梯形
    msp.add_lwpolyline([
        (cx - r1 * 1.4, cy - r1 * 0.55), (cx, cy - r1 * 0.55),
        (cx, cy + r1 * 0.55), (cx - r1 * 1.4, cy + r1 * 0.55),
    ], close=True, dxfattribs={"layer": layer})
    # 大锥齿轮（下，轴线竖直）：以锥顶为上端点的梯形
    msp.add_lwpolyline([
        (cx - r2 * 0.55, cy), (cx + r2 * 0.55, cy),
        (cx + r2 * 0.55, cy - r2 * 1.4), (cx - r2 * 0.55, cy - r2 * 1.4),
    ], close=True, dxfattribs={"layer": layer})

    # 两条中心线：水平轴 + 竖直轴，均过锥顶 (cx, cy)，严格正交
    msp.add_line((cx - r1 * 1.4 - 6 * s, cy), (cx + 8 * s, cy),
                 dxfattribs={"layer": "中心线", "linetype": "CENTER"})
    msp.add_line((cx, cy + 8 * s), (cx, cy - r2 * 1.4 - 6 * s),
                 dxfattribs={"layer": "中心线", "linetype": "CENTER"})

    if label:
        t = msp.add_text(label, dxfattribs={
            "layer": "文字-标题", "height": 3 * s, "style": "HZ"})
        t.set_placement((cx, cy - r2 * 1.4 - 10 * s),
                        align=TextEntityAlignment.MIDDLE_CENTER)
    _track_new_entities(tracker, msp, before)
    return (cx + r2 * 0.55 + 6 * s, cy - r2 * 1.4 - 14 * s)


def draw_worm_gear_pair(msp, origin, m=4.0, z1=2, z2=30, q=10.0,
                        scale=100.0, label="", params=None,
                        layer="粗实线", tracker=None):
    """蜗轮蜗杆副简化画法。q=直径系数，z1=蜗杆头数，z2=蜗轮齿数。几何 1:1 毫米。

    v1.6.1：蜗杆头数 z1 参与图形（蜗杆轴向按 z1 画螺旋线示意），
    改 z1 图形与参数文字均有可见变化。
    """
    s = scale
    before = len(msp)
    ox, oy = _r(*origin)
    _count(z1, "蜗杆头数")
    _count(z2, "蜗轮齿数", 3)
    _positive(m=m, q=q)
    dw = m * q; dg = m * z2; rw, rg = dw / 2, dg / 2
    cx_w, cy_w = ox + rg + rw + 5 * s, oy
    n_threads = z1

    # 蜗杆（横置，轴向沿 x）
    msp.add_lwpolyline([
        (cx_w - rw, cy_w - rw * 0.5), (cx_w + rw, cy_w - rw * 0.5),
        (cx_w + rw, cy_w + rw * 0.5), (cx_w - rw, cy_w + rw * 0.5),
    ], close=True, dxfattribs={"layer": layer})
    # 蜗杆螺旋线示意：按头数 z1 画斜线（贯穿蜗杆轴向长度）
    for k in range(n_threads):
        frac = (k + 0.5) / n_threads - 0.5
        x_k = cx_w + frac * 2 * rw * 0.8
        msp.add_line((x_k - rw * 0.25, cy_w - rw * 0.5),
                     (x_k + rw * 0.25, cy_w + rw * 0.5),
                     dxfattribs={"layer": "细实线"})
    cx_g, cy_g = cx_w - rw, cy_w - rg - 2 * s
    msp.add_circle((cx_g, cy_g), rg, dxfattribs={"layer": layer})
    msp.add_arc((cx_g, cy_g), rg + rw * 0.3, 150, 210,
                dxfattribs={"layer": "细实线"})
    _center_line(msp, cx_w, cy_w, dw + 8 * s, "h", s)
    _center_line(msp, cx_g, cy_g, dg + 10 * s, "v", s)

    if label:
        t = msp.add_text(label, dxfattribs={
            "layer": "文字-标题", "height": 3 * s, "style": "HZ"})
        t.set_placement((cx_g, cy_g - rg - 5 * s),
                        align=TextEntityAlignment.MIDDLE_CENTER)
    _add_params_text(msp, {"m": m, "z1": n_threads, "z2": z2, "q": q},
                     ox, oy + 7 * s, s)
    _track_new_entities(tracker, msp, before)
    return (cx_w + rw + 5 * s, cy_g - rg - 10 * s)


# ═══════════════════════════════════════════════
# 轴 — GB/T 4459.3
# ═══════════════════════════════════════════════

def draw_stepped_shaft(msp, origin, diameters=None, lengths=None,
                       length=None, diameter=None,
                       scale=100.0, label="", params=None,
                       layer="粗实线", tracker=None, n_steps=None,
                       keyway_width=None, keyway_depth=None, keyway_length=None,
                       keyway_segment=None, with_keyway=None):
    """阶梯轴（多段圆柱 + 倒角/退刀槽 + 中心孔 + 键槽）。
    diameters=[40,55,40,30](mm), lengths=[60,35,45,25](mm)。
    length: 仅给总长时按比例缩放各段（参数化入口 "轴长150mm"）。
    diameter: 仅给轴径时各段统一取该值。n_steps 指分段数，未指定段长时均分总长。
    键槽默认在第二段，单段轴仅在指定键槽时绘制。槽宽见局部俯视图。

    v1.6.1 修复：
      0) 二维与三维共用参数校验：段数不一致/空/非正数直接 ValueError（原静默
         zip 截断、单段轴访问下标 1 崩溃）；
      1) 键槽贴轴表面（槽口 y = y_mid + 半径），原实现槽顶越出轴段半径；
      2) 几何 1:1 毫米，仅字高/间距乘 scale；中心线覆盖整根轴。
    """
    s = scale
    before = len(msp)
    ox, oy = _r(*origin)
    # 单独调用二维简图时保留旧版默认键槽。联合出图显式指定是否开槽。
    if with_keyway is None and all(v is None for v in
                                   (keyway_width, keyway_depth, keyway_length, keyway_segment)):
        count = n_steps if n_steps is not None else (len(lengths) if lengths is not None else 4)
        with_keyway = count >= 2
    spec = shaft_geometry(diameters, lengths, length=length, diameter=diameter, n_steps=n_steps,
                          keyway_width=keyway_width, keyway_depth=keyway_depth,
                          keyway_length=keyway_length, keyway_segment=keyway_segment,
                          with_keyway=with_keyway)
    diameters, lengths = spec.diameters, spec.lengths

    x = ox; y_mid = oy; half_w_max = max(diameters) / 2
    pts_upper = [(x, y_mid)]
    for dia, length in zip(diameters, lengths):
        hw = dia / 2
        pts_upper.append((x, y_mid + hw))
        x += length
        pts_upper.append((x, y_mid + hw))
    pts_upper.append((x, y_mid))
    pts_lower = [(px, 2 * y_mid - py) for px, py in reversed(pts_upper)]
    msp.add_lwpolyline(pts_upper + pts_lower[1:-1], close=True,
                       dxfattribs={"layer": layer})
    total_len = x - ox
    # 中心线：从轴左端外 3s 到右端外 3s，中点严格在 y_mid
    _center_line(msp, ox + total_len / 2, y_mid, total_len + 6 * s, "h", s)
    if n_steps is not None:
        boundary = ox
        for i in range(1, n_steps):
            boundary += lengths[i - 1]
            if diameters[i - 1] == diameters[i]:
                msp.add_line((boundary, oy - diameters[i] / 2),
                             (boundary, oy + diameters[i] / 2),
                             dxfattribs={"layer": "细实线", "linetype": "CENTER"})
    if spec.slot:
        slot = spec.slot
        x_kc = ox + slot.center
        left, right = x_kc - slot.length / 2, x_kc + slot.length / 2
        top = y_mid + slot.radius
        bottom = top - slot.depth
        msp.add_lwpolyline([(left, bottom), (right, bottom), (right, top), (left, top)],
                           close=True, dxfattribs={"layer": "细实线"})
        y = oy + half_w_max + 5 * s
        msp.add_lwpolyline([(left, y), (right, y), (right, y + slot.width),
                            (left, y + slot.width)], close=True, dxfattribs={"layer": layer})
        _add_params_text(msp, {"槽长": f"{slot.length:g}", "槽宽": f"{slot.width:g}",
                               "槽深": f"{slot.depth:g}"}, right + 3 * s, y + max(6 * s, slot.width), s)
    # 中心孔符号
    ch_r = min(1.5 * s, diameters[0] / 4)
    msp.add_lwpolyline([(ox, oy - ch_r), (ox - ch_r * 1.5, oy), (ox, oy + ch_r)],
                       close=False, dxfattribs={"layer": "细实线"})

    if label:
        t = msp.add_text(label, dxfattribs={
            "layer": "文字-标题", "height": 3 * s, "style": "HZ"})
        t.set_placement((ox + (x - ox) / 2, y_mid - half_w_max - 5 * s),
                        align=TextEntityAlignment.MIDDLE_CENTER)
    _track_new_entities(tracker, msp, before)
    return (x + 5 * s, y_mid - half_w_max - 12 * s)


def draw_spline_shaft(msp, origin, d=40.0, z=6, L=80.0,
                      scale=100.0, label="", params=None,
                      layer="粗实线", tracker=None):
    """花键轴（矩形花键简化画法：外径+内径+截面齿形）。v1.6：几何 1:1 毫米。"""
    s = scale
    before = len(msp)
    ox, oy = _r(*origin)
    _positive(d=d, L=L)
    _count(z, "花键齿数", 3)
    R = d / 2; r_inner = R * 0.85; length = L

    msp.add_lwpolyline([
        (ox, oy - R), (ox + length, oy - R),
        (ox + length, oy + R), (ox, oy + R),
    ], close=True, dxfattribs={"layer": layer})
    msp.add_line((ox, oy - r_inner), (ox + length, oy - r_inner),
                 dxfattribs={"layer": "细实线"})
    msp.add_line((ox, oy + r_inner), (ox + length, oy + r_inner),
                 dxfattribs={"layer": "细实线"})
    # 中心线覆盖整根花键轴（含两端外延）
    _center_line(msp, ox + length / 2, oy, length + 6 * s, "h", s)
    # 截面圆
    cx_s = ox + length + R + 8 * s
    msp.add_circle((cx_s, oy), R, dxfattribs={"layer": layer})
    msp.add_circle((cx_s, oy), r_inner, dxfattribs={"layer": "细实线"})
    _center_line(msp, cx_s, oy, d + 4 * s, "h", s)
    _center_line(msp, cx_s, oy, d + 4 * s, "v", s)
    for i in range(z):
        a = 2 * math.pi * i / z
        msp.add_line((cx_s + r_inner * math.cos(a), oy + r_inner * math.sin(a)),
                     (cx_s + R * math.cos(a), oy + R * math.sin(a)),
                     dxfattribs={"layer": "细实线"})

    if label:
        t = msp.add_text(label, dxfattribs={
            "layer": "文字-标题", "height": 3 * s, "style": "HZ"})
        t.set_placement((cx_s, oy - R - 5 * s),
                        align=TextEntityAlignment.MIDDLE_CENTER)
    _track_new_entities(tracker, msp, before)
    return (cx_s + R + 3 * s, oy - R - 10 * s)


# ═══════════════════════════════════════════════
# 滚动轴承
# ═══════════════════════════════════════════════

def draw_rolling_bearing(msp, origin, b_type="deep_groove",
                         d=40.0, D=80.0, B=18.0,
                         inner_d=None, outer_d=None, width=None,
                         scale=100.0, label="", params=None,
                         layer="粗实线", tracker=None):
    """滚动轴承简化画法（深沟球/角接触/圆锥滚子）。d=内径 D=外径 B=宽度(mm)。

    v1.6 修复：几何 1:1 毫米；中心线覆盖全宽。
    v1.6.1 修复：
      1) 滚珠相交：原来固定 3 个/排，间距 = B/3 = 6mm，球径 = 0.28*(D-d)/2*2
         = 11.2mm → 相邻球重叠 5.2mm。改为按「球径 ≤ 间距*0.9」自动求每排
         个数（球径同时 ≤ 滚道径向间隙的 0.8），保证相邻圆不交、不越出边界；
      2) 参数化别名 inner_d/outer_d/width 映射到 d/D/B；
      3) b_type 参与图形（角接触/圆锥滚子画不同的滚子形状）。
    """
    s = scale
    before = len(msp)
    ox, oy = _r(*origin)
    if inner_d is not None: d = float(inner_d)
    if outer_d is not None: D = float(outer_d)
    if width is not None: B = float(width)
    R_out = D / 2; R_in = d / 2; w = B
    _positive(d=d, D=D, B=B)
    if R_out <= R_in:
        raise ValueError(f"滚动轴承尺寸无效：内径 {d} 外径 {D} 宽 {B}")
    cx, cy = ox + R_out + 5 * s, oy
    # 外圈
    msp.add_lwpolyline([
        (cx - w / 2, cy - R_out), (cx + w / 2, cy - R_out),
        (cx + w / 2, cy + R_out), (cx - w / 2, cy + R_out),
    ], close=True, dxfattribs={"layer": layer})
    # 内圈
    msp.add_lwpolyline([
        (cx - w / 2, cy - R_in), (cx + w / 2, cy - R_in),
        (cx + w / 2, cy + R_in), (cx - w / 2, cy + R_in),
    ], close=True, dxfattribs={"layer": layer})
    # 滚动体：上下两排，沿宽度均布于径向中线。
    # v1.6.1：球径同时受「滚道径向间隙」与「相邻球心距」约束——
    #   每排 3 个（宽度太窄则 1 个），r_ball = min(径向间隙*0.8, 0.45*间距)，
    #   保证 2*r_ball <= 0.9*间距，相邻圆不再相交（原 11.2mm 球 / 6mm 间距）。
    r_radial = (R_out - R_in) / 2 * 0.8
    r_mid = (R_out + R_in) / 2
    n_per_row = 3 if w >= 6.0 else 1
    r_ball = min(r_radial, 0.45 * w / n_per_row)
    if r_ball <= 0:
        raise ValueError(f"滚动轴承宽度 {w} 过小，无法布置滚动体")
    if b_type in ("angular_contact", "taper", "conical"):
        # 角接触/圆锥滚子：画斜置滚子（斜线框）
        for i in range(n_per_row):
            bx = cx - w / 2 + w * (i + 0.5) / n_per_row
            for sign in (-1, 1):
                msp.add_lwpolyline([
                    (bx - r_ball * 0.6, cy + sign * r_mid),
                    (bx + r_ball * 0.6, cy + sign * (r_mid + r_ball * 1.2)),
                ], close=False, dxfattribs={"layer": "细实线"})
    else:
        for i in range(n_per_row):
            bx = cx - w / 2 + w * (i + 0.5) / n_per_row
            for sign in (-1, 1):
                msp.add_circle((bx, cy + sign * r_mid), r_ball,
                               dxfattribs={"layer": "细实线"})
    _center_line(msp, cx, cy, w + 8 * s, "h", s)

    if label:
        t = msp.add_text(label, dxfattribs={
            "layer": "文字-标题", "height": 3 * s, "style": "HZ"})
        t.set_placement((cx, cy - R_out - 5 * s),
                        align=TextEntityAlignment.MIDDLE_CENTER)
    _add_params_text(msp, {"d": d, "D": D, "B": B, "type": b_type},
                     cx + w / 2 + 6 * s, oy + 7 * s, s)
    _track_new_entities(tracker, msp, before)
    return (cx + w / 2 + 3 * s, cy - R_out - 10 * s)


# ═══════════════════════════════════════════════
# 连接件
# ═══════════════════════════════════════════════

def draw_key(msp, origin, k_type="A", b=10.0, h=8.0, L=40.0,
             width=None, height=None, length=None, key_type=None,
             scale=100.0, label="", params=None,
             layer="粗实线", tracker=None):
    """键（平键/半圆键）简图。k_type: A(圆头)/B(方头)/C(单圆头)/woodruff(半圆)。

    v1.6 修复：
      1) 几何 1:1 毫米；
      2) 原轮廓把两端各内收 bw*0.2，导致 L=40 实测 38。B 型是方头，长度
         必须严格等于 L；A 型圆头两端为半圆，总长也是 L（半圆各占 b/2）。
    v1.6.1：兼容参数化注册表字段 width/height/length/key_type（原传 width 报
      TypeError），并输出参数文字。
    """
    s = scale
    before = len(msp)
    ox, oy = _r(*origin)
    k_type, b, h, L = key_dimensions(k_type, b, h, L, width, height, length, key_type)
    bw, bh, bl = b, h, L

    if k_type == "woodruff":
        msp.add_lwpolyline([(ox, oy), (ox + bl, oy),
                            (ox + bl, oy + bh), (ox, oy + bh)],
                           close=True, dxfattribs={"layer": layer})
        msp.add_arc((ox + bl / 2, oy), bw * 0.8, 180, 0,
                    dxfattribs={"layer": "细实线"})
    else:
        # 俯视图可测长度 L、宽度 b，侧视图可测高度 h。
        if k_type == "B":
            msp.add_lwpolyline([(ox, oy), (ox + bl, oy),
                                (ox + bl, oy + bw), (ox, oy + bw)],
                               close=True, dxfattribs={"layer": layer})
        else:
            rr = bw / 2
            left = ox + rr if k_type == "A" else ox
            right = ox + bl - rr
            for y in (oy, oy + bw):
                msp.add_line((left, y), (right, y), dxfattribs={"layer": layer})
            if k_type == "A":
                msp.add_arc((left, oy + rr), rr, 90, 270, dxfattribs={"layer": layer})
            else:
                msp.add_line((left, oy), (left, oy + bw), dxfattribs={"layer": layer})
            msp.add_arc((right, oy + rr), rr, 270, 90, dxfattribs={"layer": layer})
        top = oy - 5 * s
        msp.add_lwpolyline([(ox, top), (ox + bl, top),
                            (ox + bl, top - bh), (ox, top - bh)],
                           close=True, dxfattribs={"layer": layer})

    if label:
        t = msp.add_text(label, dxfattribs={
            "layer": "文字-标题", "height": 2.5 * s, "style": "HZ"})
        t.set_placement((ox + bl / 2, oy - bh - 9 * s),
                        align=TextEntityAlignment.MIDDLE_CENTER)
    _add_params_text(msp, {"type": k_type, "b": b, "h": h, "L": L},
                     ox, oy + max(bw, bh) + 13 * s, s)
    _track_new_entities(tracker, msp, before)
    return (ox + bl + 3 * s, oy - bh - 12 * s)


def draw_thread(msp, origin, t_type="external", d=20.0, L=40.0,
                pitch=2.5, scale=100.0, label="", params=None,
                layer="粗实线", tracker=None):
    """螺纹简化画法（GB/T 4459.1）。external(外螺纹)/internal(内螺纹)。

    v1.6：几何 1:1 毫米；中心线覆盖全长（原 ox-3s 起点偏左、长度不足）。
    """
    s = scale
    before = len(msp)
    ox, oy = _r(*origin)
    _positive(d=d, L=L, pitch=pitch)
    if d <= 1.0825 * pitch:
        raise ValueError("螺纹小径必须为正")
    r = d / 2; r_inner = (d - 1.0825 * pitch) / 2; length = L

    if t_type == "external":
        msp.add_lwpolyline([(ox, oy - r), (ox + length, oy - r),
                            (ox + length, oy + r), (ox, oy + r)],
                           close=True, dxfattribs={"layer": layer})
        margin = length * 0.05
        for sign in [-1, 1]:
            msp.add_line((ox + margin, oy + sign * r_inner),
                         (ox + length - margin, oy + sign * r_inner),
                         dxfattribs={"layer": "细实线"})
    else:
        msp.add_lwpolyline([(ox, oy - r), (ox + length, oy - r),
                            (ox + length, oy + r), (ox, oy + r)],
                           close=True, dxfattribs={"layer": "细实线"})
        margin = length * 0.05
        for sign in [-1, 1]:
            msp.add_line((ox + margin, oy + sign * r_inner),
                         (ox + length - margin, oy + sign * r_inner),
                         dxfattribs={"layer": layer})
    # 中心线：以螺纹段中点为心，长度 = 全长 + 两端各 3s 外延
    _center_line(msp, ox + length / 2, oy, length + 6 * s, "h", s)

    if label:
        t = msp.add_text(label, dxfattribs={
            "layer": "文字-标题", "height": 2.5 * s, "style": "HZ"})
        t.set_placement((ox + length / 2, oy - r - 4 * s),
                        align=TextEntityAlignment.MIDDLE_CENTER)
    _track_new_entities(tracker, msp, before)
    return (ox + length + 5 * s, oy - r - 8 * s)


def draw_bolt_connection(msp, origin, d=12.0, L=50.0, t1=15.0, t2=15.0,
                         scale=100.0, label="", params=None,
                         layer="粗实线", tracker=None):
    """螺栓连接装配图简化画法（GB/T 4459.1）。

    v1.6 修复：原实现把垫圈放在螺杆顶端、螺母又叠在垫圈上，导致
    「螺杆未进入螺母、垫圈悬空」。改为自下而上真实堆叠：
      螺栓头 → 板1 → 板2 → 垫圈（贴板面）→ 螺母（贴垫圈）
      螺杆从头下支承面量起，长度不足以穿过螺母时报错。
    几何 1:1 毫米。
    """
    s = scale
    before = len(msp)
    ox, oy = _r(*origin)
    _positive(d=d, L=L, t1=t1, t2=t2)
    r = d / 2; r_head = r * 1.6; h_head = d * 0.7
    h_nut = d * 0.8; r_nut = r_head
    t1s, t2s = t1, t2

    # ── 自下而上堆叠（全部实物 mm）──
    y_base = oy                       # 螺栓头底面
    y_head_top = y_base + h_head      # 螺栓头顶面 = 板1 底面
    y_p1_top = y_head_top + t1s       # 板1 顶面 = 板2 底面
    y_p2_top = y_p1_top + t2s         # 板2 顶面 = 垫圈底面
    ws = r * 1.4; hs = d * 0.15
    y_w_top = y_p2_top + hs           # 垫圈顶面 = 螺母底面
    y_n_top = y_w_top + h_nut         # 螺母顶面

    # 装配长度校核：螺杆可用长度应覆盖 板1+板2+垫圈+螺母
    need = t1s + t2s + hs + h_nut
    avail = L
    if avail + 1e-6 < need:
        raise ValueError(f"螺栓长度不足：公称长度 {avail:g} mm < 所需 {need:g} mm"
                         f"（板厚 {t1s}+{t2s}、垫圈 {hs:g}、螺母 {h_nut:g}）")

    # 杆端：公称长度 L 从螺栓头支承面（头下）量起
    # v1.6.1 修复：原实现把杆端固定在螺母顶面，L 只参与告警 →
    # 输入 20/50/80 画出来都是 41.4。现在杆端 = y_head_top + L。
    y_rod_top = y_head_top + L

    # 1. 被连接件 板1
    msp.add_lwpolyline([
        (ox - r * 2, y_head_top), (ox + r * 2, y_head_top),
        (ox + r * 2, y_p1_top), (ox - r * 2, y_p1_top),
    ], close=True, dxfattribs={"layer": "细实线"})
    # 2. 被连接件 板2
    msp.add_lwpolyline([
        (ox - r * 2, y_p1_top), (ox + r * 2, y_p1_top),
        (ox + r * 2, y_p2_top), (ox - r * 2, y_p2_top),
    ], close=True, dxfattribs={"layer": "细实线"})
    # 3. 螺栓头
    msp.add_lwpolyline([(ox - r_head, y_base), (ox + r_head, y_base),
                        (ox + r_head, y_head_top), (ox - r_head, y_head_top)],
                       close=True, dxfattribs={"layer": layer})
    # 4. 螺杆：从螺栓头顶面到杆端（长度 = L）
    msp.add_lwpolyline([
        (ox - r, y_head_top), (ox + r, y_head_top),
        (ox + r, y_rod_top), (ox - r, y_rod_top),
    ], close=True, dxfattribs={"layer": layer})
    # 5. 垫圈：紧贴板2顶面
    msp.add_lwpolyline([(ox - ws, y_p2_top), (ox + ws, y_p2_top),
                        (ox + ws, y_w_top), (ox - ws, y_w_top)],
                       close=True, dxfattribs={"layer": "细实线"})
    # 6. 螺母：紧贴垫圈顶面
    msp.add_lwpolyline([
        (ox - r_nut, y_w_top), (ox + r_nut, y_w_top),
        (ox + r_nut, y_n_top), (ox - r_nut, y_n_top),
    ], close=True, dxfattribs={"layer": layer})

    # 中心线：覆盖整个装配高度（取杆端与螺母顶面的较大值）
    y_top_all = max(y_n_top, y_rod_top)
    _center_line(msp, ox, (y_base + y_top_all) / 2, (y_top_all - y_base) + 8 * s, "v", s)

    if label:
        t = msp.add_text(label, dxfattribs={
            "layer": "文字-标题", "height": 3 * s, "style": "HZ"})
        t.set_placement((ox, y_base - 5 * s), align=TextEntityAlignment.MIDDLE_CENTER)
    _track_new_entities(tracker, msp, before)
    return (ox + r_nut + 5 * s, y_base - 8 * s)


# ═══════════════════════════════════════════════
# 弹簧 — GB/T 4459.4
# ═══════════════════════════════════════════════

def _coil_centers(ox, d, D, n, h):
    _positive(d=d, D=D, free_length=h)
    _count(n, "弹簧圈数")
    if D <= d:
        raise ValueError("弹簧中径须大于丝径")
    if n * d > h and not math.isclose(n * d, h, rel_tol=1e-12):
        raise ValueError(f"{n} 圈 × 丝径 {d:g} mm 超过可用长度 {h:g} mm")
    if n == 1:
        return [ox + h / 2]
    pitch = (h - d) / (n - 1)
    return [ox + d / 2 + i * pitch for i in range(n)]


def draw_compression_spring(msp, origin, d=6.0, D=60.0, n=6,
                            free_length=80.0, scale=100.0,
                            label="", params=None,
                            layer="粗实线", tracker=None):
    """压缩弹簧示意。按输入丝径和圈数绘制，空间不足时报错。"""
    s = scale
    before = len(msp)
    ox, oy = _r(*origin)
    half_D, half_d, h = D / 2, d / 2, free_length
    xs = _coil_centers(ox, d, D, n, h)

    # 外轮廓（左半示意、右半剖视）
    msp.add_lwpolyline([(ox, oy - half_D), (ox + h * 0.5, oy - half_D),
                        (ox + h * 0.5, oy + half_D), (ox, oy + half_D)],
                       close=True, dxfattribs={"layer": "细实线"})
    msp.add_lwpolyline([(ox + h * 0.5, oy - half_D), (ox + h, oy - half_D),
                        (ox + h, oy + half_D), (ox + h * 0.5, oy + half_D)],
                       close=True, dxfattribs={"layer": layer})
    # 簧丝截面：按 n 均布
    for x_pos in xs:
        for sign in [-1, 1]:
            msp.add_circle((x_pos, oy + sign * half_D), half_d,
                           dxfattribs={"layer": layer})
    # 上下列连接线（表示簧丝连续）
    if n > 1:
        for sign in (-1, 1):
            msp.add_line((xs[0], oy + sign * half_D),
                         (xs[-1], oy + sign * half_D),
                         dxfattribs={"layer": layer})
    _center_line(msp, ox + h / 2, oy, h + 6 * s, "h", s)

    if label:
        t = msp.add_text(label, dxfattribs={
            "layer": "文字-标题", "height": 3 * s, "style": "HZ"})
        t.set_placement((ox + h / 2, oy - half_D - 5 * s),
                        align=TextEntityAlignment.MIDDLE_CENTER)
    _add_params_text(msp, {"d": d, "D": D, "n": n, "L": h},
                     ox + h / 2, oy + half_D + half_d + 12 * s, s)
    _track_new_entities(tracker, msp, before)
    return (ox + h + 5 * s, oy - half_D - 10 * s)


def draw_extension_spring(msp, origin, d=6.0, D=40.0, n=10,
                          free_length=100.0, scale=100.0,
                          label="", params=None,
                          layer="粗实线", tracker=None):
    """拉伸弹簧示意。free_length 是簧体长度，拉钩另示。"""
    s = scale
    before = len(msp)
    ox, oy = _r(*origin)
    half_D, half_d, h = D / 2, d / 2, free_length
    xs = _coil_centers(ox, d, D, n, h)
    hook_h = half_D * 0.7
    msp.add_lwpolyline([(ox, oy - half_D), (ox + h, oy - half_D),
                        (ox + h, oy + half_D), (ox, oy + half_D)],
                       close=True, dxfattribs={"layer": "细实线"})
    for x_pos in xs:
        for sign in [-1, 1]:
            msp.add_circle((x_pos, oy + sign * half_D), half_d,
                           dxfattribs={"layer": layer})
    for side in [-1, 1]:
        x_hook = ox if side == -1 else ox + h
        pts_hk = [(x_hook, oy + side * half_D),
                  (x_hook - side * hook_h * 0.3, oy + side * (half_D + hook_h)),
                  (x_hook + side * hook_h * 0.2, oy + side * (half_D + hook_h * 0.6)),
                  (x_hook - side * hook_h * 0.2, oy + side * (half_D + hook_h * 0.2))]
        msp.add_lwpolyline(pts_hk, close=True, dxfattribs={"layer": layer})
    _center_line(msp, ox + h / 2, oy, h + 6 * s, "h", s)

    if label:
        t = msp.add_text(label, dxfattribs={
            "layer": "文字-标题", "height": 3 * s, "style": "HZ"})
        t.set_placement((ox + h / 2, oy - half_D - 8 * s),
                        align=TextEntityAlignment.MIDDLE_CENTER)
    _add_params_text(msp, {"d": d, "D": D, "n": n, "L": h},
                     ox + h / 2, oy + half_D + half_d + 12 * s, s)
    _track_new_entities(tracker, msp, before)
    return (ox + h + 5 * s, oy - half_D - 12 * s)


# ═══════════════════════════════════════════════
# 附件
# ═══════════════════════════════════════════════

def draw_circlip(msp, origin, d=30.0, c_type="external",
                 scale=100.0, label="", params=None,
                 layer="粗实线", tracker=None):
    """弹性挡圈简化画法。external(轴用)/internal(孔用)。v1.6：几何 1:1 毫米。"""
    s = scale
    before = len(msp)
    ox, oy = _r(*origin)
    _positive(d=d)
    R = d / 2; r_inner = R * 0.85
    cx, cy = ox + R + 2 * s, oy

    if c_type == "external":
        pts = [(cx + R * math.cos(math.radians(a)),
                cy + R * math.sin(math.radians(a))) for a in range(20, 341, 3)]
        msp.add_lwpolyline(pts, close=False, dxfattribs={"layer": layer})
        r_eye = R * 0.08
        for sign in [-1, 1]:
            msp.add_circle((cx + R * math.cos(math.radians(10 * sign)),
                            cy + R * math.sin(math.radians(10 * sign))),
                           r_eye, dxfattribs={"layer": layer})
    else:
        pts = [(cx + r_inner * math.cos(math.radians(a)),
                cy + r_inner * math.sin(math.radians(a))) for a in range(20, 341, 3)]
        msp.add_lwpolyline(pts, close=False, dxfattribs={"layer": layer})

    _center_line(msp, cx, cy, d + 5 * s, "h", s)
    _center_line(msp, cx, cy, d + 5 * s, "v", s)

    if label:
        t = msp.add_text(label, dxfattribs={
            "layer": "文字-标题", "height": 2.5 * s, "style": "HZ"})
        t.set_placement((cx, cy - R - 4 * s),
                        align=TextEntityAlignment.MIDDLE_CENTER)
    _track_new_entities(tracker, msp, before)
    return (cx + R + 3 * s, cy - R - 6 * s)


def draw_oil_seal(msp, origin, d=40.0, D=62.0, B=8.0,
                  scale=100.0, label="", params=None,
                  layer="粗实线", tracker=None):
    """骨架油封简化画法（半剖）。d=内径 D=外径 B=宽度(mm)。v1.6：几何 1:1 毫米。"""
    s = scale
    before = len(msp)
    ox, oy = _r(*origin)
    _positive(d=d, D=D, B=B)
    if D <= d:
        raise ValueError("油封外径必须大于内径")
    R_out = D / 2; R_in = d / 2; w = B
    cx, cy = ox + R_out + 3 * s, oy

    msp.add_lwpolyline([
        (cx - w / 2, cy - R_out), (cx + w / 2, cy - R_out),
        (cx + w / 2, cy + R_out), (cx - w / 2, cy + R_out),
    ], close=True, dxfattribs={"layer": layer})
    lip_w = w * 0.4; lip_h = (R_out - R_in) * 0.6
    for sign in [-1, 1]:
        y_b = cy + sign * R_in
        msp.add_lwpolyline([(cx - lip_w / 2, y_b), (cx + lip_w / 2, y_b),
                            (cx + lip_w / 3, y_b + sign * lip_h),
                            (cx - lip_w / 3, y_b + sign * lip_h)],
                           close=True, dxfattribs={"layer": layer})
    for sign in [-1, 1]:
        msp.add_circle((cx, cy + sign * (R_in + lip_h * 0.7)),
                       w * 0.08, dxfattribs={"layer": "细实线"})
    _center_line(msp, cx, cy, D + 5 * s, "h", s)

    if label:
        t = msp.add_text(label, dxfattribs={
            "layer": "文字-标题", "height": 2.5 * s, "style": "HZ"})
        t.set_placement((cx, cy - R_out - 4 * s),
                        align=TextEntityAlignment.MIDDLE_CENTER)
    _track_new_entities(tracker, msp, before)
    return (cx + w / 2 + 3 * s, cy - R_out - 6 * s)


def draw_center_hole(msp, origin, h_type="A", d=4.0, D_ref=10.0,
                     scale=100.0, label="", params=None,
                     layer="粗实线", tracker=None):
    """中心孔简化画法（GB/T 145）。A(不带护锥)/B(带护锥)/C(带螺纹)/R(弧形)。
    v1.6：几何 1:1 毫米。
    v1.6.1：h_type 的 B/C/R 各有可见差异（原来只处理 B，A→C 图形无变化）。
    """
    s = scale
    before = len(msp)
    ox, oy = _r(*origin)
    _positive(d=d, D_ref=D_ref)
    if D_ref <= d:
        raise ValueError("中心孔参考直径必须大于孔径")
    half_D = D_ref / 2; half_d = d / 2; depth = D_ref * 1.2

    msp.add_lwpolyline([
        (ox, oy - half_D), (ox - depth, oy - half_D),
        (ox - depth, oy + half_D), (ox, oy + half_D),
    ], close=True, dxfattribs={"layer": layer})
    v_depth = depth * 0.5
    v_ao = v_depth * 0.5 * math.tan(math.radians(30))
    msp.add_lwpolyline([(ox, oy - half_d), (ox - v_depth, oy - v_ao),
                        (ox - v_depth, oy + v_ao), (ox, oy + half_d)],
                       close=False, dxfattribs={"layer": layer})
    cone_w = 0.0
    if h_type == "B":
        # 带护锥：60° 保护锥
        cone_d = D_ref * 1.8; cone_w = cone_d * 0.5
        msp.add_lwpolyline([(ox, oy - cone_d / 2), (ox + cone_w, oy - cone_d / 4),
                            (ox + cone_w, oy + cone_d / 4), (ox, oy + cone_d / 2)],
                           close=True, dxfattribs={"layer": "细实线"})
    elif h_type == "C":
        # 带螺纹：按螺距画三条细线示意螺纹
        for k in (-1, 0, 1):
            yy = oy + k * half_d * 0.5
            msp.add_line((ox - depth * 0.15, yy), (ox - depth * 0.85, yy),
                         dxfattribs={"layer": "细实线"})
    elif h_type == "R":
        # 弧形：锥面改圆弧
        msp.add_arc((ox, oy), D_ref * 0.9, 110, 250,
                    dxfattribs={"layer": "细实线"})
    _center_line(msp, ox - depth / 2, oy, depth + 6 * s, "h", s)

    if label:
        t = msp.add_text(label, dxfattribs={
            "layer": "文字-标题", "height": 2.5 * s, "style": "HZ"})
        t.set_placement((ox - depth / 2, oy - half_D - 4 * s),
                        align=TextEntityAlignment.MIDDLE_CENTER)
    _add_params_text(msp, {"type": h_type, "d": d, "D": D_ref},
                     ox + 3 * s, oy + half_D + 7 * s, s)
    _track_new_entities(tracker, msp, before)
    return (ox + cone_w + 3 * s, oy - half_D - 6 * s)


# ═══════════════════════════════════════════════
# 凸轮 / 链轮 / 联轴器
# ═══════════════════════════════════════════════

def draw_cam_disk(msp, origin, r_base=30.0, r_lobe=45.0, n_lobes=1,
                  scale=100.0, label="", params=None,
                  layer="粗实线", tracker=None):
    """盘形凸轮简化画法（基圆+凸起段，n_lobes个凸轮面）。

    v1.6 修复：
      1) 几何 1:1 毫米；
      2) 原判断 r = rh if ang < pi/3*n_lobes/n，只让第一个扇区升程，
         n_lobes=4 时实际只出 1 个凸起。改为把整圈按 n_lobes 等分，
         每个分度内前 60% 为升程（rh）、后 40% 回落到基圆（rb），
         保证每个凸起都有上升沿 → 凸起数严格等于 n_lobes。
    """
    s=scale;ox,oy=_r(*origin)
    before = len(msp)
    _count(n_lobes, "凸起数")
    _positive(r_base=r_base, r_lobe=r_lobe)
    if r_lobe <= r_base:
        raise ValueError("凸起半径须大于基圆半径")
    rb,rh=r_base,r_lobe
    cx,cy=ox+rh+5*s,oy
    _center_line(msp,cx,cy,rh*2+5*s,"h",s)
    _center_line(msp,cx,cy,rh*2+5*s,"v",s)
    msp.add_circle((cx,cy),rb,dxfattribs={"layer":"中心线","linetype":"CENTER"})
    n = max(48, 24 * n_lobes)          # 采样点随凸起数增加，保证每凸起足够点
    pts=[]
    seg = 2 * math.pi / n_lobes        # 每个凸起占的角度
    lift = seg * 0.6                   # 升程段占分度 60%
    for i in range(n):
        ang = i * 2 * math.pi / n
        phase = ang % seg              # 在本分度内的相位
        r = rh if phase < lift else rb
        pts.append((cx + r*math.cos(ang), cy + r*math.sin(ang)))
    pts.append(pts[0])
    msp.add_lwpolyline(pts,close=True,dxfattribs={"layer":layer})
    if label:
        t=msp.add_text(label,dxfattribs={"layer":"文字-标题","height":2.8*s,"style":"HZ"})
        t.set_placement((cx,cy-rh-4*s),align=TextEntityAlignment.MIDDLE_CENTER)
    _track_new_entities(tracker, msp, before)
    return (ox+rh*2+10*s,oy)


def draw_chain_sprocket(msp, origin, z=16, p=12.7, scale=100.0,
                        label="", params=None, layer="粗实线", tracker=None):
    """链轮简化画法（分度圆+齿顶圆+齿根圆）。p=节距mm。v1.6：几何 1:1 毫米。"""
    s=scale;ox,oy=_r(*origin)
    before = len(msp)
    _count(z, "链轮齿数", 4)
    _positive(p=p)
    d=p/math.sin(math.pi/z);da=d+0.8*p;df=d-1.2*p
    cx,cy=ox+da/2+5*s,oy
    _center_line(msp,cx,cy,da+5*s,"h",s)
    _center_line(msp,cx,cy,da+5*s,"v",s)
    msp.add_circle((cx,cy),da/2,dxfattribs={"layer":layer})
    msp.add_circle((cx,cy),d/2,dxfattribs={"layer":"中心线","linetype":"CENTER"})
    msp.add_circle((cx,cy),df/2,dxfattribs={"layer":"细实线"})
    # 键槽
    kw,kh=0.06*da,0.04*da
    msp.add_lwpolyline([(cx-kw,cy+da/2-kh),(cx+kw,cy+da/2-kh),(cx+kw,cy+da/2),(cx-kw,cy+da/2)],close=True,dxfattribs={"layer":layer})
    if label:
        t=msp.add_text(label,dxfattribs={"layer":"文字-标题","height":2.5*s,"style":"HZ"})
        t.set_placement((cx,cy-da/2-4*s),align=TextEntityAlignment.MIDDLE_CENTER)
    _track_new_entities(tracker, msp, before)
    return (ox+da+10*s,oy)


def draw_coupling(msp, origin, d=40.0, L=100.0, c_type="rigid",
                  scale=100.0, label="", params=None,
                  layer="粗实线", tracker=None):
    """联轴器简化画法（法兰式/弹性销式）。c_type: rigid/flexible。v1.6：几何 1:1 毫米。"""
    s=scale;ox,oy=_r(*origin)
    before = len(msp)
    _positive(d=d, L=L)
    ds,ls=d,L
    r,hl=ds/2,ls/2
    cx,cy=ox+hl+5*s,oy
    # 法兰厚度/中间段宽度按直径比例取（原写死 8*s、2*s 属几何尺寸，不该乘 scale）
    ft = ds * 0.2          # 单侧法兰厚度
    mid_w = ls * 0.04      # 中间段半宽
    _center_line(msp,cx,cy,ls+8*s,"h",s)
    # 左法兰
    msp.add_lwpolyline([(cx-hl,cy-r),(cx-hl+ft,cy-r),(cx-hl+ft,cy+r),(cx-hl,cy+r)],close=True,dxfattribs={"layer":layer})
    # 右法兰
    msp.add_lwpolyline([(cx+hl-ft,cy-r),(cx+hl,cy-r),(cx+hl,cy+r),(cx+hl-ft,cy+r)],close=True,dxfattribs={"layer":layer})
    # 中间段（弹性联轴器加橡胶标记）
    if c_type=="flexible":
        msp.add_lwpolyline([(cx-mid_w,cy-r),(cx+mid_w,cy-r),(cx+mid_w,cy+r),(cx-mid_w,cy+r)],close=True,dxfattribs={"layer":"细实线"})
        for i in range(5):
            dx = -mid_w + 2*mid_w*i/4
            msp.add_line((cx+dx,cy-r),(cx+dx,cy+r),dxfattribs={"layer":"细实线","linetype":"DASHED"})
    else:
        msp.add_lwpolyline([(cx-mid_w,cy-r),(cx+mid_w,cy-r),(cx+mid_w,cy+r),(cx-mid_w,cy+r)],close=True,dxfattribs={"layer":layer})
    if label:
        t=msp.add_text(label,dxfattribs={"layer":"文字-标题","height":2.5*s,"style":"HZ"})
        t.set_placement((cx,cy-r-4*s),align=TextEntityAlignment.MIDDLE_CENTER)
    _track_new_entities(tracker, msp, before)
    return (cx+hl+5*s,oy+r+5*s)


def draw_pulley(msp, origin, d=100.0, D=200.0, b=20.0, n_grooves=1,
                diameter=None, width=None, shaft_diameter=None,
                groove_angle=None,
                scale=100.0, label="", params=None,
                layer="粗实线", tracker=None):
    """V 带轮剖视简化画法（轮缘 + 轮毂 + 辐板 + V 形槽）。

    v1.6 新增：原 part --type pulley 直接调 draw_compression_spring 冒充带轮，
    这里补真正的带轮画法。d=轴孔直径 D=外径 b=轮缘宽(mm)，几何 1:1。
    v1.6.1：兼容参数化注册表字段 diameter/width/shaft_diameter/groove_angle。
    """
    s = scale
    before = len(msp)
    ox, oy = _r(*origin)
    if diameter is not None: D = float(diameter)
    if width is not None: b = float(width)
    if shaft_diameter is not None: d = float(shaft_diameter)
    _positive(d=d, D=D, b=b)
    _count(n_grooves, "槽数")
    angle = 38.0 if groove_angle is None else groove_angle
    if not 0 < angle < 180 or d >= D:
        raise ValueError("槽角须在 (0, 180) 度之间，轴孔须小于带轮外径")
    R_out, R_bore = D / 2, d / 2
    R_hub = min(max(d * 0.9, R_out * 0.3), (R_out + R_bore) / 2)
    w = b
    cx, cy = ox + R_out + 5 * s, oy

    # 轮缘（外轮廓，左右各一条竖边 + 上下水平边）
    msp.add_lwpolyline([
        (cx - w / 2, cy - R_out), (cx + w / 2, cy - R_out),
        (cx + w / 2, cy + R_out), (cx - w / 2, cy + R_out),
    ], close=True, dxfattribs={"layer": layer})
    # 轮毂
    msp.add_lwpolyline([
        (cx - w / 2, cy - R_hub), (cx + w / 2, cy - R_hub),
        (cx + w / 2, cy + R_hub), (cx - w / 2, cy + R_hub),
    ], close=True, dxfattribs={"layer": layer})
    # 轴孔
    msp.add_lwpolyline([
        (cx - w / 2, cy - R_bore), (cx + w / 2, cy - R_bore),
        (cx + w / 2, cy + R_bore), (cx - w / 2, cy + R_bore),
    ], close=True, dxfattribs={"layer": layer})
    # 辐板（连接轮缘与轮毂的上下两条线）
    for sign in (-1, 1):
        msp.add_line((cx - w / 2, cy + sign * R_out),
                     (cx - w / 2, cy + sign * R_hub),
                     dxfattribs={"layer": layer})
        msp.add_line((cx + w / 2, cy + sign * R_out),
                     (cx + w / 2, cy + sign * R_hub),
                     dxfattribs={"layer": layer})
    # V 形槽（按槽数均布在轮缘宽度方向）
    slope = math.tan(math.radians(angle / 2))
    g_depth = min((R_out - R_hub) * 0.35, 0.45 * w / n_grooves / slope)
    gw = g_depth * slope
    for i in range(n_grooves):
        gx = cx - w / 2 + w * (i + 0.5) / n_grooves
        for sign in (-1, 1):
            msp.add_lwpolyline([
                (gx - gw, cy + sign * R_out),
                (gx, cy + sign * (R_out - g_depth)),
                (gx + gw, cy + sign * R_out),
            ], close=False, dxfattribs={"layer": "细实线"})
    _center_line(msp, cx, cy, w + 8 * s, "h", s)
    _center_line(msp, cx, cy, D + 5 * s, "v", s)

    if label:
        t = msp.add_text(label, dxfattribs={
            "layer": "文字-标题", "height": 3 * s, "style": "HZ"})
        t.set_placement((cx, cy - R_out - 5 * s),
                        align=TextEntityAlignment.MIDDLE_CENTER)
    _add_params_text(msp, {"d": d, "D": D, "b": b, "槽数": n_grooves, "槽角": angle},
                     cx + w / 2 + 5 * s, oy + 7 * s, s)
    _track_new_entities(tracker, msp, before)
    return (cx + R_out + 5 * s, cy - R_out - 10 * s)


# ═══════════════════════════════════════════
# 碰撞登记辅助（v1.5.1 修复：tracker 参数之前未实际使用）
# ═══════════════════════════════════════════
def _track_new_entities(tracker, msp, before):
    """将本函数本次新增的实体登记到碰撞追踪器，供 SmartTextPlacer 避让。

    before 为进入本函数时 modelspace 的实体数；遍历 [before:] 区间的
    新实体，按类型自动登记包围盒（TEXT 等不支持类型会被静默跳过）。
    """
    if tracker is None:
        return
    try:
        for e in list(msp)[before:]:
            tracker.register_entity(e, margin=0)
    except Exception as e:
        # 登记失败会丢失几何避让，必须可见
        print(f"[warn] 登记几何失败（碰撞避让受影响）: {e}")
