# 12' × 16' Stick-Framed Shed (`build123d`)

Parametric 3D CAD model, kerf-aware lumber stock optimizer, and assembly cut-list generator for a **12' × 16' stick-framed gable shed**, built in pure **build123d Algebra mode**.

## Default Design Highlights
- **Footprint:** `16'-0"` front/back eave walls × `12'-0"` left/right gable walls.
- **Boxed Floor Platform:** Ground-contact `PT 2x6` perimeter band/end joists sitting directly on the leveled gravel/concrete pad (`6-1/4"` total deck height) with `16"` OC joists, staggered mid-span blocking, and staggered `3/4"` `4'×8'` tongue-and-groove subfloor panels.
- **8' Stick-Framed Walls:** `2x4` framing on `16"` OC using standard `92-5/8"` precut studs (`8'-1 1/8"` wall height), 3-stud California corners, and interlocking double top plates.
- **Front Wall Openings:** Centered `64" × 78"` rough opening for custom double doors, flanked symmetrically by two window rough openings (default `26" × 38"` placeholders—update anytime), all framed with king studs, jack studs, and 2-ply `2x6` headers.
- **Gable Roof (`6/12` Pitch):** `2x6` common rafters at `16"` OC with birdsmouth seat/heel cuts, spliced `2x8` ridge board, `2x4` collar ties, `8"` eave & gable overhangs with barge rafters and ladder lookouts, `1x6` fascia/rake trim, and `1/2"` roof sheathing.
- **Custom Double Doors:** Two site-built leaves (`31-3/4" × 77-1/2"`) with T1-11 exterior skins, flat `2x4` stiles/rails, mitered compression diagonal anti-sag braces, `1x4` exterior face trim, center astragal stop, and hardware takeoff.

## Usage

Generate the materials shopping list, cut list, and 3D CAD exports (`exports/`):

```bash
uv run shed
```

Override key parameters directly from the CLI (for example, once you measure your windows or to compare floor options):

```bash
# Plug in measured window rough openings
uv run shed --window-width 30 --window-height 36

# Compare PT 2x6 floor joists over four 16' PT 4x4 skids
uv run shed --joist-size 2x6 --use-skids --no-export

# Export 3D CAD with the custom double doors swung open 30 degrees
uv run shed --door-open-deg 30
```

Or edit defaults directly in `src/shed/config.py`.

## Generated Outputs (`exports/`)
- `blueprints/sheet_A1_elevations_and_plan.svg` — Orthographic Roof Plan, Front Elevation, Right Gable Elevation, 3D Isometric & Key Schedule.
- `blueprints/sheet_S1_front_back_wall_framing.svg` — Isolated Front & Back Wall stick-framing blueprints with header/opening dimensions.
- `blueprints/sheet_S2_gable_and_roof_section.svg` — Isolated Side Gable Wall framing & typical `6/12` birdsmouth rafter/collar-tie cross-section.
- `blueprints/sheet_S3_floor_and_doors_framing.svg` — Boxed `PT 2x6` floor framing plan & custom anti-sag double-door details.
- `materials_and_cut_list.md` — Stock lumber shopping list (bin-packed into `92-5/8"` precuts and `8'`/`10'`/`12'`/`16'` boards), `4'×8'` sheet goods, roofing/hardware, and per-assembly cut sheets.
- `cut_list.csv` — Spreadsheet-friendly cut list.
- `shed_framing.step` / `shed_framing.glb` / `shed_framing_iso.svg` — Bare structural stick-framing assembly.
- `shed_complete.step` / `shed_complete.glb` / `shed_complete_iso.svg` — Enclosed shed with subfloor, T1-11 siding, roof deck, custom doors, and trim.

## Project Structure (`src/shed/`)
- `config.py` — `ShedConfig` dataclass and shared `RoofMetrics` elevation math.
- `lumber.py` — Explicit Algebra-mode board primitives, nominal-to-actual lumber table, and `BomCollector`.
- `floor.py` — Boxed PT floor frame, optional skids, mid-span blocking, and staggered subfloor sheets.
- `walls.py` — Generic stick-wall framer (California corners, interlocking plates, headers/sills/cripples), gable ends, siding, and trim.
- `roof.py` — Birdsmouth rafters, ridge board, collar ties, barge rafters/lookouts, fascia, and roof sheathing.
- `doors.py` — Custom-built double doors, anti-sag diagonal braces, doorway casing, and hardware.
- `bom.py` — Kerf-aware 1D stock lumber optimizer and Markdown/CSV formatters.
- `model.py` — Top-level `Compound` assembly builder and STEP/glTF/SVG exporters.

## Tests

```bash
uv run python tests/test_shed.py
```
