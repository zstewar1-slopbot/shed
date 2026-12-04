"""Orthographic architectural & structural framing blueprint generator (SVG).

Projects exact 3D B-Rep solids from `build123d` via `project_to_viewport`
(hidden-line removed) and overlays architectural dimension strings, extension
lines, 45-degree slash ticks, slope symbols, callouts, and title blocks.
"""

from __future__ import annotations

import copy
import html
import math
from dataclasses import dataclass
from pathlib import Path

from build123d import Compound, Part

from .lumber import fmt_feet_inches, fmt_fraction_in, lumber_dims
from .model import ShedModel

SHEET_W = 2200
SHEET_H = 1480

# Classic high-contrast architectural cyanotype blueprint palette
BG_BLUE = "#0B2545"
BG_PANEL = "#081C36"
GRID_MINOR = "#12345E"
GRID_MAJOR = "#194376"
BORDER_LINE = "#8ECAE6"
LINE_PRIMARY = "#F8FAFC"
LINE_SECONDARY = "#9AD1F5"
LINE_HIDDEN = "#4E89B8"
DIM_COLOR = "#7CE0FF"
ACCENT_GOLD = "#FFD166"


@dataclass(frozen=True)
class ViewPort2D:
    """Maps 2D CAD inch coordinates `(u, v)` (`+v` up) into an SVG pixel rectangle."""

    u_min: float
    v_min: float
    u_max: float
    v_max: float
    px_x: float
    px_y: float
    px_w: float
    px_h: float
    scale: float

    @classmethod
    def fit(
        cls,
        u_min: float,
        v_min: float,
        u_max: float,
        v_max: float,
        px_x: float,
        px_y: float,
        px_w: float,
        px_h: float,
        fixed_scale: float | None = None,
    ) -> ViewPort2D:
        span_u = max(1e-3, u_max - u_min)
        span_v = max(1e-3, v_max - v_min)
        scale = fixed_scale if fixed_scale is not None else min(px_w / span_u, px_h / span_v)
        return cls(u_min, v_min, u_max, v_max, px_x, px_y, px_w, px_h, scale)

    def map_pt(self, u: float, v: float) -> tuple[float, float]:
        cx_u = 0.5 * (self.u_min + self.u_max)
        cx_v = 0.5 * (self.v_min + self.v_max)
        px_cx = self.px_x + 0.5 * self.px_w
        px_cy = self.px_y + 0.5 * self.px_h
        sx = px_cx + (u - cx_u) * self.scale
        sy = px_cy - (v - cx_v) * self.scale
        return sx, sy


class BlueprintSheet:
    """SVG builder for a single architectural blueprint sheet."""

    def __init__(self, sheet_code: str, sheet_title: str, subtitle: str) -> None:
        self.sheet_code = sheet_code
        self.sheet_title = sheet_title
        self.subtitle = subtitle
        self.elements: list[str] = []
        self._init_frame()

    def _init_frame(self) -> None:
        self.elements.append(f'<rect width="{SHEET_W}" height="{SHEET_H}" fill="{BG_BLUE}"/>')
        gx0, gy0 = 40, 40
        gw, gh = SHEET_W - 80, SHEET_H - 165
        for gx in range(gx0 + 25, gx0 + gw, 25):
            is_maj = (gx - gx0) % 125 == 0
            col = GRID_MAJOR if is_maj else GRID_MINOR
            sw = "1.0" if is_maj else "0.55"
            self.elements.append(f'<line x1="{gx}" y1="{gy0}" x2="{gx}" y2="{gy0 + gh}" stroke="{col}" stroke-width="{sw}"/>')
        for gy in range(gy0 + 25, gy0 + gh, 25):
            is_maj = (gy - gy0) % 125 == 0
            col = GRID_MAJOR if is_maj else GRID_MINOR
            sw = "1.0" if is_maj else "0.55"
            self.elements.append(f'<line x1="{gx0}" y1="{gy}" x2="{gx0 + gw}" y2="{gy}" stroke="{col}" stroke-width="{sw}"/>')
        # Outer & inner blueprint borders
        self.elements.append(
            f'<rect x="26" y="26" width="{SHEET_W - 52}" height="{SHEET_H - 52}" fill="none" stroke="{BORDER_LINE}" stroke-width="1.5"/>'
        )
        self.elements.append(
            f'<rect x="40" y="40" width="{SHEET_W - 80}" height="{SHEET_H - 80}" fill="none" stroke="{LINE_PRIMARY}" stroke-width="2.2"/>'
        )

        # Zone coordinate markers around border (A-D vertical, 1-6 horizontal)
        for idx, letter in enumerate(["D", "C", "B", "A"]):
            zy = 40 + (idx + 0.5) * ((SHEET_H - 165) / 4.0)
            for zx in (33, SHEET_W - 33):
                self.elements.append(
                    f'<text x="{zx}" y="{zy + 4}" fill="{BORDER_LINE}" font-family="monospace" font-size="11" font-weight="bold" text-anchor="middle">{letter}</text>'
                )
        for idx in range(6):
            zx = 40 + (idx + 0.5) * ((SHEET_W - 80) / 6.0)
            for zy in (36, SHEET_H - 30):
                self.elements.append(
                    f'<text x="{zx}" y="{zy}" fill="{BORDER_LINE}" font-family="monospace" font-size="11" font-weight="bold" text-anchor="middle">{idx + 1}</text>'
                )

        # Bottom architectural title strip
        ty = SHEET_H - 125
        self.elements.append(
            f'<rect x="40" y="{ty}" width="{SHEET_W - 80}" height="85" fill="{BG_PANEL}" stroke="{LINE_PRIMARY}" stroke-width="2.0"/>'
        )
        for div_x in (680, 1380, 1980):
            self.elements.append(
                f'<line x1="{div_x}" y1="{ty}" x2="{div_x}" y2="{ty + 85}" stroke="{BORDER_LINE}" stroke-width="1.4"/>'
            )

        self._raw_text(60, ty + 28, "PROJECT", size=11, color=DIM_COLOR, bold=True)
        self._raw_text(
            60,
            ty + 55,
            "12'-0\" x 16'-0\" STICK-FRAMED GABLE SHED",
            size=20,
            color=LINE_PRIMARY,
            bold=True,
        )
        self._raw_text(60, ty + 74, html.escape(self.subtitle), size=12, color=LINE_SECONDARY)

        self._raw_text(700, ty + 28, "SHEET TITLE", size=11, color=DIM_COLOR, bold=True)
        self._raw_text(
            700, ty + 58, html.escape(self.sheet_title.upper()), size=21, color=LINE_PRIMARY, bold=True
        )

        self._raw_text(1400, ty + 28, "SPECIFICATIONS", size=11, color=DIM_COLOR, bold=True)
        self._raw_text(
            1400,
            ty + 50,
            "FRAMING: 2x4 @ 16\" OC (92-5/8\" PRECUT STUDS)",
            size=13,
            color=LINE_PRIMARY,
        )
        self._raw_text(
            1400,
            ty + 70,
            "ROOF: 6/12 PITCH, 2x6 RAFTERS | CAD: BUILD123D",
            size=13,
            color=LINE_SECONDARY,
        )

        self._raw_text(2070, ty + 26, "SHEET", size=11, color=DIM_COLOR, bold=True, anchor="middle")
        self._raw_text(
            2070, ty + 66, html.escape(self.sheet_code), size=34, color=ACCENT_GOLD, bold=True, anchor="middle"
        )

    def _raw_text(
        self,
        x: float,
        y: float,
        text: str,
        *,
        size: int = 13,
        color: str = LINE_PRIMARY,
        bold: bool = False,
        anchor: str = "start",
        rotate_deg: float = 0.0,
    ) -> None:
        weight = "bold" if bold else "normal"
        transform = f' transform="rotate({rotate_deg:.1f} {x:.1f} {y:.1f})"' if abs(rotate_deg) > 1e-3 else ""
        self.elements.append(
            f'<text x="{x:.1f}" y="{y:.1f}" fill="{color}" font-family="\'DejaVu Sans Mono\', \'Liberation Mono\', monospace" '
            f'font-size="{size}" font-weight="{weight}" text-anchor="{anchor}"{transform}>{text}</text>'
        )

    def view_header(self, x: float, y: float, num: str, title: str, note: str = "") -> None:
        self.elements.append(
            f'<circle cx="{x + 16:.1f}" cy="{y - 6:.1f}" r="15" fill="{BG_PANEL}" stroke="{ACCENT_GOLD}" stroke-width="1.8"/>'
        )
        self._raw_text(x + 16, y - 1, num, size=14, color=ACCENT_GOLD, bold=True, anchor="middle")
        self._raw_text(x + 40, y - 2, html.escape(title.upper()), size=16, color=LINE_PRIMARY, bold=True)
        self.elements.append(
            f'<line x1="{x + 40:.1f}" y1="{y + 6:.1f}" x2="{x + 480:.1f}" y2="{y + 6:.1f}" stroke="{BORDER_LINE}" stroke-width="1.2"/>'
        )
        if note:
            self._raw_text(x + 40, y + 22, html.escape(note), size=12, color=LINE_SECONDARY)

    def project_parts(
        self,
        parts: list[Part],
        viewport_origin: tuple[float, float, float],
        viewport_up: tuple[float, float, float],
        vp: ViewPort2D,
        *,
        stroke_width: float = 1.55,
        color: str = LINE_PRIMARY,
        show_hidden: bool = False,
    ) -> None:
        comp = Compound(children=[copy.copy(p) for p in parts])
        visible, hidden = comp.project_to_viewport(
            viewport_origin=viewport_origin,
            viewport_up=viewport_up,
            look_at=(0.0, 0.0, 0.0),
        )
        if show_hidden:
            for edge in hidden:
                p0 = edge.position_at(0.0)
                p1 = edge.position_at(1.0)
                x0, y0 = vp.map_pt(p0.X, p0.Y)
                x1, y1 = vp.map_pt(p1.X, p1.Y)
                if math.hypot(x1 - x0, y1 - y0) < 0.4:
                    continue
                self.elements.append(
                    f'<line x1="{x0:.2f}" y1="{y0:.2f}" x2="{x1:.2f}" y2="{y1:.2f}" '
                    f'stroke="{LINE_HIDDEN}" stroke-width="0.85" stroke-dasharray="5,4" opacity="0.65"/>'
                )

        for edge in visible:
            p0 = edge.position_at(0.0)
            p1 = edge.position_at(1.0)
            x0, y0 = vp.map_pt(p0.X, p0.Y)
            x1, y1 = vp.map_pt(p1.X, p1.Y)
            if math.hypot(x1 - x0, y1 - y0) < 0.3:
                continue
            self.elements.append(
                f'<line x1="{x0:.2f}" y1="{y0:.2f}" x2="{x1:.2f}" y2="{y1:.2f}" '
                f'stroke="{color}" stroke-width="{stroke_width:.2f}" stroke-linecap="round"/>'
            )

    def _masked_label(
        self,
        sx: float,
        sy: float,
        label: str,
        *,
        size: int = 12,
        color: str = DIM_COLOR,
        rotate_deg: float = 0.0,
    ) -> None:
        pad_w = max(34.0, len(label) * (size * 0.64) + 10.0)
        pad_h = size + 6.0
        transform = f' transform="rotate({rotate_deg:.1f} {sx:.1f} {sy:.1f})"' if abs(rotate_deg) > 1e-3 else ""
        self.elements.append(
            f'<g{transform}>'
            f'<rect x="{sx - pad_w / 2:.1f}" y="{sy - pad_h + 4:.1f}" width="{pad_w:.1f}" height="{pad_h:.1f}" rx="3" fill="{BG_BLUE}" opacity="0.92"/>'
            f'<text x="{sx:.1f}" y="{sy:.1f}" fill="{color}" font-family="\'DejaVu Sans Mono\', \'Liberation Mono\', monospace" '
            f'font-size="{size}" font-weight="bold" text-anchor="middle">{html.escape(label)}</text>'
            f"</g>"
        )

    def dim_h(
        self,
        vp: ViewPort2D,
        u0: float,
        u1: float,
        v_ref: float,
        v_dim: float,
        label: str | None = None,
    ) -> None:
        if abs(u1 - u0) < 0.25:
            return
        if u0 > u1:
            u0, u1 = u1, u0
        text = label if label is not None else fmt_feet_inches(u1 - u0)
        x0, y_dim = vp.map_pt(u0, v_dim)
        x1, _ = vp.map_pt(u1, v_dim)
        _, y_ref = vp.map_pt(u0, v_ref)

        sign = 1.0 if y_dim > y_ref else -1.0
        y_ext_start = y_ref + sign * 6.0
        y_ext_end = y_dim + sign * 7.0

        # Extension lines
        for x in (x0, x1):
            self.elements.append(
                f'<line x1="{x:.1f}" y1="{y_ext_start:.1f}" x2="{x:.1f}" y2="{y_ext_end:.1f}" stroke="{DIM_COLOR}" stroke-width="0.95" opacity="0.85"/>'
            )
        # Dimension line
        self.elements.append(
            f'<line x1="{x0:.1f}" y1="{y_dim:.1f}" x2="{x1:.1f}" y2="{y_dim:.1f}" stroke="{DIM_COLOR}" stroke-width="1.2"/>'
        )
        # 45-degree architectural ticks
        t = 5.0
        for x in (x0, x1):
            self.elements.append(
                f'<line x1="{x - t:.1f}" y1="{y_dim + t:.1f}" x2="{x + t:.1f}" y2="{y_dim - t:.1f}" stroke="{ACCENT_GOLD}" stroke-width="1.8"/>'
            )
        self._masked_label(0.5 * (x0 + x1), y_dim + 4.0, text, size=12)

    def dim_v(
        self,
        vp: ViewPort2D,
        v0: float,
        v1: float,
        u_ref: float,
        u_dim: float,
        label: str | None = None,
    ) -> None:
        if abs(v1 - v0) < 0.25:
            return
        if v0 > v1:
            v0, v1 = v1, v0
        text = label if label is not None else fmt_feet_inches(v1 - v0)
        x_dim, y0 = vp.map_pt(u_dim, v0)
        _, y1 = vp.map_pt(u_dim, v1)
        x_ref, _ = vp.map_pt(u_ref, v0)

        sign = 1.0 if x_dim > x_ref else -1.0
        x_ext_start = x_ref + sign * 6.0
        x_ext_end = x_dim + sign * 7.0

        for y in (y0, y1):
            self.elements.append(
                f'<line x1="{x_ext_start:.1f}" y1="{y:.1f}" x2="{x_ext_end:.1f}" y2="{y:.1f}" stroke="{DIM_COLOR}" stroke-width="0.95" opacity="0.85"/>'
            )
        self.elements.append(
            f'<line x1="{x_dim:.1f}" y1="{y0:.1f}" x2="{x_dim:.1f}" y2="{y1:.1f}" stroke="{DIM_COLOR}" stroke-width="1.2"/>'
        )
        t = 5.0
        for y in (y0, y1):
            self.elements.append(
                f'<line x1="{x_dim - t:.1f}" y1="{y + t:.1f}" x2="{x_dim + t:.1f}" y2="{y - t:.1f}" stroke="{ACCENT_GOLD}" stroke-width="1.8"/>'
            )
        self._masked_label(x_dim, 0.5 * (y0 + y1) + 4.0, text, size=12, rotate_deg=-90.0)

    def callout(
        self,
        vp: ViewPort2D,
        u_pt: float,
        v_pt: float,
        dx_px: float,
        dy_px: float,
        text: str,
    ) -> None:
        tx, ty = vp.map_pt(u_pt, v_pt)
        kx = tx + dx_px
        ky = ty + dy_px
        shoulder = 18.0 if dx_px >= 0 else -18.0
        anchor = "start" if dx_px >= 0 else "end"
        tx_text = kx + shoulder + (5.0 if dx_px >= 0 else -5.0)
        self.elements.append(f'<circle cx="{tx:.1f}" cy="{ty:.1f}" r="3.2" fill="{ACCENT_GOLD}"/>')
        self.elements.append(
            f'<polyline points="{tx:.1f},{ty:.1f} {kx:.1f},{ky:.1f} {kx + shoulder:.1f},{ky:.1f}" '
            f'fill="none" stroke="{ACCENT_GOLD}" stroke-width="1.2"/>'
        )
        pad_w = len(text) * 7.4 + 8.0
        rx = tx_text - 4.0 if dx_px >= 0 else tx_text - pad_w + 4.0
        self.elements.append(
            f'<rect x="{rx:.1f}" y="{ky - 11:.1f}" width="{pad_w:.1f}" height="18" rx="3" fill="{BG_BLUE}" opacity="0.88"/>'
        )
        self._raw_text(tx_text, ky + 4, html.escape(text), size=12, color=ACCENT_GOLD, bold=True, anchor=anchor)

    def slope_symbol(self, vp: ViewPort2D, u_base: float, v_base: float, rise: float) -> None:
        run_in = 18.0
        rise_in = run_in * (rise / 12.0)
        x0, y0 = vp.map_pt(u_base, v_base)
        x1, y1 = vp.map_pt(u_base + run_in, v_base)
        x2, y2 = vp.map_pt(u_base + run_in, v_base + rise_in)
        self.elements.append(
            f'<polygon points="{x0:.1f},{y0:.1f} {x1:.1f},{y1:.1f} {x2:.1f},{y2:.1f}" '
            f'fill="{BG_PANEL}" stroke="{ACCENT_GOLD}" stroke-width="1.5"/>'
        )
        self._raw_text(0.5 * (x0 + x1), y0 + 14, "12", size=11, color=ACCENT_GOLD, bold=True, anchor="middle")
        self._raw_text(x1 + 8, 0.5 * (y1 + y2) + 4, f"{rise:g}", size=11, color=ACCENT_GOLD, bold=True)

    def notes_box(self, x: float, y: float, w: float, title: str, bullets: list[str]) -> None:
        h = 44 + 22 * len(bullets)
        self.elements.append(
            f'<rect x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h:.1f}" fill="{BG_PANEL}" stroke="{BORDER_LINE}" stroke-width="1.3"/>'
        )
        self._raw_text(x + 16, y + 25, html.escape(title.upper()), size=14, color=ACCENT_GOLD, bold=True)
        for i, line in enumerate(bullets):
            self._raw_text(x + 18, y + 50 + i * 22, f"- {html.escape(line)}", size=12, color=LINE_PRIMARY)

    def write(self, path: Path) -> Path:
        path.parent.mkdir(parents=True, exist_ok=True)
        svg = (
            f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {SHEET_W} {SHEET_H}" '
            f'width="{SHEET_W}" height="{SHEET_H}">\n'
            + "\n".join(self.elements)
            + "\n</svg>\n"
        )
        path.write_text(svg, encoding="utf-8")
        return path


def _sheet_a1_exterior(model: ShedModel, out_dir: Path) -> Path:
    cfg = model.config
    roof = model.walls.roof_metrics
    z_sub = model.floor.z_subfloor_top
    z_wall = model.walls.z_wall_top
    z_peak = roof.z_ridge_top

    sheet = BlueprintSheet(
        "A-1",
        "Exterior Orthographic Elevations & Roof Plan",
        f"Boxed PT {cfg.floor_joist_size} Floor | Custom Double Doors + Symmetrical Windows",
    )

    # Use exterior shell parts (siding, trim, doors, roof deck, threshold rim/subfloor, barge rafters)
    # so hidden-line projection skips 180+ enclosed interior studs/joists and runs in ~50ms
    barge_rafters = [p for p in model.roof.framing if "barge" in p.label.lower()]
    ext_shell = [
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
    x_min = -cfg.gable_overhang_in - 1.0
    x_max = cfg.width_in + cfg.gable_overhang_in + 1.0
    y_min = -cfg.eave_overhang_in - 1.0
    y_max = cfg.depth_in + cfg.eave_overhang_in + 1.0

    # Shared orthographic scale across Roof Plan, Front Elevation, and Right Side Elevation!
    ortho_scale = 2.95

    # 1. Roof Plan (Top-Left, aligned above Front Elevation)
    sheet.view_header(75, 80, "1", "Roof & Overhang Plan (Top View)", "Hidden dashed lines show 16'-0\" x 12'-0\" wall footprint")
    vp_plan = ViewPort2D.fit(x_min, y_min, x_max, y_max, 170, 155, 760, 480, fixed_scale=ortho_scale)
    plan_parts = [*model.roof.sheathing, *model.roof.trim, *model.floor.framing[:4]]
    sheet.project_parts(plan_parts, (0, 0, 600), (0, 1, 0), vp_plan, show_hidden=True)
    sheet.dim_h(vp_plan, -cfg.gable_overhang_in, cfg.width_in + cfg.gable_overhang_in, y_max, y_max + 12.0,
                f"{fmt_feet_inches(cfg.width_in + 2 * cfg.gable_overhang_in)} OVERALL RIDGE")
    sheet.dim_v(vp_plan, -cfg.eave_overhang_in, cfg.depth_in + cfg.eave_overhang_in, x_min, x_min - 15.0,
                f"{fmt_feet_inches(cfg.depth_in + 2 * cfg.eave_overhang_in)} EAVE TO EAVE")

    # 2. Front Elevation (Bottom-Left, aligned directly below Roof Plan)
    sheet.view_header(75, 695, "2", "Front Elevation (16'-0\" Eave Wall)", "Custom double doors flanked by symmetrical windows")
    vp_front = ViewPort2D.fit(x_min, 0.0, x_max, z_peak, 170, 765, 760, 460, fixed_scale=ortho_scale)
    sheet.project_parts(ext_shell, (0, -600, 0), (0, 0, 1), vp_front)

    door_op = next(op for op in model.walls.front_openings if op.kind == "door")
    win_ops = [op for op in model.walls.front_openings if op.kind == "window"]
    sheet.dim_h(vp_front, 0.0, cfg.width_in, 0.0, -22.0, f"{fmt_feet_inches(cfg.width_in)} BUILDING WIDTH")
    sheet.dim_h(vp_front, door_op.u0, door_op.u1, 0.0, -11.0, f"{fmt_feet_inches(door_op.ro_width)} DOOR RO")
    if len(win_ops) >= 2:
        sheet.dim_h(vp_front, win_ops[0].u0, win_ops[0].u1, 0.0, -11.0, f'{fmt_fraction_in(win_ops[0].ro_width)} RO')
        sheet.dim_h(vp_front, win_ops[1].u0, win_ops[1].u1, 0.0, -11.0, f'{fmt_fraction_in(win_ops[1].ro_width)} RO')
    sheet.dim_v(vp_front, 0.0, z_sub, 0.0, x_min - 10.0, f"{fmt_fraction_in(z_sub)} DECK")
    sheet.dim_v(vp_front, 0.0, z_wall, 0.0, x_min - 23.0, f"{fmt_feet_inches(z_wall)} PLATE")

    # 3. Right Side Gable Elevation (Bottom-Right, aligned horizontally with Front Elevation!)
    sheet.view_header(1160, 695, "3", "Right Side Elevation (12'-0\" Gable Wall)", "6/12 gable pitch, 8\" overhangs & 12\"x12\" louver vent")
    vp_side = ViewPort2D.fit(y_min, 0.0, y_max, z_peak, 1230, 765, 680, 460, fixed_scale=ortho_scale)
    sheet.project_parts(ext_shell, (600, 0, 0), (0, 0, 1), vp_side)
    sheet.dim_h(vp_side, 0.0, cfg.depth_in, 0.0, -11.0, f"{fmt_feet_inches(cfg.depth_in)} WALL DEPTH")
    sheet.dim_h(vp_side, -cfg.eave_overhang_in, cfg.depth_in + cfg.eave_overhang_in, 0.0, -22.0,
                f"{fmt_feet_inches(cfg.depth_in + 2 * cfg.eave_overhang_in)} OVERALL EAVES")
    sheet.dim_v(vp_side, 0.0, z_peak, y_max, y_max + 15.0, f"{fmt_feet_inches(z_peak)} RIDGE PEAK")
    sheet.slope_symbol(vp_side, 16.0, roof.z_rafter_top(34.0) + 5.0, cfg.roof_pitch_rise)
    if cfg.include_gable_vents:
        sheet.callout(vp_side, cfg.depth_in / 2.0, z_peak - 24.0, 95, -35, '12"x12" GABLE VENT')

    # 4. Isometric 3D View + Schedule (Top-Right)
    sheet.view_header(1200, 85, "4", "3D Isometric Reference & Schedule")
    comp_iso = Compound(children=[copy.copy(p) for p in ext_shell])
    vis_iso, _ = comp_iso.project_to_viewport((320, -380, 230), (0, 0, 1), (0, 0, 0))
    bb_iso = Compound(vis_iso).bounding_box()
    sheet.project_parts(ext_shell, (320, -380, 230), (0, 0, 1), ViewPort2D.fit(
        bb_iso.min.X - 8, bb_iso.min.Y - 8, bb_iso.max.X + 8, bb_iso.max.Y + 8, 1185, 130, 500, 490
    ), stroke_width=1.2)

    sheet.notes_box(
        1695,
        155,
        445,
        "Key Schedule",
        [
            f"Footprint: {fmt_feet_inches(cfg.width_in)} x {fmt_feet_inches(cfg.depth_in)}",
            f"Floor: Boxed PT {cfg.floor_joist_size} @ 16\" OC",
            f"Subfloor: {fmt_fraction_in(cfg.subfloor_thickness_in)} T&G Plywood",
            f"Studs: {cfg.wall_stud_size} @ 16\" OC (92-5/8\")",
            f"Door RO: {fmt_fraction_in(cfg.door_ro_width_in)} x {fmt_fraction_in(cfg.door_ro_height_in)}",
            f"Window ROs: (2) {fmt_fraction_in(cfg.window_ro_width_in)} x {fmt_fraction_in(cfg.window_ro_height_in)}",
            f"Headers: 2-ply {cfg.door_header_size} + 1/2\" spacer",
            f"Rafters: {cfg.rafter_size} @ 16\" OC ({cfg.roof_pitch_rise:g}/12)",
            "Siding: 19/32\" T1-11 + 1x4 Trim",
        ],
    )

    return sheet.write(out_dir / "sheet_A1_elevations_and_plan.svg")


def _sheet_s1_front_back_walls(model: ShedModel, out_dir: Path) -> Path:
    cfg = model.config
    z_sub = model.floor.z_subfloor_top
    z_wall = model.walls.z_wall_top
    stud_t, stud_w = lumber_dims(cfg.wall_stud_size)
    _, hdr_h = lumber_dims(cfg.door_header_size)

    sheet = BlueprintSheet(
        "S-1",
        "Front & Back Wall Stick-Framing Elevations",
        "Isolated Wall Framing Views — 16\" OC Stud Layout Aligned to 4'x8' Sheet Seams",
    )

    scale = 4.25

    # 1. Isolated Front Wall Framing (Top Half)
    sheet.view_header(
        75,
        80,
        "1",
        "Front Wall Framing Elevation (16'-0\" — Isolated)",
        "2-ply 2x6 headers on jack/king studs; bottom plate cut out at 64\" doorway",
    )
    vp_front = ViewPort2D.fit(0.0, z_sub, cfg.width_in, z_wall, 165, 195, 920, 425, fixed_scale=scale)
    sheet.project_parts(model.walls.front_framing, (0, -500, 0), (0, 0, 1), vp_front, stroke_width=1.6)

    door_op = next(op for op in model.walls.front_openings if op.kind == "door")
    win_ops = [op for op in model.walls.front_openings if op.kind == "window"]
    z_ro_top = z_sub + door_op.head_height_above_subfloor

    sheet.dim_h(vp_front, 0.0, door_op.u0, z_sub, z_sub - 9.0, f"{fmt_feet_inches(door_op.u0)} PLATE")
    sheet.dim_h(vp_front, door_op.u0, door_op.u1, z_sub, z_sub - 9.0, f"{fmt_feet_inches(door_op.ro_width)} DOOR RO")
    sheet.dim_h(vp_front, door_op.u1, cfg.width_in, z_sub, z_sub - 9.0, f"{fmt_feet_inches(cfg.width_in - door_op.u1)} PLATE")
    sheet.dim_h(vp_front, 0.0, cfg.width_in, z_sub, z_sub - 18.0, f"{fmt_feet_inches(cfg.width_in)} OVERALL WALL")
    sheet.dim_h(vp_front, stud_w, cfg.width_in - stud_w, z_wall, z_wall + 8.5,
                f"{fmt_feet_inches(cfg.width_in - 2 * stud_w)} UPPER TIE PLATE (LAPPED BY SIDE WALLS)")

    if len(win_ops) >= 2:
        w_left, w_right = win_ops[0], win_ops[1]
        z_w_bot = z_sub + w_left.head_height_above_subfloor - w_left.ro_height
        sheet.dim_h(vp_front, 0.0, w_left.u_center, z_wall, z_wall + 17.5, f'{fmt_fraction_in(w_left.u_center)} CL')
        sheet.dim_h(vp_front, w_right.u_center, cfg.width_in, z_wall, z_wall + 17.5,
                    f'{fmt_fraction_in(cfg.width_in - w_right.u_center)} CL')
        sheet.dim_v(vp_front, z_w_bot, z_sub + w_left.head_height_above_subfloor, 0.0, -11.0,
                    f'{fmt_fraction_in(w_left.ro_height)} WIN RO')

    sheet.dim_v(vp_front, z_sub, z_ro_top, cfg.width_in, cfg.width_in + 11.0,
                f'{fmt_fraction_in(door_op.ro_height)} DOOR RO')
    sheet.dim_v(vp_front, z_sub, z_wall, cfg.width_in, cfg.width_in + 23.0,
                f"{fmt_feet_inches(z_wall - z_sub)} WALL HT")

    sheet.notes_box(
        1250,
        185,
        850,
        "Front Wall Framing Schedule & Rough Openings",
        [
            f'Wall Height: {fmt_feet_inches(z_wall - z_sub)} (1-1/2" bottom plate + 92-5/8" precut studs + double top plate).',
            f'Double Door RO: {fmt_fraction_in(door_op.ro_width)} x {fmt_fraction_in(door_op.ro_height)} centered @ X = 8\'-0".',
            f'Door Header: (2) {cfg.door_header_size} x {fmt_fraction_in(door_op.ro_width + 3.0)} w/ 1/2" plywood spacer on 76-1/2" jack studs.',
            f'Window ROs: (2) {fmt_fraction_in(cfg.window_ro_width_in)} x {fmt_fraction_in(cfg.window_ro_height_in)} centered in left & right bays.',
            f'Window Headers: (2) {cfg.window_header_size} x {fmt_fraction_in(cfg.window_ro_width_in + 3.0)} aligned w/ door header @ 78" AFF.',
            'Corners: 3-stud California corners provide full interior & exterior nailing backing.',
            'Top Plates: 185" upper tie plate leaves 3-1/2" lap pockets for left & right gable walls.',
        ],
    )

    # 2. Isolated Back Wall Framing (Bottom Half)
    sheet.view_header(
        75,
        735,
        "2",
        "Back Wall Framing Elevation (16'-0\" — Isolated)",
        "16\" OC precut 92-5/8\" studs + 3-stud California corners; 48\"/96\"/144\" panel breaks hit stud centers",
    )
    vp_back = ViewPort2D.fit(0.0, z_sub, cfg.width_in, z_wall, 165, 815, 920, 425, fixed_scale=scale)
    sheet.project_parts(model.walls.back_framing, (0, -500, 0), (0, 0, 1), vp_back, stroke_width=1.6)

    for seam_x in (48.0, 96.0, 144.0):
        sheet.dim_h(vp_back, seam_x - 48.0, seam_x, z_sub, z_sub - 9.0, "4'-0\"")
    sheet.dim_h(vp_back, 144.0, cfg.width_in, z_sub, z_sub - 9.0, "4'-0\"")
    sheet.dim_h(vp_back, 0.0, cfg.width_in, z_sub, z_sub - 18.0, f"{fmt_feet_inches(cfg.width_in)} CONTINUOUS PLATES")
    sheet.dim_v(vp_back, z_sub + stud_t, z_wall - 2 * stud_t, 0.0, -11.0, '92-5/8" PRECUT STUD')
    sheet.callout(vp_back, 3.0, z_sub + 48.0, 45, -30, "3-STUD CALIFORNIA CORNER")

    sheet.notes_box(
        1250,
        825,
        850,
        "Back Wall & Layout Notes",
        [
            "Measure 16\" OC layout centers from X = 0\" (outer left edge) so 4'x8' T1-11 sheets land dead-center.",
            "Common Studs: (11) 92-5/8\" precuts @ X = 16\", 32\", 48\", 64\", 80\", 96\", 112\", 128\", 144\", 160\", 176\".",
            "Corner Assemblies: (2) end studs + (2) flat-turned nailer studs (4 precuts total).",
            "Square wall frame diagonally (20'-0\" corner-to-corner on 12'x16' footprint) before sheathing.",
        ],
    )

    return sheet.write(out_dir / "sheet_S1_front_back_wall_framing.svg")


def _sheet_s2_gable_and_section(model: ShedModel, out_dir: Path) -> Path:
    cfg = model.config
    roof = model.walls.roof_metrics
    z_sub = model.floor.z_subfloor_top
    z_wall = model.walls.z_wall_top
    z_peak = roof.z_ridge_top
    stud_t, stud_w = lumber_dims(cfg.wall_stud_size)

    sheet = BlueprintSheet(
        "S-2",
        "Gable End Wall Framing & Typical Roof Cross-Section",
        "Side Wall Framing (11'-5\" Framed + Lapped 12'-0\" Tie Plate) & 6/12 Birdsmouth Rafter Detail",
    )

    scale = 5.45
    y_min = -cfg.eave_overhang_in - 1.0
    y_max = cfg.depth_in + cfg.eave_overhang_in + 1.0

    # 1. Isolated Gable Wall Framing (Left Half)
    sheet.view_header(
        75,
        85,
        "1",
        "Side Gable Wall Framing (12'-0\" — Isolated)",
        "11'-5\" lower wall fits between front/back walls; 12'-0\" upper plate ties corners",
    )
    vp_gable = ViewPort2D.fit(0.0, z_sub, cfg.depth_in, z_peak, 130, 185, 840, 960, fixed_scale=scale)
    # Include end common rafter pair above the gable studs so bevel fit is crystal clear
    end_rafters = [p for p in model.roof.framing if p.bounding_box().max.X <= 2.0 and "Common rafter" in p.label]
    gable_parts = [*model.walls.left_framing, *end_rafters]
    sheet.project_parts(gable_parts, (500, 0, 0), (0, 0, 1), vp_gable, stroke_width=1.6)

    sheet.dim_h(vp_gable, stud_w, cfg.depth_in - stud_w, z_sub, z_sub - 9.0,
                f"{fmt_feet_inches(cfg.depth_in - 2 * stud_w)} SIDE WALL PLATES")
    sheet.dim_h(vp_gable, 0.0, cfg.depth_in, z_sub, z_sub - 17.5,
                f"{fmt_feet_inches(cfg.depth_in)} UPPER TIE PLATE (LAPS FRONT & BACK)")
    sheet.dim_v(vp_gable, z_sub, z_wall, 0.0, -10.0, f"{fmt_feet_inches(z_wall - z_sub)} WALL")
    sheet.dim_v(vp_gable, z_wall, roof.z_rafter_bottom(cfg.depth_in / 2.0), cfg.depth_in, cfg.depth_in + 10.0,
                f'{fmt_fraction_in(roof.z_rafter_bottom(cfg.depth_in / 2.0) - z_wall)} GABLE STUD PEAK')
    if cfg.include_gable_vents:
        z_v_top = roof.z_rafter_bottom(cfg.depth_in / 2.0) - cfg.gable_vent_peak_drop_in
        sheet.callout(
            vp_gable,
            cfg.depth_in / 2.0,
            z_v_top - cfg.gable_vent_ro_height_in / 2.0,
            85,
            35,
            f'{cfg.gable_vent_ro_width_in:g}"x{cfg.gable_vent_ro_height_in:g}" VENT RO',
        )

    # 2. Typical Interior Framing Cross-Section (Right Half)
    sheet.view_header(
        1085,
        85,
        "2",
        "Typical Interior Section (Rafter, Collar Tie & Floor)",
        "2x6 rafters w/ 3-1/2\" birdsmouth seat cut, 2x4 collar tie @ 32\" OC & boxed PT floor",
    )
    vp_sec = ViewPort2D.fit(y_min, 0.0, y_max, z_peak, 1085, 185, 875, 960, fixed_scale=scale)

    # Slice clean interior cross-section components
    rim_and_joist = [
        p for p in model.floor.framing
        if "rim joist" in p.label.lower() and "End" not in p.label
    ] + [p for p in model.floor.framing if "Floor joist" in p.label][:1]
    front_slice = [
        p for p in model.walls.front_framing
        if ("plate" in p.label.lower() or p.bounding_box().min.X < 1.0)
    ]
    back_slice = [
        p for p in model.walls.back_framing
        if ("plate" in p.label.lower() or p.bounding_box().min.X < 1.0)
    ]
    # Interior rafter pair at X ~ 32" (idx=2) + its beveled collar tie + ridge board
    roof_slice = [
        p for p in model.roof.framing
        if "Ridge" in p.label or (30.0 <= p.bounding_box().min.X <= 35.0)
    ]
    fascia_slice = [p for p in model.roof.trim if "eave fascia" in p.label.lower()][:2]
    subfloor_slice = model.floor.sheathing[:1] + model.floor.sheathing[-1:]

    section_parts = [*rim_and_joist, *subfloor_slice, *front_slice, *back_slice, *roof_slice, *fascia_slice]
    sheet.project_parts(section_parts, (500, 0, 0), (0, 0, 1), vp_sec, stroke_width=1.65)

    sheet.dim_h(vp_sec, 0.0, cfg.depth_in, 0.0, -9.0, f"{fmt_feet_inches(cfg.depth_in)} EXTERIOR FRAMING SPAN")
    sheet.dim_h(vp_sec, -cfg.eave_overhang_in, cfg.depth_in + cfg.eave_overhang_in, 0.0, -18.0,
                f"{fmt_feet_inches(cfg.depth_in + 2 * cfg.eave_overhang_in)} TOTAL EAVE WIDTH")
    sheet.dim_v(vp_sec, 0.0, z_sub, y_max, y_max + 8.0, f'{fmt_fraction_in(z_sub)} FLOOR')
    sheet.dim_v(vp_sec, 0.0, z_wall, y_max, y_max + 17.5, f"{fmt_feet_inches(z_wall)} TOP PLATE")
    sheet.dim_v(vp_sec, 0.0, z_peak, y_max, y_max + 27.5, f"{fmt_feet_inches(z_peak)} RIDGE")
    sheet.slope_symbol(vp_sec, 14.0, roof.z_rafter_top(32.0) + 4.0, cfg.roof_pitch_rise)

    z_tie_bot = z_wall + 0.60 * (roof.z_rafter_bottom(cfg.depth_in / 2.0) - z_wall)
    sheet.callout(vp_sec, cfg.depth_in / 2.0, z_tie_bot + 1.75, 60, 42, "2x4 COLLAR TIE (54-13/16\")")
    sheet.callout(vp_sec, 1.75, z_wall, 65, -25, '3-1/2" BIRDSMOUTH SEAT + H2.5A TIE')
    sheet.callout(vp_sec, cfg.depth_in / 2.0, z_peak - 3.5, 55, -28, f"{cfg.ridge_board_size} RIDGE BOARD")

    return sheet.write(out_dir / "sheet_S2_gable_and_roof_section.svg")


def _sheet_s3_floor_and_doors(model: ShedModel, out_dir: Path) -> Path:
    cfg = model.config
    z_sub = model.floor.z_subfloor_top
    joist_t, _ = lumber_dims(cfg.floor_joist_size)

    sheet = BlueprintSheet(
        "S-3",
        f"Boxed PT {cfg.floor_joist_size} Floor Plan & Custom Double-Door Details",
        "Perimeter-Boxed Joist Platform (16\" OC) & Anti-Sag Custom Shed Doors",
    )

    # 1. Floor Framing Plan (Left Half — Top View)
    sheet.view_header(
        75,
        85,
        "1",
        f"Floor Framing Plan (PT {cfg.floor_joist_size} @ 16\" OC — Boxed All 4 Sides)",
        "13 cross joists @ 11'-9\" between two 16'-0\" band joists + staggered mid-span blocking",
    )
    vp_floor = ViewPort2D.fit(0.0, 0.0, cfg.width_in, cfg.depth_in, 125, 195, 920, 920, fixed_scale=4.5)
    sheet.project_parts(model.floor.framing, (0, 0, 500), (0, 1, 0), vp_floor, stroke_width=1.6)

    sheet.dim_h(vp_floor, 0.0, 48.0, 0.0, -9.0, "4'-0\" (SUBFLOOR SEAM)")
    sheet.dim_h(vp_floor, 48.0, 96.0, 0.0, -9.0, "4'-0\" (SUBFLOOR SEAM)")
    sheet.dim_h(vp_floor, 96.0, 144.0, 0.0, -9.0, "4'-0\" (SUBFLOOR SEAM)")
    sheet.dim_h(vp_floor, 144.0, cfg.width_in, 0.0, -9.0, "4'-0\"")
    sheet.dim_h(vp_floor, 0.0, cfg.width_in, 0.0, -18.0, f"{fmt_feet_inches(cfg.width_in)} FRONT & BACK PT {cfg.floor_joist_size} RIM JOISTS")
    sheet.dim_v(vp_floor, joist_t, cfg.depth_in - joist_t, 0.0, -10.5,
                f"{fmt_feet_inches(cfg.depth_in - 2 * joist_t)} JOIST CUT")
    sheet.dim_v(vp_floor, 0.0, cfg.depth_in, 0.0, -21.0, f"{fmt_feet_inches(cfg.depth_in)} BOXED DEPTH")
    sheet.callout(vp_floor, 88.0, cfg.depth_in / 2.0, 45, -85, "STAGGERED MID-SPAN BLOCKING")

    # 2. Custom Double Doors — Interior 2x4 Frame vs Exterior Trimmed Face (Right Half)
    door_op = next(op for op in model.walls.front_openings if op.kind == "door")
    leaf_w = (door_op.ro_width - 0.5) / 2.0
    leaf_h = door_op.ro_height - 0.5

    sheet.view_header(
        1135,
        85,
        "2",
        "Custom Double Doors — 2x4 Frame (Left) & Exterior Trim (Right)",
        f'Two {fmt_fraction_in(leaf_w)} x {fmt_fraction_in(leaf_h)} leaves; compression diagonal braces prevent sag',
    )

    door_scale = 6.0
    # Interior 2x4 structural frame (viewed from front/inside)
    vp_d_frame = ViewPort2D.fit(
        door_op.u0, z_sub, door_op.u1, z_sub + door_op.ro_height, 1145, 225, 450, 620, fixed_scale=door_scale
    )
    sheet.project_parts(model.doors.framing, (0, -500, 0), (0, 0, 1), vp_d_frame, stroke_width=1.65)
    sheet.dim_h(vp_d_frame, door_op.u0 + 0.125, door_op.u0 + 0.125 + leaf_w, z_sub, z_sub - 7.5,
                f'{fmt_fraction_in(leaf_w)} LEAF')
    sheet.dim_h(vp_d_frame, door_op.u0, door_op.u1, z_sub, z_sub - 15.0,
                f'{fmt_fraction_in(door_op.ro_width)} RO WIDTH')
    sheet.dim_v(vp_d_frame, z_sub + 0.25, z_sub + 0.25 + leaf_h, door_op.u0, door_op.u0 - 8.5,
                f'{fmt_fraction_in(leaf_h)} LEAF HT')
    sheet.callout(vp_d_frame, door_op.u1 - 14.0, z_sub + 56.0, 28, -95, "2x4 COMPRESSION BRACE")

    # Exterior T1-11 + 1x4 face trim + doorway casing
    vp_d_ext = ViewPort2D.fit(
        door_op.u0 - 3.5, z_sub, door_op.u1 + 3.5, z_sub + door_op.ro_height + 3.5,
        1645, 215, 480, 640, fixed_scale=door_scale,
    )
    sheet.project_parts([*model.doors.panels, *model.doors.trim], (0, -500, 0), (0, 0, 1), vp_d_ext, stroke_width=1.65)
    sheet.dim_h(vp_d_ext, door_op.u0 - 3.5, door_op.u1 + 3.5, z_sub, z_sub - 7.5,
                f'{fmt_fraction_in(door_op.ro_width + 7.0)} CASING OUT-TO-OUT')
    sheet.callout(vp_d_ext, door_op.u_center, z_sub + 48.0, 35, 80, "1x4 CENTER ASTRAGAL STOP")

    sheet.notes_box(
        1145,
        960,
        980,
        "Custom Double-Door Build Notes",
        [
            f'Cut two T1-11 skins to {fmt_fraction_in(leaf_w)} x {fmt_fraction_in(leaf_h)} (can reuse front wall doorway cutouts).',
            f'Glue & screw flat 2x4 stiles ({fmt_fraction_in(leaf_h)}) and 3 rails ({fmt_fraction_in(leaf_w - 7.0)}) to back of skins.',
            "Miter 2x4 diagonal braces from bottom-hinge corner UP toward latch stile (compression).",
            "Fasten 1x4 exterior trim + center astragal overlap on active right leaf; hang w/ (6) 6\" T-hinges.",
        ],
    )

    return sheet.write(out_dir / "sheet_S3_floor_and_doors_framing.svg")


def export_blueprint_sheets(model: ShedModel, out_dir: Path) -> dict[str, Path]:
    """Generate the 4-sheet architectural & structural blueprint set (SVG)."""
    bp_dir = out_dir / "blueprints"
    bp_dir.mkdir(parents=True, exist_ok=True)
    return {
        "blueprint_A1": _sheet_a1_exterior(model, bp_dir),
        "blueprint_S1": _sheet_s1_front_back_walls(model, bp_dir),
        "blueprint_S2": _sheet_s2_gable_and_section(model, bp_dir),
        "blueprint_S3": _sheet_s3_floor_and_doors(model, bp_dir),
    }
