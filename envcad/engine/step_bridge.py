"""
STEP 3D 模型输出桥接模块（v1.5.1 新增）。

依赖 build123d（>=0.8）。为 envcad 补齐「输出 STEP」能力缺口，
与 2D DXF 引擎（dxf_base）对应，提供 3D 参数化建模 + STEP 导出。

用法：
    from envcad.engine.step_bridge import StepAssembly, make_spur_gear_3d

    asm = StepAssembly("减速器")
    asm.add_box("底板", 200, 300, 20, pos=(100, 150, 10))
    gear = make_spur_gear_3d(m=4, z=20, b=25)
    asm.add(gear, pos=(0, 0, 30))
    asm.save("output.step")

依赖安装：pip install build123d
"""
from __future__ import annotations

import math
import os
from typing import List, Optional, Tuple

from .part_geometry import bore_slot, gear_profile, shaft_geometry, key_dimensions


def _bd():
    """惰性导入 build123d，未安装时给出明确提示。"""
    try:
        import build123d
        return build123d
    except ImportError as e:
        raise ImportError(
            "STEP 输出需要 build123d，请先安装：pip install build123d"
        ) from e


def _parse_solid_args(args, kwargs, dim_names, default_label):
    """解析基本体参数，兼容两种调用风格。

    新风格（v1.6，label 在前）:  add_box("底板", 200, 300, 20, pos=(100, 150, 10))
    旧风格（v1.5.x，尺寸在前）:  add_box(200, 300, 20, pos=(100, 150, 10), label="底板")
                                 add_box(200, 300, 20, (100, 150, 10), "底板")

    返回 (label, dims:list, pos:tuple)。
    """
    n = len(dim_names)
    label = None
    dims = []
    pos = kwargs.pop("pos", None)
    kw_label = kwargs.pop("label", None)

    if args and isinstance(args[0], str):
        # 新风格：label 在首位
        label = args[0]
        dims = list(args[1:1 + n])
        rest = list(args[1 + n:])
    else:
        dims = list(args[:n])
        rest = list(args[n:])

    # 位置参数里剩下的：可能是 pos（元组/列表）或 label（字符串）
    for item in rest:
        if isinstance(item, str):
            if label is None:
                label = item
        elif isinstance(item, (tuple, list)):
            pos = tuple(item)

    # 关键字补齐尺寸
    if len(dims) < n:
        for name in dim_names[len(dims):]:
            if name in kwargs:
                dims.append(kwargs.pop(name))
            elif name.upper() in kwargs:
                dims.append(kwargs.pop(name.upper()))
    if len(dims) != n:
        raise TypeError(
            f"需要 {n} 个尺寸参数（{', '.join(dim_names)}），收到 {len(dims)} 个：{args!r}")
    if kwargs:
        raise TypeError(f"不支持的参数：{list(kwargs)}")
    if label is None:
        label = kw_label if kw_label is not None else default_label
    if pos is None:
        pos = (0, 0, 0)
    try:
        dims = [float(d) for d in dims]
    except (TypeError, ValueError):
        raise TypeError(f"尺寸必须为数值：{dims!r}")
    return label, dims, tuple(pos)


class StepAssembly:
    """3D 装配体容器：收集零件，统一导出 STEP。

    坐标约定与 build123d 一致：Box/Cylinder 等基本体默认居中于原点，
    Cylinder 轴沿 Z。pos 为移动量（mm）。
    """

    def __init__(self, label: str = "Assembly"):
        self.bd = _bd()
        self.parts: List = []
        self.label = label

    def add(self, shape, pos: Tuple[float, float, float] = (0, 0, 0)):
        """添加一个已定位的 build123d 形状。"""
        if pos != (0, 0, 0):
            shape = shape.moved(self.bd.Pos(*pos))
        self.parts.append(shape)
        return shape

    def add_box(self, *args, **kwargs):
        """添加长方体。支持两种调用（v1.6.1 兼容旧位置参数）：

            add_box("底板", 200, 300, 20, pos=(100, 150, 10))   # 新：label 在前
            add_box(200, 300, 20, pos=(100, 150, 10), label="底板")  # 旧：尺寸在前
        """
        label, (l, w, h), pos = _parse_solid_args(
            args, kwargs, ("l", "w", "h"), "box")
        shape = self.bd.Box(l, w, h)
        shape.label = label
        return self.add(shape, pos)

    def add_cylinder(self, *args, **kwargs):
        """添加圆柱（轴沿 Z）。兼容 add_cylinder("轴", r, h, pos) 与 add_cylinder(r, h, pos, label)。"""
        label, (r, h), pos = _parse_solid_args(
            args, kwargs, ("r", "h"), "cylinder")
        shape = self.bd.Cylinder(r, h)
        shape.label = label
        return self.add(shape, pos)

    def add_sphere(self, *args, **kwargs):
        """添加球。兼容 add_sphere("球", r, pos) 与 add_sphere(r, pos, label)。"""
        label, (r,), pos = _parse_solid_args(
            args, kwargs, ("r",), "sphere")
        shape = self.bd.Sphere(r)
        shape.label = label
        return self.add(shape, pos)

    def add_cone(self, *args, **kwargs):
        """圆锥：底面半径 r、高度 h。

        v1.6 修复：build123d 的签名是 Cone(bottom_radius, top_radius, height)，
        原代码写 Cone(r, h, r*0.5)，把「高度」当成了顶半径、把 r*0.5 当成高度
        → 输入 h=30 实际生成 5mm 高的圆锥（且底面直径错成 2h）。
        现正确传 (r, r*0.5, h)：底面半径 r、顶面半径 r/2、高度 h。

        v1.6.1：兼容 add_cone(r, h, pos, label) 与 add_cone(label, r, h, pos) 两种调用。
        """
        label, (r, h), pos = _parse_solid_args(
            args, kwargs, ("r", "h"), "cone")
        shape = self.bd.Cone(r, r * 0.5, h)
        shape.label = label
        return self.add(shape, pos)

    def save(self, path: str) -> str:
        """合并所有零件并导出 STEP，返回绝对路径。"""
        path = os.path.abspath(path)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        comp = self.bd.Compound(label=self.label, children=self.parts)
        self.bd.export_step(comp, path)
        return path


def save_step(parts: List, path: str, label: str = "Assembly") -> str:
    """快速导出：直接给一堆 build123d 形状，输出一个 STEP。"""
    bd = _bd()
    path = os.path.abspath(path)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    comp = bd.Compound(label=label, children=parts)
    bd.export_step(comp, path)
    return path


# ═══════════════════════════════════════════
# 常用机械零件 3D 生成（对应 2D mechanical 模块）
# ═══════════════════════════════════════════

def make_spur_gear_3d(m: float = 4.0, z: int = 20, b: float = 25.0,
                      bore: Optional[float] = None, bd=None,
                      pressure_angle: float = 20.0, *, keyway_width=None, keyway_depth=None):
    """标准未变位直齿轮，Z 轴居中。m、b、bore 为 mm，压力角为度。

    用样条插值渐开线，齿顶和齿根用圆弧连接。基圆以下用径向直线
    过渡，未模拟刀具生成的齿根过渡曲线、根切或侧隙。bore=0 表示实心。
    """
    profile = gear_profile(m, z, b, bore, pressure_angle)
    pitch, flank, root_angle = profile.pitch, profile.flank, profile.root_angle
    ra, rf, bore = profile.ra, profile.rf, profile.bore
    slot = bore_slot(bore, rf, keyway_width, keyway_depth)
    bd = bd or _bd()

    def point(radius, angle):
        return bd.Vector(radius * math.cos(angle), radius * math.sin(angle), 0)

    edges = []
    for i in range(z):
        a = pitch * i
        left = [point(r, a - theta) for r, theta in flank]
        right = [point(r, a + theta) for r, theta in reversed(flank)]
        if profile.radial_transition:
            edges.append(bd.Edge.make_line(point(rf, a - root_angle), left[0]))
        edges.append(bd.Edge.make_spline(left))
        edges.append(bd.Edge.make_three_point_arc(left[-1], point(ra, a), right[0]))
        edges.append(bd.Edge.make_spline(right))
        if profile.radial_transition:
            edges.append(bd.Edge.make_line(right[-1], point(rf, a + root_angle)))
        edges.append(bd.Edge.make_three_point_arc(
            point(rf, a + root_angle), point(rf, a + pitch / 2),
            point(rf, a + pitch - root_angle)))

    if slot:
        w, y, top = slot.half_width, slot.chord_y, slot.top_y
        a, c = (-w, y, 0), (w, y, 0)
        d, e = (w, top, 0), (-w, top, 0)
        holes = [bd.Wire([
            bd.Edge.make_three_point_arc(a, (0, -bore / 2, 0), c),
            bd.Edge.make_line(c, d), bd.Edge.make_line(d, e), bd.Edge.make_line(e, a)])]
    else:
        holes = [bd.Wire.make_circle(bore / 2)] if bore else []
    face = bd.Face(bd.Wire(edges), holes)
    gear = bd.Solid.extrude(face, (0, 0, b)).moved(bd.Pos(0, 0, -b / 2))
    valid = gear.is_valid
    if not (valid() if callable(valid) else valid):
        raise ValueError("齿轮实体无效，请检查几何参数")
    gear.label = f"直齿轮 m={m} z={z}"
    return gear


def make_stepped_shaft_3d(diameters=None, lengths=None, bd=None, **params):
    """沿 X 的阶梯轴，槽从 +Z 面切入，槽宽沿 Y。默认无键槽。"""
    spec = shaft_geometry(diameters, lengths, **params)
    bd = bd or _bd()
    segments = []
    x = 0.0
    for dia, length in zip(spec.diameters, spec.lengths):
        seg = bd.Cylinder(dia / 2, length, rotation=(0, 90, 0))  # 轴沿 X
        seg = seg.moved(bd.Pos(x + length / 2, 0, 0))
        segments.append(seg)
        x += length

    shaft = segments[0]
    for seg in segments[1:]:
        shaft = shaft + seg
    if spec.slot:
        slot = spec.slot
        # 刀块上表面超出圆柱，槽底准确位于 R-depth，轴向不越过轴肩。
        cutter = bd.Box(slot.length, slot.width, slot.depth + 1)
        z = slot.radius - slot.depth + (slot.depth + 1) / 2
        shaft = shaft - cutter.moved(bd.Pos(slot.center, 0, z))
    shaft = shaft.clean()
    shaft.label = "阶梯轴"
    return shaft


def make_key_3d(k_type="A", b=10.0, h=8.0, L=40.0, bd=None, *,
                width=None, height=None, length=None, key_type=None):
    """平键长度沿 X、宽度沿 Y、高度沿 Z，左端 x=0，底面 z=0。"""
    kind, b, h, L = key_dimensions(k_type, b, h, L, width, height, length, key_type)
    if kind == "woodruff":
        raise ValueError("三维平键仅支持 A、B、C 型")
    bd = bd or _bd()
    radius = b / 2
    left = radius if kind == "A" else 0
    right = L if kind == "B" else L - radius
    a, b1 = (left, -radius, 0), (right, -radius, 0)
    c, d = (right, radius, 0), (left, radius, 0)
    line, arc = bd.Edge.make_line, bd.Edge.make_three_point_arc
    edges = [line(a, b1), line(b1, c) if kind == "B" else arc(b1, (L, 0, 0), c),
             line(c, d), arc(d, (0, 0, 0), a) if kind == "A" else line(d, a)]
    key = bd.Solid.extrude(bd.Face(bd.Wire(edges)), (0, 0, h))
    key.label = f"{kind} 型平键 {b}×{h}×{L}"
    return key


def make_cyl_tank_3d(d: float, h: float, wall: float = 6.0,
                     bd=None):
    """立式圆筒罐/池体 3D（含底板+顶板，壁厚 wall）。

    d=内径, h=高度, wall=壁厚。轴沿 Z。

    v1.6 修复：原实现 shell 的圆柱底面在 z=0（Cone/Cylinder 默认居中），
    而 bottom 也在 z=0 居中、top 移到 z=h，三者错位且未真正相交，
    导出一个 Compound 里有两个独立 solid。
    改为：整体以 z=0 为罐底，壳体/底板/顶板按同一基准对齐后 fuse 成单实体。
    """
    bd = bd or _bd()
    r_in, r_out = d / 2, d / 2 + wall

    def cyl_z(r, height, z0):
        """在 z0 处起、高 height 的圆柱（中心对齐到 z0+height/2）。"""
        return bd.Cylinder(r, height).moved(bd.Pos(0, 0, z0 + height / 2))

    # 外壳（含壁厚），从 z=0 到 z=h
    shell = cyl_z(r_out, h, 0) - cyl_z(r_in, h, wall)   # 内腔：底部留壁厚，顶部留壁厚
    # 底板：z=0..wall，直径 = 外径
    bottom = cyl_z(r_out, wall, 0)
    # 顶板：z=h-wall..h
    top = cyl_z(r_out, wall, h - wall)

    tank = shell + bottom + top
    try:
        tank = tank.clean()
    except Exception:
        pass
    # 兜底：若 fuse 后仍多于 1 个实体，做一次显式 union
    try:
        if len(tank.solids()) > 1:
            solids = tank.solids()
            merged = solids[0]
            for s_ in solids[1:]:
                merged = merged + s_
            tank = merged
    except Exception as e:
        print(f"[warn] 圆筒罐实体合并未完成（可能仍是多实体）: {e}")

    tank.label = f"圆筒罐 D{d} H{h}"
    return tank


def make_rect_tube_frame_3d(l: float, w: float, tube: float = 50.0,
                            wall: float = 4.0, bd=None):
    """矩形管车架 3D（两条纵梁 + 两条端梁，矩形管截面 tube×tube）。

    l=长度, w=宽度, tube=管截面边长, wall=壁厚。
    """
    bd = bd or _bd()
    half = tube / 2
    inner = tube / 2 - wall

    def beam(length):
        # 矩形管（沿 X 方向）
        outer = bd.Box(length, tube, tube)
        inner_box = bd.Box(length + 2, tube - 2 * wall, tube - 2 * wall)
        return outer - inner_box

    b1 = beam(l).moved(bd.Pos(l / 2, w / 2 - half, 0))
    b2 = beam(l).moved(bd.Pos(l / 2, -w / 2 + half, 0))
    # 端梁沿 Y 方向
    b3 = bd.Box(tube, w, tube) - bd.Box(tube - 2 * wall, w + 2, tube - 2 * wall)
    b3 = b3.moved(bd.Pos(half, 0, 0))
    b4 = b3.moved(bd.Pos(l - tube, 0, 0))

    frame = b1 + b2 + b3 + b4
    frame.label = f"矩形管车架 {l}x{w}"
    return frame


# 便捷：常用零件的统一入口（便于 CLI/Agent 调用）
PART_MAKERS = {
    "spur_gear": make_spur_gear_3d,
    "stepped_shaft": make_stepped_shaft_3d,
    "key": make_key_3d,
    "cyl_tank": make_cyl_tank_3d,
    "rect_frame": make_rect_tube_frame_3d,
}


def make_part(kind: str, **kwargs):
    """按名称生成零件 3D，如 make_part("spur_gear", m=4, z=20, b=25)。"""
    if kind not in PART_MAKERS:
        raise ValueError(f"未知零件类型 {kind}，可用：{list(PART_MAKERS)}")
    return PART_MAKERS[kind](**kwargs)
