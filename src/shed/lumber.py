"""Dimensional lumber primitives and explicit Bill-of-Materials (BOM) tracking.

Uses build123d Algebra mode exclusively: every helper returns a plain `Part`
positioned in world coordinates (inches) and records its cut in `BomCollector`.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from fractions import Fraction

from build123d import Align, Box, Part, Pos

# Standard North American S4S dressed lumber actual dimensions (thickness, width) in inches
LUMBER_DIMENSIONS: dict[str, tuple[float, float]] = {
    "1x4": (0.75, 3.5),
    "1x6": (0.75, 5.5),
    "1x8": (0.75, 7.25),
    "2x4": (1.5, 3.5),
    "2x6": (1.5, 5.5),
    "2x8": (1.5, 7.25),
    "2x10": (1.5, 9.25),
    "2x12": (1.5, 11.25),
    "4x4": (3.5, 3.5),
    "4x6": (3.5, 5.5),
    "6x6": (5.5, 5.5),
}

MIN_ALIGN = (Align.MIN, Align.MIN, Align.MIN)


def lumber_dims(nominal: str) -> tuple[float, float]:
    """Return `(thickness_in, width_in)` for a nominal lumber size."""
    if nominal not in LUMBER_DIMENSIONS:
        raise KeyError(f"Unknown nominal lumber size {nominal!r}; known: {sorted(LUMBER_DIMENSIONS)}")
    return LUMBER_DIMENSIONS[nominal]


def fmt_fraction_in(inches: float, denom: int = 16) -> str:
    """Format inches as fractional inches, e.g. `92.625` -> `92-5/8"`."""
    rounded_sixteenths = round(inches * denom)
    whole, rem = divmod(abs(rounded_sixteenths), denom)
    sign = "-" if inches < 0 else ""
    if rem == 0:
        return f'{sign}{whole}"'
    frac = Fraction(rem, denom)
    if whole == 0:
        return f'{sign}{frac.numerator}/{frac.denominator}"'
    return f'{sign}{whole}-{frac.numerator}/{frac.denominator}"'


def fmt_feet_inches(inches: float, denom: int = 16) -> str:
    """Format inches as feet and fractional inches, e.g. `141.0` -> `11'-9"`."""
    rounded_sixteenths = round(inches * denom)
    total_in_num = abs(rounded_sixteenths)
    feet, rem_sixteenths = divmod(total_in_num, 12 * denom)
    rem_in = rem_sixteenths / denom
    sign = "-" if inches < 0 else ""
    if feet == 0:
        return f"{sign}{fmt_fraction_in(rem_in, denom)}"
    if rem_sixteenths == 0:
        return f"{sign}{feet}'-0\""
    return f"{sign}{feet}'-{fmt_fraction_in(rem_in, denom)}"


@dataclass(frozen=True)
class LumberCut:
    assembly: str
    role: str
    nominal: str
    length_in: float
    treated: bool = False
    note: str = ""

    @property
    def spec_label(self) -> str:
        prefix = "PT " if self.treated else ""
        return f"{prefix}{self.nominal}"


@dataclass(frozen=True)
class SheetGoodsItem:
    assembly: str
    role: str
    material: str
    full_sheets_4x8: int
    area_sqft: float
    note: str = ""


@dataclass(frozen=True)
class HardwareItem:
    assembly: str
    name: str
    qty: int
    unit: str = "ea"
    note: str = ""


@dataclass
class BomCollector:
    lumber_cuts: list[LumberCut] = field(default_factory=list)
    sheet_goods: list[SheetGoodsItem] = field(default_factory=list)
    hardware: list[HardwareItem] = field(default_factory=list)

    def add_lumber(
        self,
        *,
        assembly: str,
        role: str,
        nominal: str,
        length_in: float,
        treated: bool = False,
        note: str = "",
    ) -> None:
        self.lumber_cuts.append(
            LumberCut(
                assembly=assembly,
                role=role,
                nominal=nominal,
                length_in=round(length_in, 4),
                treated=treated,
                note=note,
            )
        )

    def add_sheets(
        self,
        *,
        assembly: str,
        role: str,
        material: str,
        area_sqft: float,
        full_sheets_4x8: int | None = None,
        waste_factor: float = 1.08,
        note: str = "",
    ) -> None:
        sheets = (
            full_sheets_4x8
            if full_sheets_4x8 is not None
            else math.ceil((area_sqft * waste_factor) / 32.0)
        )
        self.sheet_goods.append(
            SheetGoodsItem(
                assembly=assembly,
                role=role,
                material=material,
                full_sheets_4x8=sheets,
                area_sqft=round(area_sqft, 2),
                note=note,
            )
        )

    def add_hardware(
        self,
        *,
        assembly: str,
        name: str,
        qty: int,
        unit: str = "ea",
        note: str = "",
    ) -> None:
        self.hardware.append(
            HardwareItem(assembly=assembly, name=name, qty=qty, unit=unit, note=note)
        )


def box_at(
    x0: float,
    y0: float,
    z0: float,
    dx: float,
    dy: float,
    dz: float,
    label: str = "",
) -> Part:
    """Create a `Part` box spanning `[x0, x0+dx] x [y0, y0+dy] x [z0, z0+dz]`."""
    part = Pos(x0, y0, z0) * Box(dx, dy, dz, align=MIN_ALIGN)
    if label:
        part.label = label
    return part


def board_box(
    *,
    nominal: str,
    x0: float,
    y0: float,
    z0: float,
    dx: float,
    dy: float,
    dz: float,
    length_in: float,
    bom: BomCollector,
    assembly: str,
    role: str,
    treated: bool = False,
    note: str = "",
) -> Part:
    """Create an axis-aligned board and record its cut in `bom`."""
    bom.add_lumber(
        assembly=assembly,
        role=role,
        nominal=nominal,
        length_in=length_in,
        treated=treated,
        note=note,
    )
    prefix = "PT " if treated else ""
    label = f"{prefix}{nominal} {role} ({fmt_fraction_in(length_in)})"
    return box_at(x0, y0, z0, dx, dy, dz, label=label)


def on_center_positions(total_span_in: float, spacing_in: float, member_thick_in: float) -> list[float]:
    """Return interior member `min` coordinates for standard on-center layout.

    First member is flush at `0.0` (`[0, t]`), interior members have centers at
    `spacing, 2*spacing, ...` (so 4x8 sheet seams at 48", 96", 144" hit member
    centers), and the final member is flush at `total_span_in - t`.
    """
    positions = [0.0]
    end_min = total_span_in - member_thick_in
    step = 1
    while True:
        center = step * spacing_in
        m_min = center - member_thick_in / 2.0
        # Avoid overlapping with the flush end member
        if m_min + member_thick_in >= end_min - 0.25:
            break
        if m_min > member_thick_in + 0.25:
            positions.append(m_min)
        step += 1
    positions.append(end_min)
    return positions
