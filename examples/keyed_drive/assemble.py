"""生成配套图纸和三件装配模型。请先安装 envcad[step]。"""
from itertools import combinations
import json
from pathlib import Path
import sys

import build123d as bd
from envcad.engine.model_export import export_model
from envcad.engine.part_geometry import shaft_geometry
from envcad.engine.step_bridge import save_step


def main(out):
    folder = Path(__file__).parent
    parts = {}
    for kind in ("stepped_shaft", "spur_gear", "key"):
        params = json.loads((folder / f"{kind}.json").read_text(encoding="utf-8"))
        if kind == "stepped_shaft":
            slot = shaft_geometry(**params).slot
        _, path = export_model(kind, params, out)
        # 对实体本身施加装配变换，避免布尔计算使用包装 Compound 的局部子件。
        solid, = bd.import_step(str(path)).solids()
        solid.label = kind
        parts[kind] = solid
    # 轴沿 X，轴槽朝 +Z。齿轮旋至同轴，轮毂槽与轴槽相对。
    gear = parts["spur_gear"]
    gear = gear.moved(bd.Rot(0, 90, 0)).moved(bd.Rot(90, 0, 0))
    gear = gear.moved(bd.Pos(slot.center, 0, 0))
    key = parts["key"]
    key = key.moved(bd.Pos(slot.center - key.bounding_box().size.X / 2, 0,
                           slot.radius - slot.depth))
    assembly = [parts["stepped_shaft"], gear, key]
    check_interference(assembly)
    path = save_step(assembly, str(out / "keyed_drive.step"), "Keyed drive")
    reloaded = bd.import_step(path).solids()
    if len(reloaded) != 3:
        raise ValueError("装配模型应包含三个实体")
    check_interference(reloaded)
    print(path)


def check_interference(assembly):
    for a, b in combinations(assembly, 2):
        overlap = a & b
        if overlap is not None and sum(s.volume for s in overlap.solids()) > 1e-5:
            raise ValueError(f"实体干涉 {a.label} / {b.label}")


if __name__ == "__main__":
    main(Path(sys.argv[1] if len(sys.argv) > 1 else "out"))
