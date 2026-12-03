"""Kerf-aware 1D lumber stock optimizer, shopping list, and cut-list formatter."""

from __future__ import annotations

import csv
import math
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path

from .config import ShedConfig
from .lumber import BomCollector, LumberCut, fmt_feet_inches, fmt_fraction_in

STANDARD_STOCK_LENGTHS_IN: tuple[float, ...] = (96.0, 120.0, 144.0, 192.0)  # 8', 10', 12', 16'
PRECUT_STUD_IN: float = 92.625
SAW_KERF_IN: float = 0.125


@dataclass(frozen=True)
class PackedStockBoard:
    spec_label: str
    nominal: str
    treated: bool
    stock_length_in: float
    is_precut_stud: bool
    cuts_in: tuple[float, ...]

    @property
    def used_in(self) -> float:
        if not self.cuts_in:
            return 0.0
        return sum(self.cuts_in) + SAW_KERF_IN * max(0, len(self.cuts_in) - 1)

    @property
    def waste_in(self) -> float:
        return max(0.0, self.stock_length_in - self.used_in)


def _board_feet(nominal: str, length_in: float) -> float:
    parts = nominal.lower().split("x")
    thick_nom, width_nom = float(parts[0]), float(parts[1])
    return (thick_nom * width_nom * length_in) / 144.0


def optimize_lumber_stock(bom: BomCollector) -> list[PackedStockBoard]:
    """Pack all lumber cuts into precut 92-5/8" studs and 8'/10'/12'/16' stock."""
    grouped: dict[tuple[str, str, bool], list[float]] = defaultdict(list)
    for cut in bom.lumber_cuts:
        grouped[(cut.spec_label, cut.nominal, cut.treated)].append(cut.length_in)

    packed_boards: list[PackedStockBoard] = []

    for (spec_label, nominal, treated), lengths in sorted(grouped.items()):
        remaining: list[float] = []
        # Pull out exact 92-5/8" untreated 2x4 precut studs first
        for length in lengths:
            if not treated and nominal == "2x4" and abs(length - PRECUT_STUD_IN) < 0.05:
                packed_boards.append(
                    PackedStockBoard(
                        spec_label=spec_label,
                        nominal=nominal,
                        treated=treated,
                        stock_length_in=PRECUT_STUD_IN,
                        is_precut_stud=True,
                        cuts_in=(length,),
                    )
                )
            else:
                remaining.append(length)

        remaining.sort(reverse=True)
        while remaining:
            longest = remaining[0]
            candidates = [s for s in STANDARD_STOCK_LENGTHS_IN if s >= longest - 1e-6]
            if not candidates:
                # Fallback if user configured an extra-long single member > 16'
                custom_len = math.ceil(longest / 24.0) * 24.0
                candidates = [custom_len]

            best_stock = candidates[0]
            best_indices: list[int] = [0]
            best_score = -1.0

            for stock_len in candidates:
                chosen_idx = [0]
                used = longest
                for i in range(1, len(remaining)):
                    needed = remaining[i] + SAW_KERF_IN
                    if used + needed <= stock_len + 1e-6:
                        chosen_idx.append(i)
                        used += needed
                utilization = sum(remaining[i] for i in chosen_idx) / stock_len
                # Slight preference for shorter, easier-to-handle stock when utilization ties
                handling_bonus = 0.004 * (1.0 - stock_len / 192.0)
                score = utilization + handling_bonus
                if score > best_score:
                    best_score = score
                    best_stock = stock_len
                    best_indices = chosen_idx

            cuts_taken = tuple(remaining[i] for i in best_indices)
            for idx in reversed(best_indices):
                remaining.pop(idx)

            packed_boards.append(
                PackedStockBoard(
                    spec_label=spec_label,
                    nominal=nominal,
                    treated=treated,
                    stock_length_in=best_stock,
                    is_precut_stud=False,
                    cuts_in=cuts_taken,
                )
            )

    return packed_boards


def add_standard_fasteners(cfg: ShedConfig, bom: BomCollector) -> None:
    """Append structural fasteners and hurricane ties to a copy/collector if not yet added."""
    rafter_pairs = round(cfg.width_in / cfg.rafter_spacing_in) + 1
    bom.add_hardware(
        assembly="Fasteners & Connectors",
        name="Simpson H2.5A hurricane / rafter ties (1 per common rafter end)",
        qty=2 * rafter_pairs,
    )
    bom.add_hardware(
        assembly="Fasteners & Connectors",
        name='3-1/4" Hot-dipped galvanized framing nails (or #9x3" structural screws)',
        qty=15,
        unit="lbs",
        note="Floor, walls, headers, and roof framing",
    )
    bom.add_hardware(
        assembly="Fasteners & Connectors",
        name='2-3/8" Ring-shank galvanized subfloor & siding nails',
        qty=10,
        unit="lbs",
        note="3/4\" subfloor decking + T1-11 exterior siding",
    )
    bom.add_hardware(
        assembly="Fasteners & Connectors",
        name='1-1/2" Joist hanger nails (for hurricane ties)',
        qty=3,
        unit="lbs",
    )
    bom.add_hardware(
        assembly="Fasteners & Connectors",
        name='1-1/4" Galvanized coil / hand roofing nails',
        qty=5,
        unit="lbs",
    )


def format_materials_markdown(cfg: ShedConfig, bom: BomCollector) -> str:
    """Render a complete Markdown report with Shopping List + Cut List."""
    packed = optimize_lumber_stock(bom)
    lines: list[str] = []

    lines.append(
        f"# {cfg.width_in / 12:g}' x {cfg.depth_in / 12:g}' Stick-Framed Shed — Materials & Cut List"
    )
    lines.append("")
    lines.append("## Design Summary")
    lines.append(
        f"- **Footprint:** `{fmt_feet_inches(cfg.width_in)}` front/back × `{fmt_feet_inches(cfg.depth_in)}` gable sides"
    )
    lines.append(
        f"- **Floor Base:** Boxed `PT {cfg.floor_joist_size}` @ `{cfg.floor_joist_spacing_in:g}\"` OC "
        f"({'on PT skids' if cfg.use_skids else 'directly on pad'}) + `{fmt_fraction_in(cfg.subfloor_thickness_in)}` T&G subfloor"
    )
    lines.append(
        f"- **Walls:** `{cfg.wall_stud_size}` @ `{cfg.wall_stud_spacing_in:g}\"` OC using `{fmt_fraction_in(cfg.precut_stud_length_in)}` precut studs "
        f"(`{fmt_feet_inches(1.5 + cfg.precut_stud_length_in + 3.0)}` framed wall height)"
    )
    lines.append(
        f"- **Front Openings:** Centered `{fmt_fraction_in(cfg.door_ro_width_in)} × {fmt_fraction_in(cfg.door_ro_height_in)}` double-door RO "
        f"flanked by two `{fmt_fraction_in(cfg.window_ro_width_in)} × {fmt_fraction_in(cfg.window_ro_height_in)}` window ROs (placeholder window sizes)"
    )
    lines.append(
        f"- **Roof:** `{cfg.roof_pitch_rise:g}/12` gable roof (`{cfg.roof_angle_deg:.1f}°`), `{cfg.rafter_size}` birdsmouth rafters @ `{cfg.rafter_spacing_in:g}\"` OC, "
        f"`{cfg.ridge_board_size}` ridge, `{cfg.eave_overhang_in:g}\"` eave & `{cfg.gable_overhang_in:g}\"` gable overhangs"
    )
    lines.append("")

    # 1. Dimensional Lumber Shopping List
    lines.append("## 1. Dimensional Lumber Shopping List (Optimized Stock)")
    lines.append("")
    lines.append("| Lumber Size | Stock Length | Qty (+10% Extra) | Exact Net Qty | Board Feet | Waste |")
    lines.append("|---|---|---:|---:|---:|---:|")

    stock_groups: dict[tuple[str, str, float, bool], list[PackedStockBoard]] = defaultdict(list)
    for b in packed:
        stock_groups[(b.spec_label, b.nominal, b.stock_length_in, b.is_precut_stud)].append(b)

    total_bf = 0.0
    for (spec_label, nominal, stock_len, is_precut), boards in sorted(
        stock_groups.items(), key=lambda kv: (kv[0][0], kv[0][2])
    ):
        net_qty = len(boards)
        buy_qty = net_qty if net_qty <= 2 else math.ceil(net_qty * 1.10)
        bf = net_qty * _board_feet(nominal, stock_len)
        total_bf += bf
        tot_stock = net_qty * stock_len
        tot_waste = sum(b.waste_in for b in boards)
        waste_pct = 100.0 * tot_waste / tot_stock if tot_stock > 0 else 0.0
        len_str = '92-5/8" Precut Stud' if is_precut else f"{stock_len / 12:g}' ({fmt_fraction_in(stock_len)})"
        lines.append(
            f"| **{spec_label}** | {len_str} | **{buy_qty}** | {net_qty} | {bf:.1f} BF | {waste_pct:.1f}% |"
        )
    lines.append("")
    lines.append(f"*Total net framing & trim lumber: **{total_bf:.1f} board feet**.*")
    lines.append("")

    # 2. Sheet Goods Shopping List
    lines.append("## 2. Sheet Goods (`4' x 8'` Panels)")
    lines.append("")
    lines.append("| Assembly | Material | 4'x8' Sheets | Area (sq ft) | Notes |")
    lines.append("|---|---|---:|---:|---|")
    for sg in bom.sheet_goods:
        lines.append(
            f"| {sg.assembly} | {sg.material} | **{sg.full_sheets_4x8}** | {sg.area_sqft:.1f} | {sg.note} |"
        )
    lines.append("")

    # 3. Roofing, Windows, Door Hardware & Fasteners
    lines.append("## 3. Roofing, Hardware & Fasteners")
    lines.append("")
    lines.append("| Category | Item | Qty | Unit | Notes |")
    lines.append("|---|---|---:|---|---|")
    for hw in bom.hardware:
        lines.append(f"| {hw.assembly} | {hw.name} | **{hw.qty}** | {hw.unit} | {hw.note} |")
    lines.append("")

    # 4. Detailed Cut List by Assembly
    lines.append("## 4. Detailed Cut List by Assembly")
    lines.append("")

    assembly_order = [
        "Floor Frame",
        "Front Wall",
        "Back Wall",
        "Left Gable Wall",
        "Right Gable Wall",
        "Roof Frame",
        "Roof Trim",
        "Custom Double Doors",
        "Exterior Trim",
    ]
    by_assembly: dict[str, list[LumberCut]] = defaultdict(list)
    for cut in bom.lumber_cuts:
        by_assembly[cut.assembly].append(cut)

    ordered_names = [a for a in assembly_order if a in by_assembly] + [
        a for a in sorted(by_assembly) if a not in assembly_order
    ]

    for asm in ordered_names:
        lines.append(f"### {asm}")
        lines.append("")
        lines.append("| Lumber | Role | Qty | Cut Length (in) | Feet-Inches | Notes |")
        lines.append("|---|---|---:|---:|---:|---|")
        counts: Counter[tuple[str, str, int, str]] = Counter()
        for c in by_assembly[asm]:
            sixteenths = round(c.length_in * 16)
            counts[(c.spec_label, c.role, sixteenths, c.note)] += 1
        for (spec, role, sixteenths, note), qty in sorted(
            counts.items(), key=lambda kv: (kv[0][0], -kv[0][2], kv[0][1])
        ):
            length_in = sixteenths / 16.0
            lines.append(
                f"| {spec} | {role} | **{qty}** | `{fmt_fraction_in(length_in)}` | `{fmt_feet_inches(length_in)}` | {note} |"
            )
        lines.append("")

    return "\n".join(lines)


def write_cut_list_csv(bom: BomCollector, path: Path) -> None:
    """Export machine-readable CSV of all individual/grouped lumber cuts."""
    counts: Counter[tuple[str, str, str, int, str]] = Counter()
    for c in bom.lumber_cuts:
        counts[(c.assembly, c.spec_label, c.role, round(c.length_in * 16), c.note)] += 1

    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["assembly", "lumber", "role", "qty", "length_in", "length_fraction", "feet_inches", "note"])
        for (asm, spec, role, sixteenths, note), qty in sorted(counts.items()):
            val = sixteenths / 16.0
            writer.writerow(
                [asm, spec, role, qty, f"{val:.4f}", fmt_fraction_in(val), fmt_feet_inches(val), note]
            )
