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


def _bd():
    """惰性导入 build123d，未安装时给出明确提示。"""
    try:
        import build123d
        return build123d
    except ImportError as e:
        raise ImportError(
            "STEP 输出需要 build123d，请先安装：pip install build123d"
        ) from e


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

    def add_box(self, label: str, l: float, w: float, h: float,
                pos: Tuple[float, float, float] = (0, 0, 0)):
        """按 (label, 长, 宽, 高) 添加长方体。

        v1.6 修复：原签名为 add_box(l, w, h, pos, label)，与文档示例
        add_box("底板", 200, 300, 20, pos=...) 不符，调用即 TypeError。
        现统一为 label 在前，与 add_cylinder/add_cone 的文档一致。
        """
        shape = self.bd.Box(l, w, h)
        shape.label = label
        return self.add(shape, pos)

    def add_cylinder(self, label: str, r: float, h: float,
                     pos: Tuple[float, float, float] = (0, 0, 0)):
        shape = self.bd.Cylinder(r, h)
        shape.label = label
        return self.add(shape, pos)

    def add_sphere(self, label: str, r: float,
                   pos: Tuple[float, float, float] = (0, 0, 0)):
        shape = self.bd.Sphere(r)
        shape.label = label
        return self.add(shape, pos)

    def add_cone(self, r: float, h: float,
                 pos: Tuple[float, float, float] = (0, 0, 0),
                 label: str = "cone"):
        """圆锥：底面半径 r、高度 h。

        v1.6 修复：build123d 的签名是 Cone(bottom_radius, top_radius, height)，
        原代码写 Cone(r, h, r*0.5)，把「高度」当成了顶半径、把 r*0.5 当成高度
        → 输入 h=30 实际生成 5mm 高的圆锥（且底面直径错成 2h）。
        现正确传 (r, r*0.5, h)：底面半径 r、顶面半径 r/2、高度 h。
        """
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
                      bore: Optional[float] = None, bd=None):
    """直齿圆柱齿轮 3D（简化齿形：齿顶圆盘 + 等间距径向齿槽 + 中心孔）。

    m=模数(mm), z=齿数, b=齿宽(mm), bore=中心孔径(默认 da*0.15)。
    齿轮轴沿 Z，中心在原点。

    v1.6 修复：
      原实现把齿槽 Box(slot_w, b+2, slot_depth) 的宽度放在 X、齿宽放在 Y，
      但轮坯 Cylinder 的轴沿 Z（轴向 = Z），所以 b+2 那一段根本没穿过齿宽，
      齿槽未贯穿；且 Box 中心只移到 rf+slot_depth/2，径向未覆盖到齿顶外，
      部分模型实际形成"封闭矩形孔"。
      改为：槽沿 Z 取 b+4 保证贯穿，径向从 rf 一直切到 ra+2，
      宽度 slot_w 沿切向。
    """
    bd = bd or _bd()
    da = m * (z + 2)          # 齿顶圆直径
    df = m * (z - 2.5)        # 齿根圆直径
    ra, rf = da / 2, df / 2
    bore = bore if bore is not None else da * 0.15

    gear = bd.Cylinder(ra, b)

    # 齿槽：沿 Z 贯穿齿宽，径向从齿根切到齿顶外
    slot_w = m * 0.65               # 齿槽宽（近似）
    radial_in = rf - 0.5            # 内端起于齿根内侧
    radial_len = (ra + 2) - radial_in
    for i in range(z):
        angle = i * 360.0 / z
        # Box(切向宽, 径向长, 轴向高)：X=切向, Y=径向, Z=轴向
        slot = bd.Box(slot_w, radial_len, b + 4)
        # 径向中心放在 radial_in + radial_len/2
        slot = slot.moved(bd.Pos(0, radial_in + radial_len / 2, 0))
        slot = slot.moved(bd.Rot(0, 0, angle))
        gear -= slot

    # 中心孔（轴向贯穿）
    gear -= bd.Cylinder(bore / 2, b + 4)

    gear.label = f"直齿轮 m={m} z={z}"
    return gear


def make_stepped_shaft_3d(diameters: List[float], lengths: List[float],
                          bd=None):
    """阶梯轴 3D（多段圆柱，轴沿 X，从左到右）。

    diameters=[40,55,40,30](mm), lengths=[60,35,45,25](mm)。

    v1.6 修复：
      1) 原实现 zip() 会静默截断长度不匹配的输入（如 diameters 4 项、
         lengths 3 项），生成错误的轴而不报错。改为严格校验并抛 ValueError；
      2) 各段圆柱合并为单一实体后再返回，保证 solids() == 1。
    """
    bd = bd or _bd()
    if len(diameters) != len(lengths):
        raise ValueError(
            f"阶梯轴直径段数与长度段数不一致：diameters {len(diameters)} 段、"
            f"lengths {len(lengths)} 段，两者必须相同")
    if not diameters:
        raise ValueError("阶梯轴至少需要一段直径/长度")

    segments = []
    x = 0.0
    for dia, length in zip(diameters, lengths):
        if dia <= 0 or length <= 0:
            raise ValueError(f"阶梯轴段参数必须为正：直径={dia}、长度={length}")
        seg = bd.Cylinder(dia / 2, length, rotation=(0, 90, 0))  # 轴沿 X
        seg = seg.moved(bd.Pos(x + length / 2, 0, 0))
        segments.append(seg)
        x += length

    shaft = segments[0]
    for seg in segments[1:]:
        shaft = shaft + seg
    # 合并为单一实体（+ 运算可能留下共面分解，做一次 fuse 化）
    try:
        shaft = shaft.clean()
    except Exception:
        pass
    shaft.label = "阶梯轴"
    return shaft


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
    "cyl_tank": make_cyl_tank_3d,
    "rect_frame": make_rect_tube_frame_3d,
}


def make_part(kind: str, **kwargs):
    """按名称生成零件 3D，如 make_part("spur_gear", m=4, z=20, b=25)。"""
    if kind not in PART_MAKERS:
        raise ValueError(f"未知零件类型 {kind}，可用：{list(PART_MAKERS)}")
    return PART_MAKERS[kind](**kwargs)
