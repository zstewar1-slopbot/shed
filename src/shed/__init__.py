"""CLI entrypoint and public API for the 12x16 stick-framed shed model."""

from __future__ import annotations

import argparse
from dataclasses import replace
from pathlib import Path

from .bom import format_materials_markdown
from .config import ShedConfig
from .model import ShedModel, build_shed, export_all_outputs

__all__ = ["ShedConfig", "ShedModel", "build_shed", "export_all_outputs", "main"]


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Generate 12x16 stick-framed shed 3D CAD models and materials/cut list."
    )
    parser.add_argument(
        "--window-width",
        type=float,
        default=None,
        help="Window rough opening width in inches (default: 26.0)",
    )
    parser.add_argument(
        "--window-height",
        type=float,
        default=None,
        help="Window rough opening height in inches (default: 38.0)",
    )
    parser.add_argument(
        "--joist-size",
        type=str,
        default=None,
        choices=["2x4", "2x6", "2x8", "2x10", "2x12"],
        help="Floor joist nominal size (default: 2x6)",
    )
    parser.add_argument(
        "--use-skids",
        action="store_true",
        help="Place floor frame on four 16' PT 4x4 skids instead of directly on pad",
    )
    parser.add_argument(
        "--door-open-deg",
        type=float,
        default=None,
        help="Swing custom double doors ajar by N degrees in 3D exports (default: 0)",
    )
    parser.add_argument(
        "--export-dir",
        type=Path,
        default=Path("exports"),
        help="Directory to write STEP, GLB, SVG, CSV, and Markdown outputs (default: exports/)",
    )
    parser.add_argument(
        "--no-export",
        action="store_true",
        help="Print materials & cut list to stdout without writing CAD files",
    )
    args = parser.parse_args()

    cfg = ShedConfig()
    overrides: dict[str, object] = {}
    if args.window_width is not None:
        overrides["window_ro_width_in"] = args.window_width
    if args.window_height is not None:
        overrides["window_ro_height_in"] = args.window_height
    if args.joist_size is not None:
        overrides["floor_joist_size"] = args.joist_size
    if args.use_skids:
        overrides["use_skids"] = True
    if args.door_open_deg is not None:
        overrides["door_swing_open_deg"] = args.door_open_deg
    if overrides:
        cfg = replace(cfg, **overrides)  # type: ignore[arg-type]

    model = build_shed(cfg)
    report = format_materials_markdown(model.config, model.bom)
    print(report)

    if not args.no_export:
        written = export_all_outputs(model, args.export_dir)
        print("\nExported files:")
        for key, p in written.items():
            print(f"  - {key}: {p}")
