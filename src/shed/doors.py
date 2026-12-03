"""Custom-built double shed doors (T1-11 skin, 2x4 frame + anti-sag braces, 1x4 face trim, hardware)."""

from __future__ import annotations

import math
from dataclasses import dataclass

from build123d import Part, Plane, Polygon, Pos, Rot, extrude

from .config import ShedConfig
from .lumber import BomCollector, board_box, box_at, lumber_dims
from .walls import RoughOpening


@dataclass(frozen=True)
class DoorsAssembly:
    framing: list[Part]
    panels: list[Part]
    trim: list[Part]


def _diagonal_brace(
    *,
    x_hinge: float,
    x_latch: float,
    z_low: float,
    z_high: float,
    brace_w: float,
    y0: float,
    brace_t: float,
    nominal: str,
    bom: BomCollector,
    assembly: str,
) -> Part:
    """Create a mitered compression diagonal brace inside a rectangular door bay.

    Runs upward from the bottom-hinge corner toward the top-latch corner so
    gravity puts the wood brace into compression against the hinge.
    """
    dx = abs(x_latch - x_hinge)
    dz = z_high - z_low
    diag = math.hypot(dx, dz)
    # Horizontal notch width at top/bottom rails so a `brace_w` board fits cleanly
    horiz_foot = min(brace_w * (diag / dz), dx * 0.45)
    direction = 1.0 if x_latch > x_hinge else -1.0

    pts_xz = [
        (x_hinge, z_low),
        (x_hinge + direction * horiz_foot, z_low),
        (x_latch, z_high),
        (x_latch - direction * horiz_foot, z_high),
    ]
    poly = Pos(0.0, y0, 0.0) * (Plane.XZ * Polygon(*pts_xz, align=None))
    part = extrude(poly, amount=brace_t, dir=(0, 1, 0))
    part.label = f"{nominal} Door diagonal brace"

    cut_len = math.hypot(dx, dz)
    bom.add_lumber(
        assembly=assembly,
        role="Door anti-sag diagonal brace",
        nominal=nominal,
        length_in=cut_len,
        note="Mitered ends; runs up from hinge side to latch side",
    )
    return part


def _swing_part(part: Part, hinge_x: float, hinge_y: float, angle_deg: float) -> Part:
    if abs(angle_deg) < 1e-6:
        return part
    shifted = Pos(-hinge_x, -hinge_y, 0.0) * part
    rotated = Rot(0.0, 0.0, angle_deg) * shifted
    res = Pos(hinge_x, hinge_y, 0.0) * rotated
    res.label = part.label
    return res


def build_doors(
    cfg: ShedConfig,
    door_op: RoughOpening,
    z_subfloor_top: float,
    bom: BomCollector,
) -> DoorsAssembly:
    """Build custom double doors, exterior doorway casing, and door hardware."""
    framing: list[Part] = []
    panels: list[Part] = []
    trim: list[Part] = []

    t_sid = cfg.wall_siding_thickness_in
    frame_t, frame_w = lumber_dims(cfg.door_frame_size)
    trim_t, trim_w = lumber_dims(cfg.door_trim_size)

    # 1. Exterior 1x4 doorway casing (frames the rough opening & overlaps door gap)
    z_ro_top = z_subfloor_top + door_op.head_height_above_subfloor
    casing_h = z_ro_top - z_subfloor_top
    y_casing = -t_sid - trim_t

    for x_cas in (door_op.u0 - trim_w, door_op.u1):
        trim.append(
            board_box(
                nominal=cfg.door_trim_size,
                x0=x_cas,
                y0=y_casing,
                z0=z_subfloor_top,
                dx=trim_w,
                dy=trim_t,
                dz=casing_h,
                length_in=casing_h,
                bom=bom,
                assembly="Custom Double Doors",
                role="Doorway side casing",
            )
        )
    head_casing_len = door_op.ro_width + 2 * trim_w
    trim.append(
        board_box(
            nominal=cfg.door_trim_size,
            x0=door_op.u0 - trim_w,
            y0=y_casing,
            z0=z_ro_top,
            dx=head_casing_len,
            dy=trim_t,
            dz=trim_w,
            length_in=head_casing_len,
            bom=bom,
            assembly="Custom Double Doors",
            role="Doorway head casing",
        )
    )

    # 2. Custom Left & Right door leaves
    side_gap = 0.125
    center_gap = 0.25
    top_gap = 0.25
    bot_gap = 0.25

    leaf_w = (door_op.ro_width - 2 * side_gap - center_gap) / 2.0
    leaf_h = door_op.ro_height - top_gap - bot_gap
    z_leaf_bot = z_subfloor_top + bot_gap
    z_leaf_top = z_leaf_bot + leaf_h

    left_x0 = door_op.u0 + side_gap
    right_x0 = door_op.u1 - side_gap - leaf_w

    for leaf_name, lx0, is_left in [
        ("Left door leaf", left_x0, True),
        ("Right door leaf", right_x0, False),
    ]:
        lx1 = lx0 + leaf_w
        hinge_x = lx0 if is_left else lx1
        swing_deg = -cfg.door_swing_open_deg if is_left else cfg.door_swing_open_deg

        leaf_frames: list[Part] = []
        leaf_panels: list[Part] = []
        leaf_trims: list[Part] = []

        # Exterior plywood / T1-11 door skin flush with front wall siding
        t_skin = cfg.door_panel_thickness_in
        leaf_panels.append(
            box_at(
                lx0,
                -t_skin,
                z_leaf_bot,
                leaf_w,
                t_skin,
                leaf_h,
                label=f"{leaf_name} T1-11 skin",
            )
        )

        # Interior 2x4 structural perimeter stiles + 3 rails (laid flat, Y in [0, 1.5])
        for sx0, s_role in [(lx0, "hinge stile"), (lx1 - frame_w, "latch stile")]:
            leaf_frames.append(
                board_box(
                    nominal=cfg.door_frame_size,
                    x0=sx0,
                    y0=0.0,
                    z0=z_leaf_bot,
                    dx=frame_w,
                    dy=frame_t,
                    dz=leaf_h,
                    length_in=leaf_h,
                    bom=bom,
                    assembly="Custom Double Doors",
                    role=f"Door 2x4 {s_role}",
                )
            )

        rail_len = leaf_w - 2 * frame_w
        z_mid_rail = z_leaf_bot + (leaf_h - frame_w) / 2.0
        for rz0, r_role in [
            (z_leaf_bot, "bottom rail"),
            (z_mid_rail, "middle rail"),
            (z_leaf_top - frame_w, "top rail"),
        ]:
            leaf_frames.append(
                board_box(
                    nominal=cfg.door_frame_size,
                    x0=lx0 + frame_w,
                    y0=0.0,
                    z0=rz0,
                    dx=rail_len,
                    dy=frame_t,
                    dz=frame_w,
                    length_in=rail_len,
                    bom=bom,
                    assembly="Custom Double Doors",
                    role=f"Door 2x4 {r_role}",
                )
            )

        # Two anti-sag compression diagonal braces (lower bay & upper bay)
        inner_hinge_x = lx0 + frame_w if is_left else lx1 - frame_w
        inner_latch_x = lx1 - frame_w if is_left else lx0 + frame_w
        for bz0, bz1 in [
            (z_leaf_bot + frame_w, z_mid_rail),
            (z_mid_rail + frame_w, z_leaf_top - frame_w),
        ]:
            leaf_frames.append(
                _diagonal_brace(
                    x_hinge=inner_hinge_x,
                    x_latch=inner_latch_x,
                    z_low=bz0,
                    z_high=bz1,
                    brace_w=frame_w,
                    y0=0.0,
                    brace_t=frame_t,
                    nominal=cfg.door_frame_size,
                    bom=bom,
                    assembly="Custom Double Doors",
                )
            )

        # Exterior 1x4 decorative face trim (stiles + top/middle/bottom rails)
        y_face_trim = -t_skin - trim_t
        for tx0 in (lx0, lx1 - trim_w):
            leaf_trims.append(
                board_box(
                    nominal=cfg.door_trim_size,
                    x0=tx0,
                    y0=y_face_trim,
                    z0=z_leaf_bot,
                    dx=trim_w,
                    dy=trim_t,
                    dz=leaf_h,
                    length_in=leaf_h,
                    bom=bom,
                    assembly="Custom Double Doors",
                    role="Door exterior face stile trim",
                )
            )

        face_rail_len = leaf_w - 2 * trim_w
        z_mid_trim = z_leaf_bot + (leaf_h - trim_w) / 2.0
        for tz0 in (z_leaf_bot, z_mid_trim, z_leaf_top - trim_w):
            leaf_trims.append(
                board_box(
                    nominal=cfg.door_trim_size,
                    x0=lx0 + trim_w,
                    y0=y_face_trim,
                    z0=tz0,
                    dx=face_rail_len,
                    dy=trim_t,
                    dz=trim_w,
                    length_in=face_rail_len,
                    bom=bom,
                    assembly="Custom Double Doors",
                    role="Door exterior face rail trim",
                )
            )

        # Center weather-stop astragal strip on the active (right) leaf
        if not is_left:
            astragal_x = lx0 - center_gap - 0.75
            leaf_trims.append(
                board_box(
                    nominal=cfg.door_trim_size,
                    x0=astragal_x,
                    y0=y_face_trim - trim_t,
                    z0=z_leaf_bot,
                    dx=trim_w,
                    dy=trim_t,
                    dz=leaf_h,
                    length_in=leaf_h,
                    bom=bom,
                    assembly="Custom Double Doors",
                    role="Center door astragal overlap trim",
                )
            )

        # Apply optional swing angle around each leaf's outer hinge line
        framing.extend(_swing_part(p, hinge_x, -t_skin, swing_deg) for p in leaf_frames)
        panels.extend(_swing_part(p, hinge_x, -t_skin, swing_deg) for p in leaf_panels)
        trim.extend(_swing_part(p, hinge_x, -t_skin, swing_deg) for p in leaf_trims)

    # Dedicated door skin sheets (or note that doorway cutout can be reused)
    door_skin_sqft = 2.0 * (leaf_w * leaf_h) / 144.0
    bom.add_sheets(
        assembly="Custom Double Doors",
        role="Door leaf exterior panels (2 leaves)",
        material='19/32" T1-11 Siding / Exterior Plywood (4\'x8\' sheets)',
        area_sqft=door_skin_sqft,
        full_sheets_4x8=2,
        note="Optional if you carefully cut & reuse the two panels removed from the front doorway",
    )

    bom.add_hardware(
        assembly="Custom Double Doors",
        name='6" Heavy-duty T-strap hinges',
        qty=6,
        note="3 hinges per door leaf",
    )
    bom.add_hardware(
        assembly="Custom Double Doors",
        name='6" Interior barrel / Cane bolts (top & bottom of passive leaf)',
        qty=2,
    )
    bom.add_hardware(
        assembly="Custom Double Doors",
        name="Locking shed T-handle latch set",
        qty=1,
    )

    return DoorsAssembly(framing=framing, panels=panels, trim=trim)
