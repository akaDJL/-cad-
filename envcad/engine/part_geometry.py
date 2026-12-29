"""DXF 和 STEP 共用的零件尺寸与轮廓。只依赖标准库，长度单位为 mm。"""
from __future__ import annotations

import math
from dataclasses import dataclass


def positive(**values):
    for name, value in values.items():
        if (isinstance(value, bool) or not isinstance(value, (int, float))
                or not math.isfinite(value) or value <= 0):
            raise ValueError(f"{name} 必须是有限正数")


@dataclass(frozen=True)
class GearProfile:
    teeth: int
    pitch: float  # 单齿角距，弧度
    rp: float
    ra: float
    rf: float
    rb: float
    bore: float
    flank: tuple[tuple[float, float], ...]  # (半径, 距齿中心线的夹角)

    @property
    def root_angle(self):
        return self.flank[0][1]

    @property
    def radial_transition(self):
        return self.rb > self.rf + 1e-7


def gear_profile(m, z, b, bore, pressure_angle):
    """标准未变位直齿轮。两个输出共用分度圆插值点、齿顶与齿根过渡。"""
    if not isinstance(z, int) or isinstance(z, bool) or z < 3:
        raise ValueError("齿数须为 ≥ 3 的整数")
    positive(m=m, b=b, pressure_angle=pressure_angle)
    if pressure_angle >= 90:
        raise ValueError("压力角必须小于 90 度")
    rp = m * z / 2
    ra, rf = rp + m, rp - 1.25 * m
    rb = rp * math.cos(math.radians(pressure_angle))
    bore = 0.3 * ra if bore is None else bore
    if isinstance(bore, bool) or not 0 <= bore < 2 * rf:
        raise ValueError("轴孔直径必须非负且小于齿根圆直径")

    def roll(radius):
        return math.sqrt(max(0.0, (radius / rb) ** 2 - 1))

    def involute(t):
        return t - math.atan(t)

    pitch = math.tau / z
    base_angle = pitch / 4 + involute(roll(rp))
    t0, tp, ta = (roll(r) for r in (max(rb, rf), rp, ra))
    root_angle = base_angle - involute(t0)
    tip_angle = base_angle - involute(ta)
    if not 0 < tip_angle < root_angle < pitch / 2:
        raise ValueError("齿顶或齿根相交，请调整齿数或压力角")

    # 分度圆为显式插值点，分度圆弧齿厚为 πm/2。
    samples = [t0 + (tp - t0) * i / 12 for i in range(12)]
    samples.extend(tp + (ta - tp) * i / 12 for i in range(13))
    flank = [(rb * math.hypot(1, t), base_angle - involute(t)) for t in samples]
    return GearProfile(z, pitch, rp, ra, rf, rb, bore, tuple(flank))


@dataclass(frozen=True)
class BoreSlot:
    half_width: float
    chord_y: float
    top_y: float


def bore_slot(bore, root_radius, width, depth):
    """轮毂槽由孔的上侧向外开，槽深从孔半径量起。"""
    if width is None and depth is None:
        return None
    positive(keyway_width=width, keyway_depth=depth)
    if width >= bore:
        raise ValueError("轮毂键槽宽度必须小于轴孔直径")
    half = width / 2
    radius = bore / 2
    top = radius + depth
    if math.hypot(half, top) >= root_radius:
        raise ValueError("轮毂键槽角点达到或超出齿根圆")
    return BoreSlot(half, math.sqrt(radius ** 2 - half ** 2), top)


@dataclass(frozen=True)
class Keyway:
    center: float  # 槽中心距轴左端
    radius: float  # 所在轴段半径
    width: float
    depth: float
    length: float


@dataclass(frozen=True)
class Shaft:
    diameters: tuple[float, ...]
    lengths: tuple[float, ...]
    slot: Keyway | None


def shaft_geometry(diameters=None, lengths=None, *, length=None, diameter=None,
                   n_steps=None, keyway_width=None, keyway_depth=None,
                   keyway_length=None, keyway_segment=None, with_keyway=None):
    """键槽按从 1 开始的轴段编号定位，轴向居中。未指定任何键槽参数时为光轴。"""
    if n_steps is not None:
        if not isinstance(n_steps, int) or isinstance(n_steps, bool) or n_steps < 1:
            raise ValueError("轴段数必须为正整数")
        if any(v is not None and len(v) != n_steps for v in (diameters, lengths)):
            raise ValueError("轴段数与给定的直径或长度列表不符")
        if lengths is None:
            lengths = [150.0 / n_steps] * n_steps
        if diameters is None and diameter is None:
            diameter = 30.0
    if diameter is not None and diameters is not None:
        raise ValueError("请只指定 diameter 或 diameters 之一")
    if diameters is None:
        diameters = [40, 55, 40, 30]
    if lengths is None:
        lengths = [60, 35, 45, 25]
    if isinstance(diameters, (str, bytes)) or isinstance(lengths, (str, bytes)):
        raise ValueError("轴段尺寸必须是数值列表")
    # 参数化单值入口：轴径/轴长
    if diameter is not None:
        diameters = [diameter] * len(lengths)
    if not diameters or not lengths:
        raise ValueError("阶梯轴 diameters/lengths 不能为空")
    if len(diameters) != len(lengths):
        raise ValueError(
            f"阶梯轴直径段数({len(diameters)})与长度段数({len(lengths)})不一致")
    for dia, segment in zip(diameters, lengths):
        positive(diameter=dia, length=segment)
    if length is not None:
        positive(length=length)
        factor = length / sum(lengths)
        lengths = [v * factor for v in lengths]
    specified = any(v is not None for v in
                    (keyway_width, keyway_depth, keyway_length, keyway_segment))
    if with_keyway is not None and not isinstance(with_keyway, bool):
        raise ValueError("with_keyway 必须是布尔值")
    if with_keyway is False and specified:
        raise ValueError("禁用键槽时不能同时指定键槽参数")
    slot = None
    if specified or with_keyway:
        segment = min(2, len(lengths)) if keyway_segment is None else keyway_segment
        if (not isinstance(segment, int) or isinstance(segment, bool)
                or not 1 <= segment <= len(lengths)):
            raise ValueError("键槽轴段编号从 1 开始，不能超过轴段数")
        index = segment - 1
        radius = diameters[index] / 2
        span = lengths[index]
        depth = radius * 0.15 if keyway_depth is None else keyway_depth
        width = radius * 0.5 if keyway_width is None else keyway_width
        size = span * 0.6 if keyway_length is None else keyway_length
        positive(keyway_depth=depth, keyway_width=width, keyway_length=size)
        if depth >= radius or size > span:
            raise ValueError("槽深必须小于轴半径，槽长不得超过所在轴段")
        if width / 2 > math.sqrt(depth * (2 * radius - depth)):
            raise ValueError("键槽宽度超过槽底处的轴截面弦长")
        slot = Keyway(sum(lengths[:index]) + span / 2, radius, width, depth, size)
    return Shaft(tuple(diameters), tuple(lengths), slot)


def key_dimensions(k_type, b, h, L, width, height, length, key_type):
    kind = k_type if key_type is None else key_type
    b = b if width is None else width
    h = h if height is None else height
    L = L if length is None else length
    positive(b=b, h=h, L=L)
    if kind not in ("A", "B", "C", "woodruff"):
        raise ValueError("键型须为 A、B、C 或 woodruff")
    if (kind == "A" and L <= b) or (kind == "C" and L <= b / 2):
        raise ValueError("键长不足以容纳圆头")
    return kind, b, h, L
