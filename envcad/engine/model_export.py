"""单零件 DXF 和 STEP 成套输出，回读成功后再替换目标文件。"""
from __future__ import annotations

import math
from pathlib import Path
from shutil import copy2
from tempfile import TemporaryDirectory

from . import step_bridge
from .geometry_check import check_step_shape
from .part_geometry import shaft_geometry
from ..standards import mechanical
from ..standards.frame import FrameInfo


def mechanical_sheet(draw_fn, params, info, scale):
    """保持零件实物尺寸与标准纸幅，只调整出图比例和整体位置。"""
    from ezdxf import bbox
    from .dxf_base import new_drawing
    from ..standards.frame import draw_frame, TITLE_H, TITLE_SCALE

    if scale is not None and (not math.isfinite(scale) or scale <= 0):
        raise ValueError("比例倒数须为正数")
    scales = [scale] if scale is not None else [1, 2, 5, 10, 20, 50, 100]
    info.date = ""
    for ratio in scales:
        doc, _ = new_drawing(ratio)
        ms = doc.modelspace()
        draw_fn(ms, (0, 0), scale=ratio, **params)
        content = list(ms)
        bounds = bbox.extents(content, fast=True)
        if not bounds.has_data:
            raise ValueError("没有可绘制的零件")
        info.scale_str = f"1:{ratio:g}"
        x0, y0, x1, y1 = draw_frame(doc, ratio, info)
        y0 += TITLE_H * TITLE_SCALE[info.size] * ratio
        margin = 5 * ratio
        if bounds.size.x + 2 * margin > x1 - x0 or bounds.size.y + 2 * margin > y1 - y0:
            continue
        dx = (x0 + x1) / 2 - bounds.center.x
        dy = (y0 + y1) / 2 - bounds.center.y
        for entity in content:
            entity.translate(dx, dy, 0)
        return doc
    raise ValueError("零件超出可用图幅，请增大 --scale 或选择更大图纸")


_DRAW = {
    "spur_gear": mechanical.draw_spur_gear,
    "stepped_shaft": mechanical.draw_stepped_shaft,
    "key": mechanical.draw_key,
}

_FIELDS = {
    "spur_gear": {"m", "z", "b", "pressure_angle", "bore", "keyway_width", "keyway_depth"},
    "stepped_shaft": {"diameters", "lengths", "diameter", "length", "n_steps",
                      "with_keyway", "keyway_width", "keyway_depth",
                      "keyway_length", "keyway_segment"},
    "key": {"k_type", "b", "h", "L", "key_type", "width", "height", "length"},
}


def _dimensions(kind, params):
    if kind not in _DRAW:
        raise ValueError(f"不支持的零件 {kind}")
    if not isinstance(params, dict):
        raise ValueError("参数必须是 JSON 对象")
    unknown = set(params) - _FIELDS[kind]
    if unknown:
        raise ValueError(f"未知参数 {sorted(unknown)}，可用参数 {sorted(_FIELDS[kind])}")
    values = dict(params)
    if kind == "spur_gear":
        # 两个旧入口的默认模数不同，联合模式统一指定。
        values.setdefault("m", 4.0)
    elif kind == "stepped_shaft":
        values["with_keyway"] = shaft_geometry(**values).slot is not None
    else:
        for name, alias in (("k_type", "key_type"), ("b", "width"), ("h", "height"), ("L", "length")):
            if name in values and alias in values:
                raise ValueError(f"{name} 与 {alias} 不能重复指定")
        if values.get("k_type", values.get("key_type")) not in (None, "A", "B", "C"):
            raise ValueError("平键仅支持 A、B、C 型")
    return values


def _write_step(kind, values, path):
    bd = step_bridge._bd()
    shape = step_bridge.make_part(kind, **values)
    step_bridge.save_step([shape], str(path))
    loaded = bd.import_step(str(path))
    check = check_step_shape(loaded, expect_size=tuple(shape.bounding_box().size))
    if not check.ok or check.warnings:
        raise ValueError(check.summary())
    if not loaded.volume > 0 or not math.isclose(loaded.volume, shape.volume, rel_tol=1e-5):
        raise ValueError("STEP 回读体积与原始实体不一致")


def _write_dxf(kind, values, path, scale, size, orientation):
    import ezdxf
    if kind == "spur_gear":
        values = dict(values, detailed=True)
    info = FrameInfo(title=kind, project="机械零件", drawing_no=f"P{list(_DRAW).index(kind)+1:02d}",
                     size=size, orientation=orientation)
    doc = mechanical_sheet(_DRAW[kind], values, info, scale)
    doc.saveas(str(path))
    loaded = ezdxf.readfile(str(path))
    audit = loaded.audit()
    if audit.errors or audit.fixes or loaded.units != ezdxf.units.MM or not len(loaded.modelspace()):
        raise ValueError("DXF 回读检查失败，请检查单位和图元")


def export_model(kind, params, out_dir, *, fmt="both", scale=None, size="A2",
                 orientation="landscape"):
    """返回生成的 Path 列表。无三维依赖时可指定 fmt="dxf"。"""
    if fmt not in ("both", "dxf", "step"):
        raise ValueError("format 须为 both、dxf 或 step")
    if size not in ("A0", "A1", "A2", "A3", "A4") or orientation not in ("portrait", "landscape"):
        raise ValueError("图幅或方向无效")
    values = _dimensions(kind, params)
    out = Path(out_dir).resolve()
    out.mkdir(parents=True, exist_ok=True)
    formats = ["dxf", "step"] if fmt == "both" else [fmt]
    destinations = [out / f"{kind}.{ext}" for ext in formats]
    with TemporaryDirectory(dir=out) as temp:
        staged = [Path(temp) / p.name for p in destinations]
        for path in staged:
            if path.suffix == ".dxf":
                _write_dxf(kind, values, path, scale, size, orientation)
            else:
                _write_step(kind, values, path)
        # 两个文件都校验后才发布。若第二个目标被 CAD 锁住，恢复第一个。
        backups = {}
        for source, dest in zip(staged, destinations):
            if dest.exists():
                if not dest.is_file() or dest.is_symlink():
                    raise ValueError(f"目标不是普通文件 {dest}")
                backup = source.with_suffix(source.suffix + ".bak")
                copy2(dest, backup)
                backups[dest] = backup
        published = []
        try:
            for source, dest in zip(staged, destinations):
                source.replace(dest)
                published.append(dest)
        except OSError:
            for dest in published:
                if dest in backups:
                    backups[dest].replace(dest)
                else:
                    dest.unlink(missing_ok=True)
            raise
    return destinations
