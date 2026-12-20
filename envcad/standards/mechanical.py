"""机械制造制图 v1.0（GB/T 4459.2 / 4459.3 / 4459.4 / 4459.5）。

齿轮、轴系、轴承、连接件、弹簧、工艺结构——核心机械零件简图。
纯 ezdxf，零新依赖。所有参数由 Agent 搜索后传入。

## 6 大类 15 函数：
  传动件: spur_gear / helical_gear / bevel_gear_pair / worm_gear_pair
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

def draw_spur_gear(msp, origin, m=5.0, z=20, b=25.0,
                   scale=100.0, label="", params=None,
                   layer="粗实线", tracker=None):
    """直齿圆柱齿轮简化画法（侧视图：分度圆+齿顶圆+齿根圆+键槽）。

    v1.6 修复：几何按 1:1 实物毫米绘制，只有字高/行距乘 scale。
    原实现把 d/2 也乘了 scale，导致同一齿轮在 scale=1/5/100 下相差 10^4 倍。
    """
    s = scale                      # 仅用于字高与间距
    before = len(msp)
    ox, oy = _r(*origin)
    d = m * z
    da = d + 2 * m
    df = d - 2.5 * m
    if params:
        da = params.get("da", da); df = params.get("df", df); d = params.get("d", d)

    r, ra, rf = d / 2, da / 2, df / 2      # 实物半径（mm）
    cx, cy = ox + ra + 5 * s, oy

    _center_line(msp, cx, cy, da + 4 * s, "h", s)
    _center_line(msp, cx, cy, da + 4 * s, "v", s)
    msp.add_circle((cx, cy), ra, dxfattribs={"layer": layer})
    msp.add_circle((cx, cy), r, dxfattribs={"layer": "中心线", "linetype": "CENTER"})
    # 齿根圆（细实线 3/4 圈）
    pts_f = [(cx + rf * math.cos(math.radians(a)),
              cy + rf * math.sin(math.radians(a))) for a in range(0, 271, 5)]
    msp.add_lwpolyline(pts_f, close=False, dxfattribs={"layer": "细实线"})
    # 键槽
    kw, kh = 0.06 * da, 0.04 * da
    msp.add_lwpolyline([
        (cx - kw, cy + ra - kh), (cx + kw, cy + ra - kh),
        (cx + kw, cy + ra), (cx - kw, cy + ra),
    ], close=True, dxfattribs={"layer": layer})

    if label:
        t = msp.add_text(label, dxfattribs={
            "layer": "文字-标题", "height": 3 * s, "style": "HZ"})
        t.set_placement((cx, cy - ra - 4 * s),
                        align=TextEntityAlignment.MIDDLE_CENTER)
    _add_params_text(msp, params or {"m": str(m), "z": str(z)},
                     ox, oy + 7 * s, s)
    _track_new_entities(tracker, msp, before)
    return (cx + ra + 5 * s, cy - ra - 10 * s)


def draw_helical_gear(msp, origin, m=5.0, z=20, beta=15.0,
                      scale=100.0, label="", params=None,
                      layer="粗实线", tracker=None):
    """斜齿圆柱齿轮简化画法（侧视图+三条螺旋角示意线）。beta=螺旋角(°)。

    v1.6：几何 1:1 毫米，仅字高/间距乘 scale。
    """
    s = scale
    before = len(msp)
    ox, oy = _r(*origin)
    d = m * z; da = d + 2 * m
    if params: da = params.get("da", da); d = params.get("d", d)
    r, ra = d / 2, da / 2          # 实物半径（mm）
    cx, cy = ox + ra + 5 * s, oy

    _center_line(msp, cx, cy, da + 4 * s, "h", s)
    _center_line(msp, cx, cy, da + 4 * s, "v", s)
    msp.add_circle((cx, cy), ra, dxfattribs={"layer": layer})
    msp.add_circle((cx, cy), r, dxfattribs={"layer": "中心线", "linetype": "CENTER"})
    # 三条螺旋斜线
    hl = ra * 0.6
    offset_x = math.sin(math.radians(beta)) * hl
    for sign in [-1, 0, 1]:
        x0 = cx + sign * r * 0.4
        msp.add_line((x0, cy - hl), (x0 + offset_x, cy + hl),
                     dxfattribs={"layer": "细实线"})

    if label:
        t = msp.add_text(label, dxfattribs={
            "layer": "文字-标题", "height": 3 * s, "style": "HZ"})
        t.set_placement((cx, cy - ra - 4 * s),
                        align=TextEntityAlignment.MIDDLE_CENTER)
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
    """蜗轮蜗杆副简化画法。q=直径系数。v1.6：几何 1:1 毫米。"""
    s = scale
    before = len(msp)
    ox, oy = _r(*origin)
    dw = m * q; dg = m * z2; rw, rg = dw / 2, dg / 2
    cx_w, cy_w = ox + rg + rw + 5 * s, oy

    msp.add_lwpolyline([
        (cx_w - rw, cy_w - rw * 0.5), (cx_w + rw, cy_w - rw * 0.5),
        (cx_w + rw, cy_w + rw * 0.5), (cx_w - rw, cy_w + rw * 0.5),
    ], close=True, dxfattribs={"layer": layer})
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
    _track_new_entities(tracker, msp, before)
    return (cx_w + rw + 5 * s, cy_g - rg - 10 * s)


# ═══════════════════════════════════════════════
# 轴 — GB/T 4459.3
# ═══════════════════════════════════════════════

def draw_stepped_shaft(msp, origin, diameters=None, lengths=None,
                       scale=100.0, label="", params=None,
                       layer="粗实线", tracker=None):
    """阶梯轴（多段圆柱 + 倒角/退刀槽 + 中心孔 + 键槽）。
    diameters=[40,55,40,30](mm), lengths=[60,35,45,25](mm)。

    v1.6 修复：
      1) 几何 1:1 毫米（原来 dia/2*s、length*s 使轴放大 scale 倍）；
      2) 键槽沿轴心 y 定位（原来写死 bh = hw2 + kh/2，键槽不随 origin 平移）；
      3) 中心线覆盖整根轴（原来只画 cent 到 x，且起点 ox-3s 让中线偏左）。
    """
    s = scale
    before = len(msp)
    ox, oy = _r(*origin)
    if diameters is None: diameters = [40, 55, 40, 30]
    if lengths is None: lengths = [60, 35, 45, 25]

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
    # 键槽：定位在第二段轴上，纵向以轴心 y_mid 为基准（随 origin 平移）
    x_kc = ox + lengths[0] + lengths[1] * 0.5
    hw2 = diameters[1] / 2; kw = lengths[1] * 0.3; kh = hw2 * 0.15
    bh = hw2 + kh * 0.5                     # 相对轴心的槽底高度
    msp.add_lwpolyline([
        (x_kc - kw, y_mid + bh - kh), (x_kc + kw, y_mid + bh - kh),
        (x_kc + kw, y_mid + bh + kh), (x_kc - kw, y_mid + bh + kh),
    ], close=True, dxfattribs={"layer": "细实线"})
    # 中心孔符号
    ch_r = 1.5 * s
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
                         scale=100.0, label="", params=None,
                         layer="粗实线", tracker=None):
    """滚动轴承简化画法（深沟球/角接触/圆锥滚子）。d=内径 D=外径 B=宽度(mm)。

    v1.6 修复：
      1) 几何 1:1 毫米（原来 R_out/D/2*s）；
      2) 滚珠原来沿 y 轴 6 等分圆周，sin(-90°) 与 sin(90°+... ) 使 6 个位置
         只落到 4 个唯一点（±15、±30 各重复），且 r_mid 处的球会踩进轴孔。
         改为沿宽度方向（x 轴）均布于内外圈径向中线上，中心唯一、不落轴孔。
      3) 中心线覆盖全宽。
    """
    s = scale
    before = len(msp)
    ox, oy = _r(*origin)
    R_out = D / 2; R_in = d / 2; w = B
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
    # 滚动体：剖面简化为上下两排各 3 个，沿宽度均布于径向中线，中心唯一
    r_ball = (R_out - R_in) * 0.28
    r_mid = (R_out + R_in) / 2
    n_per_row = 3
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
    _track_new_entities(tracker, msp, before)
    return (cx + w / 2 + 3 * s, cy - R_out - 10 * s)


# ═══════════════════════════════════════════════
# 连接件
# ═══════════════════════════════════════════════

def draw_key(msp, origin, k_type="A", b=10.0, h=8.0, L=40.0,
             scale=100.0, label="", params=None,
             layer="粗实线", tracker=None):
    """键（平键/半圆键）简图。k_type: A(圆头)/B(方头)/woodruff(半圆)。

    v1.6 修复：
      1) 几何 1:1 毫米；
      2) 原轮廓把两端各内收 bw*0.2，导致 L=40 实测 38。B 型是方头，长度
         必须严格等于 L；A 型圆头两端为半圆，总长也是 L（半圆各占 b/2）。
    """
    s = scale
    before = len(msp)
    ox, oy = _r(*origin)
    bw, bh, bl = b, h, L

    if k_type == "woodruff":
        msp.add_lwpolyline([(ox, oy), (ox + bl, oy),
                            (ox + bl, oy + bh), (ox, oy + bh)],
                           close=True, dxfattribs={"layer": layer})
        msp.add_arc((ox + bl / 2, oy), bw * 0.8, 180, 0,
                    dxfattribs={"layer": "细实线"})
    elif k_type == "B":
        # 方头：矩形，长度严格 = L
        msp.add_lwpolyline([(ox, oy), (ox + bl, oy),
                            (ox + bl, oy + bh), (ox, oy + bh)],
                           close=True, dxfattribs={"layer": layer})
    else:
        # A 型圆头：两端半圆，总长 = L，半圆半径 = h/2
        rr = bh / 2
        msp.add_lwpolyline([(ox + rr, oy), (ox + bl - rr, oy),
                            (ox + bl - rr, oy + bh), (ox + rr, oy + bh)],
                           close=False, dxfattribs={"layer": layer})
        msp.add_arc((ox + rr, oy + rr), rr, 90, 270,
                    dxfattribs={"layer": layer})
        msp.add_arc((ox + bl - rr, oy + rr), rr, 270, 90,
                    dxfattribs={"layer": layer})

    if label:
        t = msp.add_text(label, dxfattribs={
            "layer": "文字-标题", "height": 2.5 * s, "style": "HZ"})
        t.set_placement((ox + bl / 2, oy - bh - 3 * s),
                        align=TextEntityAlignment.MIDDLE_CENTER)
    _track_new_entities(tracker, msp, before)
    return (ox + bl + 3 * s, oy - bh - 5 * s)


def draw_thread(msp, origin, t_type="external", d=20.0, L=40.0,
                pitch=2.5, scale=100.0, label="", params=None,
                layer="粗实线", tracker=None):
    """螺纹简化画法（GB/T 4459.1）。external(外螺纹)/internal(内螺纹)。

    v1.6：几何 1:1 毫米；中心线覆盖全长（原 ox-3s 起点偏左、长度不足）。
    """
    s = scale
    before = len(msp)
    ox, oy = _r(*origin)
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
      螺杆从螺栓头底面贯穿到螺母上端面，确保与螺母实体接触。
    几何 1:1 毫米。
    """
    s = scale
    before = len(msp)
    ox, oy = _r(*origin)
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
    avail = L - h_head
    if avail + 1e-6 < need:
        print(f"[warn] 螺栓长度不足：螺杆可用 {avail:.1f}mm < 所需 {need:.1f}mm"
              f"（板厚 {t1s}+{t2s}、垫圈 {hs:.1f}、螺母 {h_nut:.1f}）")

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
    # 4. 螺杆：从螺栓头顶面贯穿到螺母顶面
    msp.add_lwpolyline([
        (ox - r, y_head_top), (ox + r, y_head_top),
        (ox + r, y_n_top), (ox - r, y_n_top),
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

    # 中心线：覆盖整个装配高度
    _center_line(msp, ox, (y_base + y_n_top) / 2, (y_n_top - y_base) + 8 * s, "v", s)

    if label:
        t = msp.add_text(label, dxfattribs={
            "layer": "文字-标题", "height": 3 * s, "style": "HZ"})
        t.set_placement((ox, y_base - 5 * s), align=TextEntityAlignment.MIDDLE_CENTER)
    _track_new_entities(tracker, msp, before)
    return (ox + r_nut + 5 * s, y_base - 8 * s)


# ═══════════════════════════════════════════════
# 弹簧 — GB/T 4459.4
# ═══════════════════════════════════════════════

def draw_compression_spring(msp, origin, d=20.0, D=60.0, n=6,
                            free_length=80.0, scale=100.0,
                            label="", params=None,
                            layer="粗实线", tracker=None):
    """压缩弹簧（特征画法）。d=簧丝直径 D=中径 n=圈数 free_length=自由高度(mm)。

    v1.6 修复：
      1) 几何 1:1 毫米；
      2) 圈数 n 原来完全没用（固定 5 组圆），改按 n 均布簧丝截面；
      3) 簧丝圆原来固定 5 处 + 端点圆重叠，改按有效圈数 n 均布并夹在两端之间；
      4) 中心线覆盖全长（原 ox-3s 偏移且长度不足）。
    """
    s = scale
    before = len(msp)
    ox, oy = _r(*origin)
    half_D = D / 2; half_d = d / 2; h = free_length
    n_eff = max(1, int(n))

    # 外轮廓（左半示意、右半剖视）
    msp.add_lwpolyline([(ox, oy - half_D), (ox + h * 0.5, oy - half_D),
                        (ox + h * 0.5, oy + half_D), (ox, oy + half_D)],
                       close=True, dxfattribs={"layer": "细实线"})
    msp.add_lwpolyline([(ox + h * 0.5, oy - half_D), (ox + h, oy - half_D),
                        (ox + h, oy + half_D), (ox + h * 0.5, oy + half_D)],
                       close=True, dxfattribs={"layer": layer})
    # 簧丝截面：沿长度按 n 均布，内缩 half_d 避免压到端面
    x_start, x_end = ox + half_d, ox + h - half_d
    span = x_end - x_start
    for i in range(n_eff):
        x_pos = x_start + span * i / max(1, n_eff - 1) if n_eff > 1 else ox + h / 2
        for sign in [-1, 1]:
            msp.add_circle((x_pos, oy + sign * half_D), half_d,
                           dxfattribs={"layer": layer})
    # 上下列连接线（表示簧丝连续）
    for sign in [-1, 1]:
        msp.add_line((x_start, oy + sign * half_D),
                     (x_end, oy + sign * half_D),
                     dxfattribs={"layer": layer})
    _center_line(msp, ox + h / 2, oy, h + 6 * s, "h", s)

    if label:
        t = msp.add_text(label, dxfattribs={
            "layer": "文字-标题", "height": 3 * s, "style": "HZ"})
        t.set_placement((ox + h / 2, oy - half_D - 5 * s),
                        align=TextEntityAlignment.MIDDLE_CENTER)
    _track_new_entities(tracker, msp, before)
    return (ox + h + 5 * s, oy - half_D - 10 * s)


def draw_extension_spring(msp, origin, d=15.0, D=40.0, n=10,
                          free_length=100.0, scale=100.0,
                          label="", params=None,
                          layer="粗实线", tracker=None):
    """拉伸弹簧（特征画法：密圈+两端拉钩）。v1.6：几何 1:1 毫米，中心线覆盖全长。"""
    s = scale
    before = len(msp)
    ox, oy = _r(*origin)
    half_D = D / 2; half_d = d / 2; h = free_length
    hook_h = half_D * 0.7

    msp.add_lwpolyline([(ox, oy - half_D), (ox + h, oy - half_D),
                        (ox + h, oy + half_D), (ox, oy + half_D)],
                       close=True, dxfattribs={"layer": "细实线"})
    n_show = min(n, 10); spacing = h / (n_show + 1)
    for i in range(1, n_show + 1):
        x_pos = ox + i * spacing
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
    v1.6：几何 1:1 毫米。"""
    s = scale
    before = len(msp)
    ox, oy = _r(*origin)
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
    if h_type == "B":
        cone_d = D_ref * 1.8; cone_w = cone_d * 0.5
        msp.add_lwpolyline([(ox, oy - cone_d / 2), (ox + cone_w, oy - cone_d / 4),
                            (ox + cone_w, oy + cone_d / 4), (ox, oy + cone_d / 2)],
                           close=True, dxfattribs={"layer": "细实线"})
    _center_line(msp, ox - depth / 2, oy, depth + 6 * s, "h", s)

    if label:
        t = msp.add_text(label, dxfattribs={
            "layer": "文字-标题", "height": 2.5 * s, "style": "HZ"})
        t.set_placement((ox - depth / 2, oy - half_D - 4 * s),
                        align=TextEntityAlignment.MIDDLE_CENTER)
    cone_w = D_ref * 1.8 * 0.5 if h_type == "B" else 0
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
    rb,rh=r_base,r_lobe
    cx,cy=ox+rh+5*s,oy
    _center_line(msp,cx,cy,rh*2+5*s,"h",s)
    _center_line(msp,cx,cy,rh*2+5*s,"v",s)
    msp.add_circle((cx,cy),rb,dxfattribs={"layer":"中心线","linetype":"CENTER"})
    n_lobes = max(1, int(n_lobes))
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
                scale=100.0, label="", params=None,
                layer="粗实线", tracker=None):
    """V 带轮剖视简化画法（轮缘 + 轮毂 + 辐板 + V 形槽）。

    v1.6 新增：原 part --type pulley 直接调 draw_compression_spring 冒充带轮，
    这里补真正的带轮画法。d=轴孔直径 D=外径 b=轮缘宽(mm)，几何 1:1。
    """
    s = scale
    before = len(msp)
    ox, oy = _r(*origin)
    R_out = D / 2; R_hub = max(d * 0.9, R_out * 0.3); R_bore = d / 2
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
    g_depth = (R_out - R_hub) * 0.35
    gw = w / max(1, n_grooves) * 0.5
    for i in range(max(1, int(n_grooves))):
        gx = cx - w / 2 + w * (i + 0.5) / max(1, int(n_grooves))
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
