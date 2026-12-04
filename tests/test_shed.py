"""Geometry & parametric tests for the 12x16 stick-framed shed."""

from __future__ import annotations

from pathlib import Path
import tempfile

from shed import ShedConfig, build_shed
from shed.blueprints import export_blueprint_sheets


def _aabbs_overlap(bb1, bb2, eps: float = 0.02) -> bool:
    return (
        bb1.min.X < bb2.max.X - eps
        and bb1.max.X > bb2.min.X + eps
        and bb1.min.Y < bb2.max.Y - eps
        and bb1.max.Y > bb2.min.Y + eps
        and bb1.min.Z < bb2.max.Z - eps
        and bb1.max.Z > bb2.min.Z + eps
    )


def test_zero_framing_collisions() -> None:
    model = build_shed()
    parts = list(model.framing_compound.children)
    assert len(parts) > 100
    bboxes = [p.bounding_box() for p in parts]

    overlaps: list[str] = []
    for i in range(len(parts)):
        for j in range(i + 1, len(parts)):
            if not _aabbs_overlap(bboxes[i], bboxes[j]):
                continue
            inter = parts[i] & parts[j]
            vol = inter.volume if inter is not None else 0.0
            if vol > 0.05:
                overlaps.append(
                    f"#{i} ({parts[i].label}) overlaps #{j} ({parts[j].label}): {vol:.3f} in^3"
                )

    assert not overlaps, "Framing collisions found:\n" + "\n".join(overlaps)


def test_parametric_window_and_skid_variants() -> None:
    cfg = ShedConfig(
        window_ro_width_in=32.0,
        window_ro_height_in=42.0,
        floor_joist_size="2x6",
        use_skids=True,
        door_swing_open_deg=25.0,
    )
    model = build_shed(cfg)
    assert len(model.bom.lumber_cuts) > 100
    assert any(c.role == "Foundation skid" for c in model.bom.lumber_cuts)


if __name__ == "__main__":
    test_zero_framing_collisions()
    test_parametric_window_and_skid_variants()
    with tempfile.TemporaryDirectory() as tmp:
        sheets = export_blueprint_sheets(build_shed(), Path(tmp))
        assert len(sheets) == 4
        assert all(p.exists() and p.stat().st_size > 5000 for p in sheets.values())
    print("All 3D framing collision, blueprint, and parametric tests passed!")
