"""Boxed pressure-treated floor framing and staggered 4x8 subfloor decking."""

from __future__ import annotations

import math
from dataclasses import dataclass

from build123d import Part

from .config import ShedConfig
from .lumber import BomCollector, board_box, box_at, lumber_dims, on_center_positions


@dataclass(frozen=True)
class FloorAssembly:
    framing: list[Part]
    sheathing: list[Part]
    z_joist_top: float
    z_subfloor_top: float


def build_floor(cfg: ShedConfig, bom: BomCollector) -> FloorAssembly:
    """Build the boxed PT floor platform (with optional skids) and subfloor sheets."""
    framing: list[Part] = []
    sheathing: list[Part] = []

    z_cursor = 0.0

    # Optional PT skids running the 16' length underneath the floor joists
    if cfg.use_skids and cfg.skid_count >= 2:
        skid_w, skid_h = lumber_dims(cfg.skid_size)
        inset = 6.0
        usable_depth = cfg.depth_in - 2 * inset - skid_w
        for i in range(cfg.skid_count):
            y0 = inset + (usable_depth * i / (cfg.skid_count - 1))
            framing.append(
                board_box(
                    nominal=cfg.skid_size,
                    x0=0.0,
                    y0=y0,
                    z0=0.0,
                    dx=cfg.width_in,
                    dy=skid_w,
                    dz=skid_h,
                    length_in=cfg.width_in,
                    bom=bom,
                    assembly="Floor Frame",
                    role="Foundation skid",
                    treated=True,
                    note="Ground-contact PT (UC4B)",
                )
            )
        z_cursor = skid_h

    joist_t, joist_h = lumber_dims(cfg.floor_joist_size)

    # Front and back full-width rim (band) joists along X (16')
    framing.append(
        board_box(
            nominal=cfg.floor_joist_size,
            x0=0.0,
            y0=0.0,
            z0=z_cursor,
            dx=cfg.width_in,
            dy=joist_t,
            dz=joist_h,
            length_in=cfg.width_in,
            bom=bom,
            assembly="Floor Frame",
            role="Front rim joist",
            treated=True,
            note="Ground-contact PT",
        )
    )
    framing.append(
        board_box(
            nominal=cfg.floor_joist_size,
            x0=0.0,
            y0=cfg.depth_in - joist_t,
            z0=z_cursor,
            dx=cfg.width_in,
            dy=joist_t,
            dz=joist_h,
            length_in=cfg.width_in,
            bom=bom,
            assembly="Floor Frame",
            role="Back rim joist",
            treated=True,
            note="Ground-contact PT",
        )
    )

    # Cross joists spanning Y between front & back rim joists (boxes left & right ends flush)
    joist_len = cfg.depth_in - 2 * joist_t  # 141.0" (11'-9") for 12' depth
    joist_xs = on_center_positions(cfg.width_in, cfg.floor_joist_spacing_in, joist_t)
    for idx, x0 in enumerate(joist_xs):
        is_end = idx == 0 or idx == len(joist_xs) - 1
        role = "End rim joist" if is_end else "Floor joist"
        framing.append(
            board_box(
                nominal=cfg.floor_joist_size,
                x0=x0,
                y0=joist_t,
                z0=z_cursor,
                dx=joist_t,
                dy=joist_len,
                dz=joist_h,
                length_in=joist_len,
                bom=bom,
                assembly="Floor Frame",
                role=role,
                treated=True,
            )
        )

    # Staggered mid-span blocking between joists to prevent twist & bounce across 12' span
    if cfg.floor_midspan_blocking:
        mid_y = cfg.depth_in / 2.0
        for idx in range(len(joist_xs) - 1):
            bay_x0 = joist_xs[idx] + joist_t
            bay_x1 = joist_xs[idx + 1]
            block_len = bay_x1 - bay_x0
            if block_len <= 1.0:
                continue
            # Alternate front/back of centerline so blocks can be end-nailed cleanly
            y_block = mid_y if idx % 2 == 0 else mid_y - joist_t
            framing.append(
                board_box(
                    nominal=cfg.floor_joist_size,
                    x0=bay_x0,
                    y0=y_block,
                    z0=z_cursor,
                    dx=block_len,
                    dy=joist_t,
                    dz=joist_h,
                    length_in=block_len,
                    bom=bom,
                    assembly="Floor Frame",
                    role="Mid-span joist blocking",
                    treated=True,
                )
            )

    z_joist_top = z_cursor + joist_h

    # Subfloor sheets (4'x8' staggered rows across the floor deck)
    t_sub = cfg.subfloor_thickness_in
    row_idx = 0
    y_pos = 0.0
    while y_pos < cfg.depth_in - 1e-6:
        row_depth = min(48.0, cfg.depth_in - y_pos)
        # Stagger odd rows by 48" so 4-corner sheet joints never meet
        x_pos = 0.0
        first_panel_max = 48.0 if (row_idx % 2 == 1 and cfg.width_in > 48.0) else 96.0
        panel_idx = 0
        while x_pos < cfg.width_in - 1e-6:
            limit = first_panel_max if panel_idx == 0 else 96.0
            panel_w = min(limit, cfg.width_in - x_pos)
            sheathing.append(
                box_at(
                    x_pos,
                    y_pos,
                    z_joist_top,
                    panel_w,
                    row_depth,
                    t_sub,
                    label=f"Subfloor panel {panel_w:.0f}x{row_depth:.0f}",
                )
            )
            x_pos += panel_w
            panel_idx += 1
        y_pos += row_depth
        row_idx += 1

    floor_area_sqft = (cfg.width_in * cfg.depth_in) / 144.0
    # Exact 4x8 sheet count when dimensions are multiples of 4', otherwise with 5% waste
    exact_4x8 = (
        round(floor_area_sqft / 32.0)
        if (cfg.width_in % 48 == 0 and cfg.depth_in % 48 == 0)
        else math.ceil((floor_area_sqft * 1.05) / 32.0)
    )
    bom.add_sheets(
        assembly="Floor Frame",
        role="Subfloor decking",
        material='3/4" Tongue & Groove Plywood / Advantech OSB (PT recommended over gravel)',
        area_sqft=floor_area_sqft,
        full_sheets_4x8=exact_4x8,
        note="Laid perpendicular to joists with staggered 4' seams; glued + ring-shank nailed",
    )
    bom.add_hardware(
        assembly="Floor Frame",
        name='Subfloor construction adhesive (28 oz tubes)',
        qty=4,
        unit="tubes",
    )

    return FloorAssembly(
        framing=framing,
        sheathing=sheathing,
        z_joist_top=z_joist_top,
        z_subfloor_top=z_joist_top + t_sub,
    )
