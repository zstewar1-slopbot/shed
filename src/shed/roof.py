"""Gable roof framing (birdsmouth rafters, ridge board, collar ties, barge rafters, fascia, sheathing)."""

from __future__ import annotations

import math
from dataclasses import dataclass

from build123d import Part, Plane, Polygon, Pos, extrude

from .config import RoofMetrics, ShedConfig
from .lumber import BomCollector, board_box, lumber_dims, on_center_positions


@dataclass(frozen=True)
class RoofAssembly:
    framing: list[Part]
    sheathing: list[Part]
    trim: list[Part]


def _split_long_run(x0: float, x1: float, splice_x: float) -> list[tuple[float, float]]:
    """Split runs longer than 16' (192") at `splice_x` so standard <=16' lumber works."""
    if x1 - x0 <= 192.0 + 1e-6:
        return [(x0, x1)]
    return [(x0, splice_x), (splice_x, x1)]


def _make_rafter_pair(
    *,
    cfg: ShedConfig,
    roof: RoofMetrics,
    x0: float,
    raf_t: float,
    raf_w: float,
    ridge_half_t: float,
    with_birdsmouth: bool,
    bom: BomCollector,
    role: str,
) -> list[Part]:
    """Create front and back sloped rafters at `X in [x0, x0 + raf_t]`."""
    y_mid = cfg.depth_in / 2.0
    d_tail = -cfg.eave_overhang_in
    d_ridge = y_mid - ridge_half_t

    if with_birdsmouth:
        front_pts = [
            (d_tail, roof.z_rafter_bottom_unnotched(d_tail)),
            (0.0, roof.z_rafter_bottom_unnotched(0.0)),
            (0.0, roof.z_wall_top),
            (roof.seat_cut_in, roof.z_wall_top),
            (d_ridge, roof.z_rafter_bottom_unnotched(d_ridge)),
            (d_ridge, roof.z_rafter_top_at_dist(d_ridge)),
            (d_tail, roof.z_rafter_top_at_dist(d_tail)),
        ]
    else:
        front_pts = [
            (d_tail, roof.z_rafter_bottom_unnotched(d_tail)),
            (d_ridge, roof.z_rafter_bottom_unnotched(d_ridge)),
            (d_ridge, roof.z_rafter_top_at_dist(d_ridge)),
            (d_tail, roof.z_rafter_top_at_dist(d_tail)),
        ]

    back_pts = [(cfg.depth_in - y, z) for (y, z) in reversed(front_pts)]

    # True stock length along the rafter's grain (top sloped length + plumb cut projection)
    horiz_run = d_ridge - d_tail
    sloped_top = horiz_run * math.hypot(1.0, roof.slope)
    plumb_extra = raf_w * math.sin(cfg.roof_angle_rad)
    cut_len = sloped_top + plumb_extra

    parts: list[Part] = []
    for pts, side in [(front_pts, "front"), (back_pts, "back")]:
        poly = Pos(x0, 0.0, 0.0) * (Plane.YZ * Polygon(*pts, align=None))
        part = extrude(poly, amount=raf_t, dir=(1, 0, 0))
        part.label = f"{cfg.rafter_size} {role} ({side})"
        parts.append(part)
        bom.add_lumber(
            assembly="Roof Frame",
            role=role,
            nominal=cfg.rafter_size,
            length_in=cut_len,
            note=(
                f"{cfg.roof_pitch_rise:g}/12 plumb cuts + birdsmouth"
                if with_birdsmouth
                else f"{cfg.roof_pitch_rise:g}/12 plumb cuts (barge/fly rafter)"
            ),
        )
    return parts


def build_roof(cfg: ShedConfig, roof: RoofMetrics, bom: BomCollector) -> RoofAssembly:
    """Build gable roof framing, fascia/rake trim, and roof sheathing."""
    framing: list[Part] = []
    sheathing: list[Part] = []
    trim: list[Part] = []

    raf_t, raf_w = lumber_dims(cfg.rafter_size)
    ridge_t, ridge_h = lumber_dims(cfg.ridge_board_size)
    tie_t, tie_w = lumber_dims(cfg.collar_tie_size)
    fascia_t, fascia_w = lumber_dims(cfg.fascia_size)

    y_mid = cfg.depth_in / 2.0
    ridge_half_t = ridge_t / 2.0
    d_ridge = y_mid - ridge_half_t
    z_ridge_top = roof.z_rafter_top_at_dist(d_ridge)

    # 1. Ridge board (spliced on rafter center X=128" so both pieces fit <=12' stock)
    x_roof_min = -cfg.gable_overhang_in
    x_roof_max = cfg.width_in + cfg.gable_overhang_in
    splice_x = math.floor((x_roof_min + 144.0) / cfg.rafter_spacing_in) * cfg.rafter_spacing_in
    for rx0, rx1 in _split_long_run(x_roof_min, x_roof_max, splice_x=splice_x):
        framing.append(
            board_box(
                nominal=cfg.ridge_board_size,
                x0=rx0,
                y0=y_mid - ridge_half_t,
                z0=z_ridge_top - ridge_h,
                dx=rx1 - rx0,
                dy=ridge_t,
                dz=ridge_h,
                length_in=rx1 - rx0,
                bom=bom,
                assembly="Roof Frame",
                role="Ridge board",
            )
        )

    # 2. Common rafters at 16" OC across the 16' building width
    rafter_xs = on_center_positions(cfg.width_in, cfg.rafter_spacing_in, raf_t)
    for idx, x0 in enumerate(rafter_xs):
        framing.extend(
            _make_rafter_pair(
                cfg=cfg,
                roof=roof,
                x0=x0,
                raf_t=raf_t,
                raf_w=raf_w,
                ridge_half_t=ridge_half_t,
                with_birdsmouth=True,
                bom=bom,
                role="Common rafter",
            )
        )

        # Collar ties on interior rafters (upper third of roof triangle)
        is_interior = 0 < idx < len(rafter_xs) - 1
        if is_interior and cfg.collar_tie_every_n_rafters > 0:
            if idx % cfg.collar_tie_every_n_rafters == 0:
                z_tie_bot = roof.z_wall_top + 0.60 * (
                    roof.z_rafter_bottom(y_mid) - roof.z_wall_top
                )
                z_tie_top = z_tie_bot + tie_w
                # Intersect tie top & bottom with the sloped underside of front/back rafters
                d_top = roof.seat_cut_in + (z_tie_top - roof.z_wall_top) / roof.slope
                d_bot = roof.seat_cut_in + (z_tie_bot - roof.z_wall_top) / roof.slope
                if y_mid - d_top > 6.0:
                    tie_pts = [
                        (d_bot, z_tie_bot),
                        (cfg.depth_in - d_bot, z_tie_bot),
                        (cfg.depth_in - d_top, z_tie_top),
                        (d_top, z_tie_top),
                    ]
                    tie_poly = Pos(x0 + raf_t, 0.0, 0.0) * (
                        Plane.YZ * Polygon(*tie_pts, align=None)
                    )
                    tie_part = extrude(tie_poly, amount=tie_t, dir=(1, 0, 0))
                    tie_part.label = f"{cfg.collar_tie_size} Collar tie"
                    framing.append(tie_part)
                    bom.add_lumber(
                        assembly="Roof Frame",
                        role="Collar tie",
                        nominal=cfg.collar_tie_size,
                        length_in=cfg.depth_in - 2 * d_bot,
                        note=f"Ends beveled {90 - cfg.roof_angle_deg:.1f} deg to match rafter pitch",
                    )

    # 3. Gable overhang barge (fly) rafters + 2x4 ladder lookouts
    if cfg.gable_overhang_in > 1.5:
        for bx0, is_left in [
            (-cfg.gable_overhang_in, True),
            (cfg.width_in + cfg.gable_overhang_in - raf_t, False),
        ]:
            framing.extend(
                _make_rafter_pair(
                    cfg=cfg,
                    roof=roof,
                    x0=bx0,
                    raf_t=raf_t,
                    raf_w=raf_w,
                    ridge_half_t=ridge_half_t,
                    with_birdsmouth=False,
                    bom=bom,
                    role="Gable barge rafter",
                )
            )
            # Ladder lookout blocks spanning between end common rafter and barge rafter
            lookout_x0 = bx0 + raf_t if is_left else cfg.width_in
            lookout_len = cfg.gable_overhang_in - raf_t
            if lookout_len > 1.0:
                for d_pos in (12.0, 38.0):
                    for y_look in (d_pos, cfg.depth_in - d_pos - tie_t):
                        z_look = roof.z_rafter_top(y_look) - tie_w - 0.1
                        framing.append(
                            board_box(
                                nominal=cfg.collar_tie_size,
                                x0=lookout_x0,
                                y0=y_look,
                                z0=z_look,
                                dx=lookout_len,
                                dy=tie_t,
                                dz=tie_w,
                                length_in=lookout_len,
                                bom=bom,
                                assembly="Roof Frame",
                                role="Gable lookout block",
                            )
                        )

    # 4. Eave fascia boards (front & back) + sloped gable rake trim (left & right)
    z_eave_top = roof.z_rafter_top_at_dist(-cfg.eave_overhang_in)
    for fx0, fx1 in _split_long_run(x_roof_min, x_roof_max, splice_x=splice_x):
        # Front eave fascia
        trim.append(
            board_box(
                nominal=cfg.fascia_size,
                x0=fx0,
                y0=-cfg.eave_overhang_in - fascia_t,
                z0=z_eave_top - fascia_w,
                dx=fx1 - fx0,
                dy=fascia_t,
                dz=fascia_w,
                length_in=fx1 - fx0,
                bom=bom,
                assembly="Roof Trim",
                role="Front eave fascia",
            )
        )
        # Back eave fascia
        trim.append(
            board_box(
                nominal=cfg.fascia_size,
                x0=fx0,
                y0=cfg.depth_in + cfg.eave_overhang_in,
                z0=z_eave_top - fascia_w,
                dx=fx1 - fx0,
                dy=fascia_t,
                dz=fascia_w,
                length_in=fx1 - fx0,
                bom=bom,
                assembly="Roof Trim",
                role="Back eave fascia",
            )
        )

    # Sloped gable rake trim on left & right ends
    d_rake_tail = -cfg.eave_overhang_in - fascia_t
    rake_plumb_w = fascia_w * math.hypot(1.0, roof.slope)
    rake_len = (y_mid - d_rake_tail) * math.hypot(1.0, roof.slope) + fascia_w
    front_rake_pts = [
        (d_rake_tail, roof.z_rafter_top_at_dist(d_rake_tail) - rake_plumb_w),
        (y_mid, roof.z_ridge_top - rake_plumb_w),
        (y_mid, roof.z_ridge_top),
        (d_rake_tail, roof.z_rafter_top_at_dist(d_rake_tail)),
    ]
    back_rake_pts = [(cfg.depth_in - y, z) for (y, z) in reversed(front_rake_pts)]
    for rx_face in (x_roof_min - fascia_t, x_roof_max):
        for r_pts, side in [(front_rake_pts, "front"), (back_rake_pts, "back")]:
            r_poly = Pos(rx_face, 0.0, 0.0) * (Plane.YZ * Polygon(*r_pts, align=None))
            r_part = extrude(r_poly, amount=fascia_t, dir=(1, 0, 0))
            r_part.label = f"{cfg.fascia_size} Gable rake trim ({side})"
            trim.append(r_part)
            bom.add_lumber(
                assembly="Roof Trim",
                role="Gable rake fascia",
                nominal=cfg.fascia_size,
                length_in=rake_len,
                note=f"Peak mitered at {90 - cfg.roof_angle_deg:.1f} deg",
            )

    # 5. Sloped roof sheathing panels (front & back decks)
    t_sheath = cfg.roof_sheathing_thickness_in
    sheath_plumb_t = t_sheath * math.hypot(1.0, roof.slope)
    front_deck_pts = [
        (d_rake_tail, roof.z_rafter_top_at_dist(d_rake_tail)),
        (y_mid, roof.z_ridge_top),
        (y_mid, roof.z_ridge_top + sheath_plumb_t),
        (d_rake_tail, roof.z_rafter_top_at_dist(d_rake_tail) + sheath_plumb_t),
    ]
    back_deck_pts = [(cfg.depth_in - y, z) for (y, z) in reversed(front_deck_pts)]
    roof_len_x = x_roof_max - x_roof_min + 2 * fascia_t
    for d_pts, side in [(front_deck_pts, "Front"), (back_deck_pts, "Back")]:
        d_poly = Pos(x_roof_min - fascia_t, 0.0, 0.0) * (
            Plane.YZ * Polygon(*d_pts, align=None)
        )
        deck = extrude(d_poly, amount=roof_len_x, dir=(1, 0, 0))
        deck.label = f"{side} roof sheathing"
        sheathing.append(deck)

    slope_width_in = (y_mid - d_rake_tail) * math.hypot(1.0, roof.slope)
    roof_area_sqft = 2.0 * (roof_len_x * slope_width_in) / 144.0
    sheets_per_side = math.ceil(roof_len_x / 96.0) * math.ceil(slope_width_in / 48.0)
    # Tighter staggered layout check (width x slope vs 4x8 sheets + 10% waste)
    roof_sheets = min(2 * sheets_per_side, math.ceil((roof_area_sqft * 1.10) / 32.0))
    bom.add_sheets(
        assembly="Roof Sheathing",
        role="Roof deck panels",
        material='1/2" CDX Plywood or 7/16" Roof OSB (4\'x8\' sheets with H-clips)',
        area_sqft=roof_area_sqft,
        full_sheets_4x8=roof_sheets,
    )

    # Shingles (3 bundles = 1 square = 100 sq ft, +12% waste & ridge caps), underlayment, drip edge
    shingle_bundles = math.ceil((roof_area_sqft * 1.12) / 33.33)
    perimeter_lf = math.ceil((2 * roof_len_x + 4 * slope_width_in) / 12.0)
    bom.add_hardware(
        assembly="Roofing",
        name="Architectural asphalt shingles (bundles, ~33.3 sq ft/bundle, incl. ridge caps)",
        qty=shingle_bundles,
        unit="bundles",
        note=f"Covers {roof_area_sqft:.0f} sq ft roof deck + 12% waste/ridge",
    )
    bom.add_hardware(
        assembly="Roofing",
        name="Synthetic roof underlayment / 15# felt roll",
        qty=1,
        unit="roll",
    )
    bom.add_hardware(
        assembly="Roofing",
        name="10' Metal roof drip edge (eaves + rakes)",
        qty=math.ceil((perimeter_lf * 1.08) / 10.0),
        unit="pcs",
        note=f"~{perimeter_lf} linear ft perimeter",
    )

    return RoofAssembly(framing=framing, sheathing=sheathing, trim=trim)
