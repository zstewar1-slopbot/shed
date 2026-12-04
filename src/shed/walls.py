"""Stick-framed walls (front, back, left & right gable walls), siding, and exterior trim.

Uses build123d Algebra mode:
- 92-5/8" precut studs at 16" OC locked to exterior 4x8 sheet seams
- 3-stud California corners with interior nailing flanges
- Interlocking double top plates tying front/back and side walls together
- Parametric door & window rough openings (king studs, jack studs, doubled 2x6
  headers with 1/2" plywood spacer, rough window sills, top & bottom cripples)
- Beveled gable-end studs and framed 12"x12" gable louver vent rough openings
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Literal

from build123d import Part, Plane, Polygon, Pos, extrude

from .config import RoofMetrics, ShedConfig
from .lumber import BomCollector, board_box, box_at, lumber_dims


@dataclass(frozen=True)
class RoughOpening:
    kind: Literal["door", "window"]
    u_center: float
    ro_width: float
    ro_height: float
    head_height_above_subfloor: float
    header_size: str
    label: str

    @property
    def u0(self) -> float:
        return self.u_center - self.ro_width / 2.0

    @property
    def u1(self) -> float:
        return self.u_center + self.ro_width / 2.0


@dataclass(frozen=True)
class WallsAssembly:
    framing: list[Part]
    front_framing: list[Part]
    back_framing: list[Part]
    left_framing: list[Part]
    right_framing: list[Part]
    siding: list[Part]
    trim: list[Part]
    z_wall_top: float
    front_openings: list[RoughOpening]
    roof_metrics: RoofMetrics


def _place_wall_board(
    *,
    axis: Literal["X", "Y"],
    u0: float,
    du: float,
    v0: float,
    dv: float,
    z0: float,
    dz: float,
    nominal: str,
    length_in: float,
    bom: BomCollector,
    assembly: str,
    role: str,
    treated: bool = False,
    note: str = "",
) -> Part:
    if axis == "X":
        return board_box(
            nominal=nominal,
            x0=u0,
            y0=v0,
            z0=z0,
            dx=du,
            dy=dv,
            dz=dz,
            length_in=length_in,
            bom=bom,
            assembly=assembly,
            role=role,
            treated=treated,
            note=note,
        )
    return board_box(
        nominal=nominal,
        x0=v0,
        y0=u0,
        z0=z0,
        dx=dv,
        dy=du,
        dz=dz,
        length_in=length_in,
        bom=bom,
        assembly=assembly,
        role=role,
        treated=treated,
        note=note,
    )


def _frame_wall(
    *,
    cfg: ShedConfig,
    bom: BomCollector,
    assembly_name: str,
    axis: Literal["X", "Y"],
    v_origin: float,
    interior_on_max_v: bool,
    u_start: float,
    u_end: float,
    upper_plate_u0: float,
    upper_plate_u1: float,
    total_building_span: float,
    z_subfloor: float,
    california_corners: bool,
    openings: list[RoughOpening],
) -> list[Part]:
    """Frame one rectangular stick wall in Algebra mode."""
    parts: list[Part] = []
    stud_t, stud_w = lumber_dims(cfg.wall_stud_size)
    z_bot_plate_top = z_subfloor + stud_t
    z_stud_top = z_bot_plate_top + cfg.precut_stud_length_in
    z_low_top_plate_top = z_stud_top + stud_t

    # 1. Bottom plate (split at door rough openings)
    door_spans = sorted((op.u0, op.u1) for op in openings if op.kind == "door")
    plate_segments: list[tuple[float, float]] = []
    cursor = u_start
    for d0, d1 in door_spans:
        if d0 > cursor + 0.5:
            plate_segments.append((cursor, d0))
        cursor = max(cursor, d1)
    if u_end > cursor + 0.5:
        plate_segments.append((cursor, u_end))

    for seg_u0, seg_u1 in plate_segments:
        parts.append(
            _place_wall_board(
                axis=axis,
                u0=seg_u0,
                du=seg_u1 - seg_u0,
                v0=v_origin,
                dv=stud_w,
                z0=z_subfloor,
                dz=stud_t,
                nominal=cfg.wall_stud_size,
                length_in=seg_u1 - seg_u0,
                bom=bom,
                assembly=assembly_name,
                role="Bottom plate",
                treated=cfg.pressure_treated_bottom_plate,
            )
        )

    # 2. Lower top plate & interlocking upper (tie) top plate
    parts.append(
        _place_wall_board(
            axis=axis,
            u0=u_start,
            du=u_end - u_start,
            v0=v_origin,
            dv=stud_w,
            z0=z_stud_top,
            dz=stud_t,
            nominal=cfg.wall_stud_size,
            length_in=u_end - u_start,
            bom=bom,
            assembly=assembly_name,
            role="Lower top plate",
        )
    )
    parts.append(
        _place_wall_board(
            axis=axis,
            u0=upper_plate_u0,
            du=upper_plate_u1 - upper_plate_u0,
            v0=v_origin,
            dv=stud_w,
            z0=z_low_top_plate_top,
            dz=stud_t,
            nominal=cfg.wall_stud_size,
            length_in=upper_plate_u1 - upper_plate_u0,
            bom=bom,
            assembly=assembly_name,
            role="Upper tie top plate",
        )
    )

    # Track occupied u-intervals so 16" OC layout studs never collide with corners or king/jack studs
    occupied_u: list[tuple[float, float]] = []

    # 3. End studs & 3-stud California corner backers
    for end_u0, is_left_end in [(u_start, True), (u_end - stud_t, False)]:
        parts.append(
            _place_wall_board(
                axis=axis,
                u0=end_u0,
                du=stud_t,
                v0=v_origin,
                dv=stud_w,
                z0=z_bot_plate_top,
                dz=cfg.precut_stud_length_in,
                nominal=cfg.wall_stud_size,
                length_in=cfg.precut_stud_length_in,
                bom=bom,
                assembly=assembly_name,
                role="End / corner stud",
                note='92-5/8" precut',
            )
        )
        occupied_u.append((end_u0, end_u0 + stud_t))

        if california_corners:
            backer_u0 = u_start + stud_t if is_left_end else u_end - stud_t - stud_w
            backer_v0 = v_origin + (stud_w - stud_t) if interior_on_max_v else v_origin
            parts.append(
                _place_wall_board(
                    axis=axis,
                    u0=backer_u0,
                    du=stud_w,
                    v0=backer_v0,
                    dv=stud_t,
                    z0=z_bot_plate_top,
                    dz=cfg.precut_stud_length_in,
                    nominal=cfg.wall_stud_size,
                    length_in=cfg.precut_stud_length_in,
                    bom=bom,
                    assembly=assembly_name,
                    role="Corner nailer stud",
                    note='92-5/8" precut (turned flat for 3-stud California corner)',
                )
            )
            occupied_u.append((backer_u0, backer_u0 + stud_w))

    # 4. Frame each door / window rough opening (king studs, jack studs, doubled header, rough sill)
    opening_zones: list[tuple[RoughOpening, float, float, float]] = []
    for op in openings:
        hdr_t, hdr_h = lumber_dims(op.header_size)
        z_ro_top = z_subfloor + op.head_height_above_subfloor
        z_hdr_top = z_ro_top + hdr_h
        jack_len = z_ro_top - z_bot_plate_top

        # King studs (full precut height)
        for king_u0 in (op.u0 - 2 * stud_t, op.u1 + stud_t):
            parts.append(
                _place_wall_board(
                    axis=axis,
                    u0=king_u0,
                    du=stud_t,
                    v0=v_origin,
                    dv=stud_w,
                    z0=z_bot_plate_top,
                    dz=cfg.precut_stud_length_in,
                    nominal=cfg.wall_stud_size,
                    length_in=cfg.precut_stud_length_in,
                    bom=bom,
                    assembly=assembly_name,
                    role=f"{op.label} king stud",
                    note='92-5/8" precut',
                )
            )
        # Jack (trimmer) studs supporting the header
        for jack_u0 in (op.u0 - stud_t, op.u1):
            parts.append(
                _place_wall_board(
                    axis=axis,
                    u0=jack_u0,
                    du=stud_t,
                    v0=v_origin,
                    dv=stud_w,
                    z0=z_bot_plate_top,
                    dz=jack_len,
                    nominal=cfg.wall_stud_size,
                    length_in=jack_len,
                    bom=bom,
                    assembly=assembly_name,
                    role=f"{op.label} jack stud",
                )
            )

        # Doubled header (2x6s on outer & inner faces flanking a 1/2" spacer)
        hdr_len = op.ro_width + 2 * stud_t
        for hdr_v0 in (v_origin, v_origin + stud_w - hdr_t):
            parts.append(
                _place_wall_board(
                    axis=axis,
                    u0=op.u0 - stud_t,
                    du=hdr_len,
                    v0=hdr_v0,
                    dv=hdr_t,
                    z0=z_ro_top,
                    dz=hdr_h,
                    nominal=op.header_size,
                    length_in=hdr_len,
                    bom=bom,
                    assembly=assembly_name,
                    role=f"{op.label} header (2-ply)",
                )
            )

        z_sill_bot = z_subfloor
        if op.kind == "window":
            z_ro_bot = z_ro_top - op.ro_height
            z_sill_bot = z_ro_bot - stud_t
            parts.append(
                _place_wall_board(
                    axis=axis,
                    u0=op.u0,
                    du=op.ro_width,
                    v0=v_origin,
                    dv=stud_w,
                    z0=z_sill_bot,
                    dz=stud_t,
                    nominal=cfg.wall_stud_size,
                    length_in=op.ro_width,
                    bom=bom,
                    assembly=assembly_name,
                    role=f"{op.label} rough sill",
                )
            )

        occupied_u.append((op.u0 - 2 * stud_t, op.u1 + 2 * stud_t))
        opening_zones.append((op, z_hdr_top, z_sill_bot, z_stud_top))

    # 5. 16" OC layout studs & cripple studs above/below openings
    step = 1
    cripple_counts: dict[str, int] = {op.label: 0 for op in openings}
    while True:
        u_center = step * cfg.wall_stud_spacing_in
        step += 1
        if u_center >= total_building_span - stud_t:
            break
        s_u0 = u_center - stud_t / 2.0
        s_u1 = s_u0 + stud_t
        if s_u0 < u_start + stud_t - 0.01 or s_u1 > u_end - stud_t + 0.01:
            continue

        # Check if inside an opening's rough span -> becomes top/bottom cripple(s)
        handled_in_opening = False
        for op, z_hdr_top, z_sill_bot, _ in opening_zones:
            if s_u0 >= op.u0 + 0.1 and s_u1 <= op.u1 - 0.1:
                cripple_counts[op.label] += 1
                top_cripple_len = z_stud_top - z_hdr_top
                if top_cripple_len >= 1.0:
                    parts.append(
                        _place_wall_board(
                            axis=axis,
                            u0=s_u0,
                            du=stud_t,
                            v0=v_origin,
                            dv=stud_w,
                            z0=z_hdr_top,
                            dz=top_cripple_len,
                            nominal=cfg.wall_stud_size,
                            length_in=top_cripple_len,
                            bom=bom,
                            assembly=assembly_name,
                            role=f"{op.label} top cripple",
                        )
                    )
                if op.kind == "window":
                    bot_cripple_len = z_sill_bot - z_bot_plate_top
                    if bot_cripple_len >= 1.0:
                        parts.append(
                            _place_wall_board(
                                axis=axis,
                                u0=s_u0,
                                du=stud_t,
                                v0=v_origin,
                                dv=stud_w,
                                z0=z_bot_plate_top,
                                dz=bot_cripple_len,
                                nominal=cfg.wall_stud_size,
                                length_in=bot_cripple_len,
                                bom=bom,
                                assembly=assembly_name,
                                role=f"{op.label} sill cripple",
                            )
                        )
                handled_in_opening = True
                break

        if handled_in_opening:
            continue

        # Skip if overlapping any corner or king/jack stud
        if any(not (s_u1 <= occ0 + 0.05 or s_u0 >= occ1 - 0.05) for occ0, occ1 in occupied_u):
            continue

        parts.append(
            _place_wall_board(
                axis=axis,
                u0=s_u0,
                du=stud_t,
                v0=v_origin,
                dv=stud_w,
                z0=z_bot_plate_top,
                dz=cfg.precut_stud_length_in,
                nominal=cfg.wall_stud_size,
                length_in=cfg.precut_stud_length_in,
                bom=bom,
                assembly=assembly_name,
                role="Common wall stud",
                note='92-5/8" precut',
            )
        )

    # Guarantee at least one center cripple if a narrow window missed 16" OC grid lines
    for op, z_hdr_top, z_sill_bot, _ in opening_zones:
        if cripple_counts[op.label] == 0:
            s_u0 = op.u_center - stud_t / 2.0
            top_cripple_len = z_stud_top - z_hdr_top
            if top_cripple_len >= 1.0:
                parts.append(
                    _place_wall_board(
                        axis=axis,
                        u0=s_u0,
                        du=stud_t,
                        v0=v_origin,
                        dv=stud_w,
                        z0=z_hdr_top,
                        dz=top_cripple_len,
                        nominal=cfg.wall_stud_size,
                        length_in=top_cripple_len,
                        bom=bom,
                        assembly=assembly_name,
                        role=f"{op.label} top cripple",
                    )
                )
            if op.kind == "window":
                bot_cripple_len = z_sill_bot - z_bot_plate_top
                if bot_cripple_len >= 1.0:
                    parts.append(
                        _place_wall_board(
                            axis=axis,
                            u0=s_u0,
                            du=stud_t,
                            v0=v_origin,
                            dv=stud_w,
                            z0=z_bot_plate_top,
                            dz=bot_cripple_len,
                            nominal=cfg.wall_stud_size,
                            length_in=bot_cripple_len,
                            bom=bom,
                            assembly=assembly_name,
                            role=f"{op.label} sill cripple",
                        )
                    )

    return parts


def _beveled_gable_stud(
    *,
    x0: float,
    stud_w: float,
    y0: float,
    y1: float,
    z_base: float,
    roof: RoofMetrics,
    nominal: str,
    bom: BomCollector,
    assembly: str,
    role: str,
) -> Part | None:
    """Create a vertical gable stud in `X in [x0, x0+stud_w]` beveled at top to `roof.z_rafter_bottom`."""
    z_top0 = roof.z_rafter_bottom(y0)
    z_top1 = roof.z_rafter_bottom(y1)
    if min(z_top0, z_top1) - z_base < 1.0:
        return None

    y_mid = roof.depth_in / 2.0
    if y0 < y_mid < y1:
        z_peak = roof.z_rafter_bottom(y_mid)
        pts_yz = [(y0, z_base), (y1, z_base), (y1, z_top1), (y_mid, z_peak), (y0, z_top0)]
        max_len = z_peak - z_base
    else:
        pts_yz = [(y0, z_base), (y1, z_base), (y1, z_top1), (y0, z_top0)]
        max_len = max(z_top0, z_top1) - z_base

    # Plane.YZ has local x = world Y, local y = world Z, normal = +X
    profile = Pos(x0, 0.0, 0.0) * (
        Plane.YZ * Polygon(*pts_yz, align=None)
    )
    part = extrude(profile, amount=stud_w, dir=(1, 0, 0))
    part.label = f"{nominal} {role}"
    bom.add_lumber(
        assembly=assembly,
        role=role,
        nominal=nominal,
        length_in=max_len,
        note="Top beveled to roof pitch",
    )
    return part


def _frame_gable_end(
    *,
    cfg: ShedConfig,
    roof: RoofMetrics,
    bom: BomCollector,
    assembly_name: str,
    x0: float,
) -> list[Part]:
    """Frame the triangular gable wall above the side-wall double top plate."""
    parts: list[Part] = []
    stud_t, stud_w = lumber_dims(cfg.wall_stud_size)
    z_base = roof.z_wall_top
    y_mid = cfg.depth_in / 2.0

    vent_y0 = y_mid - cfg.gable_vent_ro_width_in / 2.0
    vent_y1 = y_mid + cfg.gable_vent_ro_width_in / 2.0
    z_peak_under = roof.z_rafter_bottom(y_mid)
    vent_z_top = z_peak_under - cfg.gable_vent_peak_drop_in
    vent_z_bot = vent_z_top - cfg.gable_vent_ro_height_in
    has_vent = cfg.include_gable_vents and (vent_z_bot - stud_t > z_base + 1.5)

    occupied_y: list[tuple[float, float]] = []
    if has_vent:
        # Side trimmer studs flanking the 14"x14" gable vent rough opening
        for vy0 in (vent_y0 - stud_t, vent_y1):
            stud = _beveled_gable_stud(
                x0=x0,
                stud_w=stud_w,
                y0=vy0,
                y1=vy0 + stud_t,
                z_base=z_base,
                roof=roof,
                nominal=cfg.wall_stud_size,
                bom=bom,
                assembly=assembly_name,
                role="Gable vent side stud",
            )
            if stud is not None:
                parts.append(stud)
            occupied_y.append((vy0, vy0 + stud_t))

        # Horizontal top & bottom blocks framing the gable vent opening
        for vz0, role in [
            (vent_z_top, "Gable vent header block"),
            (vent_z_bot - stud_t, "Gable vent sill block"),
        ]:
            parts.append(
                board_box(
                    nominal=cfg.wall_stud_size,
                    x0=x0,
                    y0=vent_y0,
                    z0=vz0,
                    dx=stud_w,
                    dy=cfg.gable_vent_ro_width_in,
                    dz=stud_t,
                    length_in=cfg.gable_vent_ro_width_in,
                    bom=bom,
                    assembly=assembly_name,
                    role=role,
                )
            )

        # Center cripple under gable vent sill
        cripple_len = (vent_z_bot - stud_t) - z_base
        if cripple_len >= 1.5:
            parts.append(
                board_box(
                    nominal=cfg.wall_stud_size,
                    x0=x0,
                    y0=y_mid - stud_t / 2.0,
                    z0=z_base,
                    dx=stud_w,
                    dy=stud_t,
                    dz=cripple_len,
                    length_in=cripple_len,
                    bom=bom,
                    assembly=assembly_name,
                    role="Gable vent center cripple",
                )
            )
        occupied_y.append((vent_y0, vent_y1))

    # 16" OC beveled gable studs
    step = 1
    while True:
        y_center = step * cfg.wall_stud_spacing_in
        step += 1
        if y_center >= cfg.depth_in - stud_w:
            break
        sy0 = y_center - stud_t / 2.0
        sy1 = sy0 + stud_t
        if sy0 <= stud_w + 0.1 or sy1 >= cfg.depth_in - stud_w - 0.1:
            continue
        if any(not (sy1 <= oy0 + 0.05 or sy0 >= oy1 - 0.05) for oy0, oy1 in occupied_y):
            continue
        stud = _beveled_gable_stud(
            x0=x0,
            stud_w=stud_w,
            y0=sy0,
            y1=sy1,
            z_base=z_base,
            roof=roof,
            nominal=cfg.wall_stud_size,
            bom=bom,
            assembly=assembly_name,
            role="Gable stud",
        )
        if stud is not None:
            parts.append(stud)

    if has_vent:
        bom.add_hardware(
            assembly=assembly_name,
            name='12"x12" Louvered gable vent',
            qty=1,
        )

    return parts


def _build_exterior_siding_and_trim(
    *,
    cfg: ShedConfig,
    roof: RoofMetrics,
    z_siding_bot: float,
    z_wall_top: float,
    front_openings: list[RoughOpening],
    z_subfloor: float,
    bom: BomCollector,
) -> tuple[list[Part], list[Part]]:
    """Build exterior T1-11 wall siding panels (with cutouts) and 1x4 corner/window trim."""
    siding: list[Part] = []
    trim: list[Part] = []
    t_sid = cfg.wall_siding_thickness_in
    wall_h = z_wall_top - z_siding_bot

    # Front wall siding panel (with cutouts for double doors + windows)
    front_skin: Part = box_at(
        0.0, -t_sid, z_siding_bot, cfg.width_in, t_sid, wall_h, label="Front T1-11 siding"
    )
    for op in front_openings:
        z_ro_top = z_subfloor + op.head_height_above_subfloor
        z_ro_bot = z_siding_bot if op.kind == "door" else (z_ro_top - op.ro_height)
        cutout = box_at(
            op.u0,
            -t_sid - 0.5,
            z_ro_bot - 0.05,
            op.ro_width,
            t_sid + 1.0,
            (z_ro_top - z_ro_bot) + 0.05,
        )
        front_skin = front_skin - cutout
    front_skin.label = "Front T1-11 siding"
    siding.append(front_skin)

    # Back wall siding
    siding.append(
        box_at(
            0.0,
            cfg.depth_in,
            z_siding_bot,
            cfg.width_in,
            t_sid,
            wall_h,
            label="Back T1-11 siding",
        )
    )

    # Left & Right side + gable pentagon siding panels
    y_mid = cfg.depth_in / 2.0
    z_peak_siding = roof.z_rafter_bottom_unnotched(y_mid) + roof.rafter_plumb_depth_in * 0.25
    side_pts = [
        (0.0, z_siding_bot),
        (cfg.depth_in, z_siding_bot),
        (cfg.depth_in, z_wall_top),
        (y_mid, z_peak_siding),
        (0.0, z_wall_top),
    ]
    vent_y0 = y_mid - cfg.gable_vent_ro_width_in / 2.0
    z_peak_under = roof.z_rafter_bottom(y_mid)
    vent_z_top = z_peak_under - cfg.gable_vent_peak_drop_in
    vent_z_bot = vent_z_top - cfg.gable_vent_ro_height_in
    stud_t, _ = lumber_dims(cfg.wall_stud_size)
    has_vent = cfg.include_gable_vents and (vent_z_bot - stud_t > z_wall_top + 1.5)

    for x_face, label in [(-t_sid, "Left gable T1-11 siding"), (cfg.width_in, "Right gable T1-11 siding")]:
        poly = Pos(x_face, 0.0, 0.0) * (Plane.YZ * Polygon(*side_pts, align=None))
        panel: Part = extrude(poly, amount=t_sid, dir=(1, 0, 0))
        if has_vent:
            vent_cut = box_at(
                x_face - 0.5,
                vent_y0,
                vent_z_bot,
                t_sid + 1.0,
                cfg.gable_vent_ro_width_in,
                cfg.gable_vent_ro_height_in,
            )
            panel = panel - vent_cut
        panel.label = label
        siding.append(panel)

    # Calculate 4'x8' T1-11 siding sheet count:
    # Perimeter is 14 panel-widths (4' each). Wall + rim height is ~105-1/8" (96" full sheet
    # + 9-1/8" skirt/frieze band with Z-flashing; one 4'x8' sheet yields ~10 band strips).
    perimeter_panels = 2 * math.ceil(cfg.width_in / 48.0) + 2 * math.ceil(cfg.depth_in / 48.0)
    if wall_h <= 96.0 + 1e-6:
        wall_sheets = perimeter_panels
    else:
        extra_h = wall_h - 96.0
        strips_per_sheet = max(1, int(96.0 // (extra_h + 0.125)))
        band_sheets = math.ceil(perimeter_panels / strips_per_sheet)
        wall_sheets = perimeter_panels + band_sheets

    gable_peak_rise = z_peak_siding - z_wall_top
    gable_area_sqft = 2 * (0.5 * cfg.depth_in * gable_peak_rise) / 144.0
    gable_sheets = math.ceil((gable_area_sqft * 1.15) / 32.0)
    gross_wall_sqft = (
        2 * (cfg.width_in * wall_h) + 2 * (cfg.depth_in * wall_h)
    ) / 144.0 + gable_area_sqft
    bom.add_sheets(
        assembly="Exterior Siding",
        role="Wall & gable T1-11 siding panels",
        material='19/32" T1-11 Exterior Plywood Siding (4\'x8\' sheets; or buy 16 sheets of 4\'x9\' to skip Z-flashing)',
        area_sqft=gross_wall_sqft,
        full_sheets_4x8=wall_sheets + gable_sheets,
        note="Front doorway cutout panels can also be reused to skin the custom double doors",
    )

    # 1x4 Corner trim boards (8 vertical boards at the 4 building corners)
    trim_t, trim_w = lumber_dims(cfg.trim_board_size)
    for x_corner, is_left in [(-t_sid, True), (cfg.width_in + t_sid, False)]:
        x_front_back = x_corner - trim_t if is_left else x_corner
        x_f_trim = -t_sid if is_left else (cfg.width_in + t_sid - trim_w)
        # Front & Back face corner boards
        for y_face in (-t_sid - trim_t, cfg.depth_in + t_sid):
            trim.append(
                board_box(
                    nominal=cfg.trim_board_size,
                    x0=x_f_trim,
                    y0=y_face,
                    z0=z_siding_bot,
                    dx=trim_w,
                    dy=trim_t,
                    dz=wall_h,
                    length_in=wall_h,
                    bom=bom,
                    assembly="Exterior Trim",
                    role="Corner trim (front/back face)",
                )
            )
        # Side face corner boards (front & back corners)
        for y_side in (-t_sid, cfg.depth_in + t_sid - trim_w):
            trim.append(
                board_box(
                    nominal=cfg.trim_board_size,
                    x0=x_front_back,
                    y0=y_side,
                    z0=z_siding_bot,
                    dx=trim_t,
                    dy=trim_w,
                    dz=wall_h,
                    length_in=wall_h,
                    bom=bom,
                    assembly="Exterior Trim",
                    role="Corner trim (gable side face)",
                )
            )

    # Window exterior 1x4 casing trim
    for op in front_openings:
        if op.kind != "window":
            continue
        z_ro_top = z_subfloor + op.head_height_above_subfloor
        z_ro_bot = z_ro_top - op.ro_height
        y_trim = -t_sid - trim_t
        # Side casings
        for x_cas in (op.u0 - trim_w, op.u1):
            trim.append(
                board_box(
                    nominal=cfg.trim_board_size,
                    x0=x_cas,
                    y0=y_trim,
                    z0=z_ro_bot,
                    dx=trim_w,
                    dy=trim_t,
                    dz=op.ro_height,
                    length_in=op.ro_height,
                    bom=bom,
                    assembly="Exterior Trim",
                    role=f"{op.label} side casing",
                )
            )
        # Head & sill casings overlapping side casings
        head_w = op.ro_width + 2 * trim_w
        for z_cas, role in [
            (z_ro_top, f"{op.label} head casing"),
            (z_ro_bot - trim_w, f"{op.label} sill apron"),
        ]:
            trim.append(
                board_box(
                    nominal=cfg.trim_board_size,
                    x0=op.u0 - trim_w,
                    y0=y_trim,
                    z0=z_cas,
                    dx=head_w,
                    dy=trim_t,
                    dz=trim_w,
                    length_in=head_w,
                    bom=bom,
                    assembly="Exterior Trim",
                    role=role,
                )
            )
        bom.add_hardware(
            assembly="Front Wall",
            name=f'Shed window (fits {op.ro_width:.0f}"x{op.ro_height:.0f}" rough opening)',
            qty=1,
            note="Update window_ro_width_in / window_ro_height_in in config.py once measured",
        )

    return siding, trim


def build_walls(cfg: ShedConfig, z_subfloor_top: float, bom: BomCollector) -> WallsAssembly:
    """Build all four stick-framed walls, gable ends, exterior siding, and trim."""
    stud_t, stud_w = lumber_dims(cfg.wall_stud_size)
    z_wall_top = z_subfloor_top + stud_t + cfg.precut_stud_length_in + 2 * stud_t

    _, rafter_w = lumber_dims(cfg.rafter_size)
    roof_metrics = RoofMetrics.from_config(
        cfg=cfg,
        z_wall_top=z_wall_top,
        wall_depth_in=stud_w,
        rafter_width_in=rafter_w,
    )

    # Configure Front 16' wall openings: centered double doors + 2 symmetrical windows
    door_center = cfg.width_in / 2.0
    door_op = RoughOpening(
        kind="door",
        u_center=door_center,
        ro_width=cfg.door_ro_width_in,
        ro_height=cfg.door_ro_height_in,
        head_height_above_subfloor=cfg.door_ro_height_in,
        header_size=cfg.door_header_size,
        label="Double door",
    )
    front_openings: list[RoughOpening] = [door_op]

    if cfg.window_count_front >= 2:
        # Center each window in the clear wall bay between building corner and door RO
        left_bay_center = (stud_w + door_op.u0) / 2.0
        right_bay_center = (door_op.u1 + (cfg.width_in - stud_w)) / 2.0
        front_openings.extend(
            [
                RoughOpening(
                    kind="window",
                    u_center=left_bay_center,
                    ro_width=cfg.window_ro_width_in,
                    ro_height=cfg.window_ro_height_in,
                    head_height_above_subfloor=cfg.window_head_height_in,
                    header_size=cfg.window_header_size,
                    label="Left window",
                ),
                RoughOpening(
                    kind="window",
                    u_center=right_bay_center,
                    ro_width=cfg.window_ro_width_in,
                    ro_height=cfg.window_ro_height_in,
                    head_height_above_subfloor=cfg.window_head_height_in,
                    header_size=cfg.window_header_size,
                    label="Right window",
                ),
            ]
        )

    # Front wall (16' full width, Y in [0, 3.5])
    front_framing = _frame_wall(
        cfg=cfg,
        bom=bom,
        assembly_name="Front Wall",
        axis="X",
        v_origin=0.0,
        interior_on_max_v=True,
        u_start=0.0,
        u_end=cfg.width_in,
        upper_plate_u0=stud_w,
        upper_plate_u1=cfg.width_in - stud_w,
        total_building_span=cfg.width_in,
        z_subfloor=z_subfloor_top,
        california_corners=True,
        openings=front_openings,
    )

    # Back wall (16' full width, Y in [140.5, 144.0])
    back_framing = _frame_wall(
        cfg=cfg,
        bom=bom,
        assembly_name="Back Wall",
        axis="X",
        v_origin=cfg.depth_in - stud_w,
        interior_on_max_v=False,
        u_start=0.0,
        u_end=cfg.width_in,
        upper_plate_u0=stud_w,
        upper_plate_u1=cfg.width_in - stud_w,
        total_building_span=cfg.width_in,
        z_subfloor=z_subfloor_top,
        california_corners=True,
        openings=[],
    )

    # Left & Right 12' gable walls (nestled between Front & Back walls, Y in [3.5, 140.5])
    side_lists: dict[str, list[Part]] = {}
    for x0, name in [(0.0, "Left Gable Wall"), (cfg.width_in - stud_w, "Right Gable Wall")]:
        side_parts = _frame_wall(
            cfg=cfg,
            bom=bom,
            assembly_name=name,
            axis="Y",
            v_origin=x0,
            interior_on_max_v=(x0 == 0.0),
            u_start=stud_w,
            u_end=cfg.depth_in - stud_w,
            upper_plate_u0=0.0,
            upper_plate_u1=cfg.depth_in,
            total_building_span=cfg.depth_in,
            z_subfloor=z_subfloor_top,
            california_corners=False,
            openings=[],
        )
        side_parts.extend(
            _frame_gable_end(
                cfg=cfg,
                roof=roof_metrics,
                bom=bom,
                assembly_name=name,
                x0=x0,
            )
        )
        side_lists[name] = side_parts

    left_framing = side_lists["Left Gable Wall"]
    right_framing = side_lists["Right Gable Wall"]
    framing = [*front_framing, *back_framing, *left_framing, *right_framing]

    # Exterior T1-11 siding overlaps down over the floor rim joist (from Z=0 up to wall top)
    siding, trim = _build_exterior_siding_and_trim(
        cfg=cfg,
        roof=roof_metrics,
        z_siding_bot=0.0,
        z_wall_top=z_wall_top,
        front_openings=front_openings,
        z_subfloor=z_subfloor_top,
        bom=bom,
    )

    return WallsAssembly(
        framing=framing,
        front_framing=front_framing,
        back_framing=back_framing,
        left_framing=left_framing,
        right_framing=right_framing,
        siding=siding,
        trim=trim,
        z_wall_top=z_wall_top,
        front_openings=front_openings,
        roof_metrics=roof_metrics,
    )
