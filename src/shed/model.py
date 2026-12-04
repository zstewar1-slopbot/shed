"""Top-level 3D shed assembly builder and CAD/SVG/BOM exporters."""

from __future__ import annotations

import copy
from dataclasses import dataclass
from pathlib import Path

from build123d import Color, Compound, ExportSVG, Part, export_gltf, export_step

from .bom import add_standard_fasteners, format_materials_markdown, write_cut_list_csv
from .config import ShedConfig
from .doors import DoorsAssembly, build_doors
from .floor import FloorAssembly, build_floor
from .lumber import BomCollector
from .roof import RoofAssembly, build_roof
from .walls import WallsAssembly, build_walls


@dataclass(frozen=True)
class ShedModel:
    config: ShedConfig
    floor: FloorAssembly
    walls: WallsAssembly
    roof: RoofAssembly
    doors: DoorsAssembly
    bom: BomCollector
    framing_compound: Compound
    complete_compound: Compound


def _tint(parts: list[Part], hex_rgb: int, alpha: float = 1.0) -> list[Part]:
    color = Color(hex_rgb, alpha=alpha)
    for p in parts:
        p.color = color
    return parts


def build_shed(cfg: ShedConfig | None = None) -> ShedModel:
    """Construct the complete parametric 12x16 shed in build123d Algebra mode."""
    cfg = cfg or ShedConfig()
    bom = BomCollector()

    floor = build_floor(cfg, bom)
    walls = build_walls(cfg, floor.z_subfloor_top, bom)
    roof = build_roof(cfg, walls.roof_metrics, bom)
    door_op = next(op for op in walls.front_openings if op.kind == "door")
    doors = build_doors(cfg, door_op, floor.z_subfloor_top, bom)
    add_standard_fasteners(cfg, bom)

    # Apply distinct material colors for glTF / OCP CAD Viewer inspection
    _tint(floor.framing, 0x7A6848)  # Pressure-treated olive-brown
    _tint(floor.sheathing, 0xC9A66B)  # Subfloor OSB / plywood
    _tint(walls.framing, 0xDEB887)  # Kiln-dried SPF studs
    _tint(roof.framing, 0xD7AE79)  # Roof rafters & ridge
    _tint(doors.framing, 0xD2A670)  # Door 2x4 frame
    _tint(walls.siding, 0x9E5B50)  # Barn-red / cedar T1-11 siding
    _tint(doors.panels, 0x9E5B50)  # Matching T1-11 door skins
    _tint(walls.trim, 0xF2EFE9)  # Crisp white corner & window trim
    _tint(doors.trim, 0xF2EFE9)  # Crisp white door face trim & casing
    _tint(roof.trim, 0xF2EFE9)  # Crisp white fascia & rake trim
    _tint(roof.sheathing, 0x4A4E54)  # Charcoal roof deck

    framing_parts = [
        *floor.framing,
        *walls.framing,
        *roof.framing,
        *doors.framing,
    ]
    complete_parts = [
        *framing_parts,
        *floor.sheathing,
        *walls.siding,
        *doors.panels,
        *walls.trim,
        *doors.trim,
        *roof.trim,
        *roof.sheathing,
    ]

    framing_compound = Compound(
        label="ShedFraming",
        children=[copy.copy(p) for p in framing_parts],
    )
    complete_compound = Compound(
        label="ShedComplete",
        children=[copy.copy(p) for p in complete_parts],
    )

    return ShedModel(
        config=cfg,
        floor=floor,
        walls=walls,
        roof=roof,
        doors=doors,
        bom=bom,
        framing_compound=framing_compound,
        complete_compound=complete_compound,
    )


def export_svg_drawing(
    compound: Compound,
    path: Path,
    view_port_origin: tuple[float, float, float] = (320.0, -360.0, 240.0),
) -> None:
    """Project a 3D `Compound` to a clean technical isometric SVG line drawing."""
    path.parent.mkdir(parents=True, exist_ok=True)
    exporter = ExportSVG(scale=2.2)
    exporter.add_layer("Visible", line_color=(30, 35, 42), line_weight=0.35)
    visible, _ = compound.project_to_viewport(view_port_origin)
    exporter.add_shape(visible, layer="Visible")
    exporter.write(str(path))


def export_all_outputs(model: ShedModel, out_dir: Path) -> dict[str, Path]:
    """Export STEP, glTF (.glb), isometric SVGs, Markdown BOM, and CSV cut list."""
    out_dir.mkdir(parents=True, exist_ok=True)
    paths: dict[str, Path] = {}

    md_path = out_dir / "materials_and_cut_list.md"
    md_path.write_text(format_materials_markdown(model.config, model.bom), encoding="utf-8")
    paths["materials_md"] = md_path

    csv_path = out_dir / "cut_list.csv"
    write_cut_list_csv(model.bom, csv_path)
    paths["cut_list_csv"] = csv_path

    framing_step = out_dir / "shed_framing.step"
    export_step(model.framing_compound, str(framing_step))
    paths["framing_step"] = framing_step

    complete_step = out_dir / "shed_complete.step"
    export_step(model.complete_compound, str(complete_step))
    paths["complete_step"] = complete_step

    framing_glb = out_dir / "shed_framing.glb"
    export_gltf(model.framing_compound, str(framing_glb), binary=True)
    paths["framing_glb"] = framing_glb

    complete_glb = out_dir / "shed_complete.glb"
    export_gltf(model.complete_compound, str(complete_glb), binary=True)
    paths["complete_glb"] = complete_glb

    framing_svg = out_dir / "shed_framing_iso.svg"
    export_svg_drawing(model.framing_compound, framing_svg, view_port_origin=(320.0, -380.0, 230.0))
    paths["framing_svg"] = framing_svg

    barge_rafters = [p for p in model.roof.framing if "barge" in p.label.lower()]
    exterior_shell = Compound(
        label="ShedExteriorShell",
        children=[
            copy.copy(p)
            for p in [
                *model.floor.framing[:2],
                *model.floor.sheathing[:2],
                *model.walls.siding,
                *model.walls.trim,
                *model.doors.panels,
                *model.doors.trim,
                *barge_rafters,
                *model.roof.sheathing,
                *model.roof.trim,
            ]
        ],
    )
    complete_svg = out_dir / "shed_complete_iso.svg"
    export_svg_drawing(exterior_shell, complete_svg, view_port_origin=(320.0, -380.0, 230.0))
    paths["complete_svg"] = complete_svg

    from .blueprints import export_blueprint_sheets

    paths.update(export_blueprint_sheets(model, out_dir))

    return paths
