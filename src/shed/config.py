"""Parametric configuration for the 12x16 stick-framed gable shed.

All linear dimensions are in inches.
Coordinate system:
  - X: 0 .. width_in (192" / 16' front & back walls, left to right)
  - Y: 0 .. depth_in (144" / 12' side gable walls, front to back)
  - Z: 0 at bottom of floor frame (pad surface), positive upward
"""

from __future__ import annotations

import math
from dataclasses import dataclass


@dataclass(frozen=True)
class ShedConfig:
    # Overall footprint (nominal exterior framing dimensions)
    width_in: float = 192.0  # 16'-0" (front wall with double doors + 2 windows)
    depth_in: float = 144.0  # 12'-0" (gable end walls)

    # Floor framing (fully boxed perimeter sitting directly on gravel/concrete pad)
    floor_joist_size: str = "2x6"  # PT 2x6 (1.5" x 5.5") with continuous pad bearing
    floor_joist_spacing_in: float = 16.0
    floor_midspan_blocking: bool = True  # Row of 2x8 blocking at mid-span to prevent twist/bounce
    subfloor_thickness_in: float = 0.75  # 3/4" T&G plywood or OSB

    # Optional skids underneath floor frame (off by default per direct-on-pad setup)
    use_skids: bool = False
    skid_size: str = "4x4"
    skid_count: int = 4

    # Wall framing (standard 8' stick framing using 92-5/8" precut studs)
    wall_stud_size: str = "2x4"
    wall_stud_spacing_in: float = 16.0
    precut_stud_length_in: float = 92.625  # 92-5/8" standard precut stud
    pressure_treated_bottom_plate: bool = False  # False when sitting on subfloor; True if desired

    # Centered double-door rough opening on front 16' wall
    door_ro_width_in: float = 64.0  # 5'-4" rough opening (two ~31-5/8" custom leaves)
    door_ro_height_in: float = 78.0  # 6'-6" clear rough opening height from subfloor
    door_header_size: str = "2x6"  # Doubled 2x6 header with 1/2" spacer

    # Symmetrical windows on either side of the double doors (placeholder sizes; edit anytime)
    window_count_front: int = 2  # 2 = one centered in each bay flanking the doors
    window_ro_width_in: float = 26.0  # Rough opening width (e.g. for a 24"x36" shed window)
    window_ro_height_in: float = 38.0  # Rough opening height (e.g. for a 24"x36" shed window)
    window_head_height_in: float = 78.0  # Aligns top of window RO with top of door RO
    window_header_size: str = "2x6"  # Doubled 2x6 header

    # Gable end vents (left & right 12' walls, matching reference plan)
    include_gable_vents: bool = True
    gable_vent_ro_width_in: float = 14.0  # Rough opening for 12"x12" louver vent
    gable_vent_ro_height_in: float = 14.0
    gable_vent_peak_drop_in: float = 14.0  # Distance from underside of rafters at peak to top of vent RO

    # Gable roof framing
    roof_pitch_rise: float = 6.0  # 6/12 pitch (rise per 12" horizontal run)
    rafter_size: str = "2x6"
    rafter_spacing_in: float = 16.0
    ridge_board_size: str = "2x8"
    collar_tie_size: str = "2x4"
    collar_tie_every_n_rafters: int = 2  # Collar tie on every other rafter pair (32" OC)
    eave_overhang_in: float = 8.0  # Horizontal overhang past front/back walls
    gable_overhang_in: float = 8.0  # Overhang past left/right gable walls
    roof_sheathing_thickness_in: float = 0.5  # 1/2" CDX plywood or 7/16" OSB
    fascia_size: str = "1x6"

    # Exterior wall siding / sheathing & trim
    wall_siding_thickness_in: float = 0.59375  # 19/32" T1-11 exterior siding panels
    trim_board_size: str = "1x4"

    # Custom double doors
    door_panel_thickness_in: float = 0.59375  # 19/32" T1-11 / plywood door skin
    door_frame_size: str = "2x4"  # Flat 2x4 rails, stiles, and diagonal braces
    door_trim_size: str = "1x4"  # Exterior 1x4 perimeter & mid-rail trim
    door_swing_open_deg: float = 0.0  # Set > 0 (e.g. 25.0) to preview doors swung ajar

    @property
    def roof_slope(self) -> float:
        return self.roof_pitch_rise / 12.0

    @property
    def roof_angle_rad(self) -> float:
        return math.atan(self.roof_slope)

    @property
    def roof_angle_deg(self) -> float:
        return math.degrees(self.roof_angle_rad)


@dataclass(frozen=True)
class RoofMetrics:
    """Exact roof elevation helper shared by gable wall studs and roof rafters."""

    depth_in: float
    slope: float
    z_wall_top: float
    seat_cut_in: float
    rafter_plumb_depth_in: float

    @classmethod
    def from_config(
        cls,
        cfg: ShedConfig,
        z_wall_top: float,
        wall_depth_in: float,
        rafter_width_in: float,
    ) -> RoofMetrics:
        slope = cfg.roof_slope
        plumb = rafter_width_in * math.hypot(1.0, slope)
        return cls(
            depth_in=cfg.depth_in,
            slope=slope,
            z_wall_top=z_wall_top,
            seat_cut_in=wall_depth_in,
            rafter_plumb_depth_in=plumb,
        )

    def dist_from_nearest_eave(self, y: float) -> float:
        return min(y, self.depth_in - y)

    def z_rafter_bottom_unnotched(self, dist_from_eave: float) -> float:
        return self.z_wall_top + self.slope * (dist_from_eave - self.seat_cut_in)

    def z_rafter_bottom(self, y: float) -> float:
        d = self.dist_from_nearest_eave(y)
        if 0.0 <= d <= self.seat_cut_in:
            return self.z_wall_top
        return self.z_rafter_bottom_unnotched(d)

    def z_rafter_top_at_dist(self, dist_from_eave: float) -> float:
        return self.z_rafter_bottom_unnotched(dist_from_eave) + self.rafter_plumb_depth_in

    def z_rafter_top(self, y: float) -> float:
        return self.z_rafter_top_at_dist(self.dist_from_nearest_eave(y))

    @property
    def z_ridge_top(self) -> float:
        return self.z_rafter_top_at_dist(self.depth_in / 2.0)

