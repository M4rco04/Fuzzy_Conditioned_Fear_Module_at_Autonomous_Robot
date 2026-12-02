# Gorge Heights and 3D Terrain

Evidence-based notes on the current procedural-gorge generator and viewer.
Measurements below are for `width=50`, `height=50`, `cell_m=50`, seeds 0–19,
unless otherwise stated.

## 1. Data flow

```text
MarsMapGenerator.generate_topography()
  -> base elevation and slope
  -> build_gorge_layout()
  -> compose_gorge_heights()
  -> final_height_m and role-derived slope attributes
  -> TerrainPatch.elevation = final_height_m / ELEVATION_UNIT_M
  -> terrain_payload_from_model()
  -> gorge-role payload and metre heights
  -> TerrainRenderer.create()
  -> class-grouped shared-corner mesh, skirts, objects and rover sampling
```

| Stage | Source | Data contract |
|---|---|---|
| Base/gorge generation | `src/environment/generator.py:277,373` | Stores the unshifted base field and calls the gorge height composer. |
| Layout | `src/environment/gorges.py:244` | Odd-q hex roles, regions, centerlines, branches, and ramp records. |
| Heights | `src/environment/gorge_heights.py:315` | `float64` metre array, role-specific slope attributes, and diagnostics. |
| API payload | `server/terrain_data.py:13` | Adds final metre heights and gorge metadata only when gorges are enabled. |
| Mesh/sampling | `server/js/terrain/GorgeTerrainMesh.js:54,219,257` | Shared footprint corners, cell-centred triangles, skirt arrays, height and normal samplers. |
| Viewer | `server/js/terrain/TerrainRenderer.js:45,75` | Uses the continuous mesh for gorge payloads and keeps the existing cube renderer for other maps. |
| Preview | `show_map.py:20` | Starts the local 3D server and shows Matplotlib category/slope panels, plus a gorge-height panel when enabled. |

## 2. Generator: height model

`MarsMapGenerator` keeps the pre-gorge field in `self.base_elevation`
(`src/environment/generator.py:277`). Existing terrain-class rules continue to
use that field. Gorge heights are composed in `compose_gorge_heights()`
(`src/environment/gorge_heights.py:315`) in metres; the returned patch value is
`final_height_m / ELEVATION_UNIT_M`, where `ELEVATION_UNIT_M = 10`.

### 2.1 Depth and roles

Let `B` be the base elevation in metres and `R = max(B) - min(B)`. The applied
depth is:

```python
minimum_depth = (wall_thickness + 1) * cell_m * tan(clamped_wall_slope)
depth_used = max(requested_depth, minimum_depth, 2 * R)
```

The wall slope is clamped to 30–42 degrees. The depth selection is in
`src/environment/gorge_heights.py:334-346`.

- **Plateau:** `B + depth_used`.
- **Floor:** `min(B)` plus low-frequency gorge noise. Its variation is capped
  by both 20% of a 5-degree cell step and `depth_variation * depth_used`.
- **Wall:** a breadth-first wall-layer distance from the floor. Each layer
  rises by `depth_used / (wall_thickness + 1)`.
- **Ramp:** a bounded hex path from floor to plateau; internal ramp heights are
  interpolated between its endpoints.

The role map and centerlines are built in
`src/environment/gorges.py:244`. Ramp candidate construction and bounded
repair are in `src/environment/gorge_heights.py:73` and `:205`.

### 2.2 Limiter, role repair, final reference

The height limiter only lowers unpinned cells until adjacent differences are
at most `cell_m * tan(42°)`. Floor cells, ramp cells, and ramp exits are
pinned. Cells lowered by more than 1 m or with a downhill edge of at least
30 degrees are reclassified as walls; plateau regions are recomputed and
missing regions are offered bounded repair ramps. Plateau islands smaller than
the minimum ramp length are reclassified as wall cells.

After checking all neighbour edges, the composer subtracts the minimum floor
height from every cell (`src/environment/gorge_heights.py:583`). The expected
invariants are a global minimum of exactly 0 m on a floor, no negative values,
and plateau minimum at least half the applied depth above the floor maximum.
The report includes the used depth, plateau lift, height shift, wall thickness,
minimum/target ramp lengths, limiter convergence and maximum step, role changes,
small-region reclassifications, ramp counts, role counts and connectivity checks.

Slope attributes use same-role neighbours before role-specific clamps:
walls 30–42°, floors 2–9.5°, ramps 2–`min(18°, ramp_max_slope_deg)`, and
plateaus keep their base slope. Geometric checks are made per adjacent edge;
the role attribute is not a substitute for that measurement.

### 2.3 Generator evidence and known gap

The 40 seed/extent cases in
`test_gorge_floor_edges_and_ramp_landings` cover 50×50 maps and pass the
height, edge, bounded-ramp, landing, role, and connectivity assertions.
Additional 20×20/50×50 wall-thickness smoke cases pass. However, an exploratory
200-case sweep at 20×20 (100 seeds × full/partial, alternating thickness 1–2)
failed in 40 cases: crossing checks, bounded ramp repair, or the 42-degree
neighbour-step limit. Examples include seed 1/full with `d_vertical=False`,
failed ramp repair, and a 53.49 m edge step where the 42-degree bound is
45.02 m. The failing exploratory test was removed rather than weakening its
assertions; small-map all-seed robustness is unresolved.

## 3. Payload

`terrain_payload_from_model()` in `server/terrain_data.py:13` preserves the
existing non-gorge payload shape. Gorge payloads additionally include:

- each cell's `height_m`, equal to the existing `elevation_m`;
- flattened `gorge_role` in x-major/y-minor order;
- `height_min_m` (0), `height_max_m`, `elevation_unit_m`, `cell_m`, and
  `view_metres_per_unit` (20).

The generator's `final_height_m` is the source for `height_m`; the viewer does
not reconstruct gorge heights from `gorge_delta_m`. Tests
`test_gorge_payload_contains_metre_heights_and_roles` and
`test_non_gorge_payload_keeps_its_existing_shape` verify the payload contract.

## 4. Viewer: surface, sampling and camera

### 4.1 Hybrid surface and height scale

`buildGorgeTerrainMesh()` in `server/js/terrain/GorgeTerrainMesh.js` places the
grid on a centred square unit-spaced XZ grid (not the model's hex coordinates).
Role-0 plateau cells use the existing textured cube renderer; roles 1–3
(wall/floor/ramp) are grouped into continuous indexed meshes by terrain class.
Each mesh cell has an exact-height centre vertex and four fan triangles to
shared footprint corners. At a corner touching a plateau cube, the vertex uses
the mean of adjacent plateau-cell heights, aligning it with the cube tops;
elsewhere it uses the mean of all adjacent cell heights. The Gorges overlay is
a separate coloured mesh over only the continuous gorge surface.

The gorge height formula is:

```text
world_y = height_m / view_metres_per_unit * exaggeration
```

For display, `ReliefBoost.js` applies a piecewise transform using the lowest
plateau height `h0`: heights at or below `h0` remain unchanged, while heights
above it become `h0 + K * (h - h0)`. Automatic `K` targets 2 world units of
plateau relief and is clamped to 1–4; `?relief=<K>` overrides it within 1–6.
The transform runs before corner averaging and is shared by plateau cubes,
mesh vertices, sampling, camera fit and placed objects. It does not modify
generator heights or payload values, and leaves the lowest floor at y=0.

The default `view_metres_per_unit` is 20. Border skirts are built only along
map edges occupied by gorge cells and descend to world y=0. The mesh triangles
are wound upward and skirt triangles outward. `TerrainRenderer` scales the
gorge surface and plateau cube group about y=0; height-dependent terrain
objects are resampled when exaggeration changes. The non-gorge path retains its
existing cube renderer.

### 4.2 Sampling and object placement

`terrainHeightAt()` selects the nearest cell centre (preferring a non-plateau
cell at a shared boundary), then interpolates barycentrically on the containing
fan triangle. Plateau samples return the flat cube top. `terrainNormalAt()`
returns the triangle face normal, or the up normal for a plateau. Rover
movement preserves fractional grid positions; rover models, trails, markers,
rocks and dust use the same height/normal helpers. Exaggeration refreshes rover,
trail, fear/event marker and dust positions.

### 4.3 Lighting diagnosis and camera

The prior gorge surface used a fan index order whose geometric faces pointed
down while its supplied vertex normals pointed up. With double-sided rendering,
this left back-facing geometry and lighting normals inconsistent; the old
directional light and shadow map also made brightness depend on face direction
and occlusion. The current fan indices face upward and the skirt normals face
outward, covered by
`server/js/terrain/__tests__/GorgeTerrainMesh.test.js`.

Gorge scenes use the original hemisphere light (sky `0xffe0bf`, ground
`0x202735`, intensity 2) and directional light (white, intensity 3, at
`[10, 20, 10]`), with shadows and fog disabled. The smooth depth tint is
`1 - d * t² * (3 - 2t)`, where `t = clamp(1 - h / h0, 0, 1)`,
`h0` is the lowest plateau height, and `GORGE_DEPTH_DARKENING = d = 0.25`;
the `?gorgedark=` override is clamped to 0–0.5. Scoped ambient fills use
`GORGE_FILL_INTENSITY = 1.5` on wall-role mesh classes and
`GORGE_FLOOR_FILL_INTENSITY = 0.4` on floor/ramp-role mesh classes; plateau
cubes do not enable either fill layer. The wall fill was raised from zero after
the measured wall fifth-percentile brightness fell below its 0.50 target,
while the separate lower-surface fill brings floor means into the 0.70–0.85
range. `DeepShadow` retains its dedicated
texture darkening shader. Gorge textures are marked sRGB and the scene disables
tone mapping. The non-gorge lighting plan retains the previous
hemisphere/directional rig and shadow settings. Gorge-only `lightdebug` modes
include `albedo`, `normals`, `uniform`, `notint` and `tint`.

The initial gorge camera fit includes the real maximum terrain height and sets
near/far and orbit limits from the terrain bounds
(`server/js/scene/TerrainScene.js`).

The pure geometry, lighting-plan and rover-sampling Node tests pass. A
browser/WebGL check has not been run, so Three.js material and rendered-scene
behavior remain unverified.

## 5. Roles and terrain classes

| Gorge role | Intended terrain class | Viewer behavior |
|---|---|---|
| Plateau (`0`) | Existing generated class | Familiar textured cube; mesh corners adjoining it use plateau heights. |
| Wall (`1`) | `SteepSlope` | Textured continuous wall surface; limiter flanks are included as wall role. |
| Floor (`2`) | Existing generated class | Textured continuous low surface; floor cells remain traversable. |
| Ramp (`3`) | `SafeRegolith` | Textured continuous graded surface and optional role overlay. |

The 3D surface is visualization only. Rover physics continue to use terrain
classes, slope attributes and entered-cell effects.

## 6. Measured height and slope results

The saved measurement script was rerun for seeds 0–19, both extents, 50×50
maps. Full output is reproduced in Appendix A.

| Metric | Full | Partial |
|---|---:|---:|
| Minimum height over all seeds | 0 m | 0 m |
| Minimum `min(plateau) - max(floor)` | 72.288874 m | 72.292553 m |
| Maximum neighbour step | 45.020202 m | 45.020202 m |
| Maximum ramp-edge geometric slope | 13.591913° | 13.707912° |
| Longest ramp | 9 cells | 9 cells |
| Ramp-role cells total / mean per map | 387 / 19.35 | 243 / 12.15 |
| Maximum floor-to-floor geometric slope | 0.021827° | 0.021827° |
| Maximum / mean limiter role-change share | 7.00% / 4.986% | 4.68% / 3.426% |

The 42-degree neighbour-step bound at 50 m is 45.020202 m. These aggregate
results are from 20 seeds, not a proof for every seed or map size.

The hybrid-mesh seam probe generated the maps below with the production Python
payload path, then measured the JS sampler on each adjacent plateau/gorge cell
pair, 0.0001 world units to either side of the shared edge. The earlier
all-cell corner rule is reported as its maximum cube-to-corner height mismatch;
the new check reports a one-sided sampler height jump, so these two columns
measure related but not identical quantities.

| Map | Old wall/plateau mismatch | Old ramp/plateau mismatch | Final JS seam pairs | Final max jump (world units) |
|---|---:|---:|---:|---:|
| Seed 7, full | 0.745505 | 0.745505 | 211 | 0.022995 |
| Seed 11, full | 1.339198 | 0.723860 | 138 | 0.026854 |
| Seed 7, partial | 0.577884 | 0.411156 | 104 | 0.032450 |

All final jumps are below 0.25 world units, and every tested mesh had a minimum
vertex height of exactly 0. The corner rule averages plateau neighbours only
where a gorge mesh corner touches a plateau cube; it keeps the common edge
aligned with cube tops.

The display-only relief and lighting probe uses each mesh cell's actual centre
vertex normal and linear-light luminance. Relative brightness is normalized by
`B0 = 4.016148`, the untinted upward-facing plateau normal under the restored
hemisphere/directional rig. The wall fill is enabled only on wall-role material
groups; the lower-surface fill is enabled on floor/ramp material groups.

| Map | Auto K | Plateau relief before → after (world units) | Wall p5 before → after | Floor mean before → after | Ramp mean before → after | Max wall slope before → after (viewer / physical) |
|---|---:|---:|---:|---:|---:|---:|
| Seed 7, full | 4.000 | 0.487760 → 1.951042 | 0.245448 → 0.572372 | 0.684087 → 0.758787 | 0.849637 → 0.937521 | 66.05° → 74.28° / 42.00° → 54.86° |
| Seed 11, full | 3.022 | 0.661809 → 2.000000 | 0.239307 → 0.566239 | 0.672571 → 0.747270 | 0.837397 → 0.925787 | 66.05° → 72.28° / 42.00° → 51.38° |
| Seed 7, partial | 3.925 | 0.509528 → 2.000000 | 0.244911 → 0.571608 | 0.670184 → 0.744883 | 0.921997 → 1.009804 | 65.97° → 74.00° / 41.89° → 54.36° |

Floor means fall within 0.70–0.85, wall p5 is above 0.50, and ramp means
remain above 0.70 for all three probes. The largest measured plateau/gorge
edge step after relief is 0.254760 world units; the largest one-sided sampler
jump is 0.127370 world units. The transformed relief is 78.04–80.00% of the
legacy 2.5-unit relief. These three probes validate the display transform and
lighting thresholds, not all generated seeds or browser shading.

## 7. Before/after comparison

The saved pre-fix measurements are incomplete. They report the old global
minima (-86.233 m full, -86.575 m partial) and old plateau-mean minus
floor-maximum gaps (63.731 m and 64.236 m), but not the complete edge/ramp
aggregates below. The pre-gorge commit `71f01e4` has no gorge support, so a
complete old-gorge baseline cannot be recreated from it.

| Check | Before | Current evidence |
|---|---|---|
| Global minimum | -86.233 / -86.575 m | 0 m in all 40 measured maps. |
| Plateau/floor separation | Old mean-gap values only | Minimum plateau-to-floor gap 72.288874 / 72.292553 m. |
| Neighbour step | No saved aggregate | Maximum 45.020202 m in 20-seed sweeps; small-map sweep still has rare violations. |
| Gorge viewer | Per-cell boxes for every role; old corner means could mismatch plateau tops by up to 1.339198 world units in the sampled maps. | Plateau cubes plus shared-corner wall/floor/ramp mesh; final sampled seam jumps are 0.022995–0.032450 world units; browser rendering not checked. |
| Gorge lighting | Under the hemisphere/directional rig without tint or fill, wall p5 was 0.239–0.245 and floor mean 0.670–0.684 relative to the plateau reference; the interim ambient-only rig hid orientation differences. | Restored hemisphere/directional rig, smooth depth tint and role-scoped ambient fills; wall p5 0.566–0.572 and floor mean 0.745–0.759 on the three measured maps. Shadow maps and fog remain disabled. |

## 8. Verification evidence

- `uv run pytest --collect-only -q`: 194 Python tests collected in 21 files.
- `uv run pytest -q`: 194 passed.
- `uv run pytest -q tests\\test_procedural_gorges.py`: 58 passed.
- `uv run ruff check src config server root tests`: passed.
- Node pure tests: 31 passed across the gorge mesh, cell-partition, lighting, relief, height and rover-sampling test files.
- The disabled seed-13 config, elevation, slope and terrain-type hashes match the pre-gorge baseline commit `71f01e4`.
- `uv run show_map --help` exposes `--map procedural`, `--gorges` and `--gorge-extent`; this command was verified after refreshing the local project package.
- No browser/WebGL screenshot or runtime check is available. The gorge visual
  checklist remains for user confirmation.

## 9. Reproduction

From the repository root:

```powershell
uv run show_map --map procedural --gorges --gorge-extent full --seed 7
uv run server --map procedural --gorges --gorge-extent full --seed 7
uv run pytest -q tests\test_procedural_gorges.py
node --test server\js\rover\__tests__\*.test.js server\js\terrain\__tests__\*.test.js
```

Copy the measurement source pasted in Appendix A to
`gorge_final_measurements.py` in the repository root, then run:

```powershell
uv run python gorge_final_measurements.py
```

The script is intended to be saved as `gorge_final_measurements.py` in the
repository root for reproduction; it is not committed as a project tool.

## 10. Findings

- The final height reference is zero on a floor cell; `height_m` and
  `elevation_m` agree in the gorge payload.
- The gorge viewer is hybrid: plateau cells use the familiar cubes, while
  wall/floor/ramp cells use shared footprint corners, cell-centred triangle
  fans, class-group meshes and border skirts.
- Exaggeration scales the surface about y=0; height and normal sampling follow
  the same triangle fan.
- The viewer and simulation use different horizontal layouts: the visual mesh
  is a centred square grid, while the simulation uses an odd-q hex grid.
- Gorge maps restore the hemisphere/directional lighting rig with display-only
  depth tint and role-scoped fill; this is a visualization choice and does not
  change simulation terrain effects or payload heights.
- The 50×50 acceptance cases pass, but small-map all-seed connectivity,
  bounded-ramp repair, and slope guarantees remain unresolved.

## 11. Remaining mismatches and limitations

- `procedural_gorge_ramp_width` and `procedural_gorge_ramp_geometry` are
  accepted configuration fields but are not used by the current ramp path
  builder; generated paths are one cell wide. Branch-specific coverage,
  ramp-spacing, apron, and obliqueness requirements still need explicit
  acceptance coverage.
- The `200`-case 20×20 diagnostic found 40 failing cases. It is not part of
  the passing test suite; do not interpret 58 focused test passes as proof of
  all-seed small-map correctness.
- A layout diagnostic over seeds 0–19 in both 50×50 extents found 104
  recorded ramps and no lateral role-3 cells beside any path interior, so the
  configured width of 2 is not realized. The internal-ramp apron check found
  no blocked floor/plateau neighbours in 949 checks; branch, spacing and
  obliqueness requirements still lack dedicated acceptance tests.
- `_ensure_crossings` retains the known `numpy.bool_` identity quirk. It was
  intentionally not changed.
- Three.js rendering is still unverified in a browser. The Node tests verify
  pure mesh arrays, seam sampling, lighting decisions and object-height helper
  behavior, not WebGL materials or final pixels.
- Historical pre-fix measurements do not contain a full comparable baseline.

## Appendix A. Reproducible 20-seed measurements

The following Python source is the metric script used for the current 50×50
full/partial results:

```python
import math

import numpy as np

from config.config import SimulationConfig
from src.model.model import MarsSimulation


def measure_extent(extent):
    results = {
        "minimum_height_m": float("inf"),
        "minimum_plateau_floor_gap_m": float("inf"),
        "maximum_neighbor_step_m": 0.0,
        "maximum_ramp_edge_slope_deg": 0.0,
        "longest_ramp_cells": 0,
        "ramp_cells_total": 0,
        "floor_floor_max_slope_deg": 0.0,
        "limiter_role_change_share_max": 0.0,
        "limiter_role_change_share_mean": 0.0,
    }
    role_change_shares = []

    for seed in range(20):
        config = SimulationConfig(
            width=50,
            height=50,
            num_rovers=0,
            seed=seed,
            map_source="procedural",
            procedural_gorges_enabled=True,
            procedural_gorge_extent=extent,
        )
        model = MarsSimulation(config)
        generator = model._procedural_generator
        layout = generator.gorge_layout
        heights = generator.final_height_m
        roles = layout.role

        results["minimum_height_m"] = min(
            results["minimum_height_m"],
            float(heights.min()),
        )
        results["minimum_plateau_floor_gap_m"] = min(
            results["minimum_plateau_floor_gap_m"],
            float(heights[roles == 0].min() - heights[roles == 2].max()),
        )
        role_change_shares.append(
            float(generator.gorge_report["limiter_role_change_fraction"])
        )
        results["longest_ramp_cells"] = max(
            results["longest_ramp_cells"],
            max((len(path) for path in layout.ramps), default=0),
        )
        results["ramp_cells_total"] += int(np.count_nonzero(roles == 3))

        for x in range(50):
            for y in range(50):
                for nx, ny in generator._neighbours(x, y):
                    step = abs(float(heights[x, y] - heights[nx, ny]))
                    results["maximum_neighbor_step_m"] = max(
                        results["maximum_neighbor_step_m"],
                        step,
                    )
                    if roles[x, y] == 2 and roles[nx, ny] == 2:
                        slope = math.degrees(math.atan(step / generator.cell_m))
                        results["floor_floor_max_slope_deg"] = max(
                            results["floor_floor_max_slope_deg"],
                            slope,
                        )

        for path in layout.ramps:
            for first, second in zip(path, path[1:]):
                step = abs(float(heights[first] - heights[second]))
                slope = math.degrees(math.atan(step / generator.cell_m))
                results["maximum_ramp_edge_slope_deg"] = max(
                    results["maximum_ramp_edge_slope_deg"],
                    slope,
                )

    results["limiter_role_change_share_max"] = max(role_change_shares)
    results["limiter_role_change_share_mean"] = float(
        np.mean(role_change_shares)
    )
    results["ramp_cells_mean_per_map"] = results["ramp_cells_total"] / 20
    return results


for extent in ("full", "partial"):
    print(extent, measure_extent(extent))
```

Recorded output:

```text
full {'minimum_height_m': 0.0, 'minimum_plateau_floor_gap_m': 72.2888743269775, 'maximum_neighbor_step_m': 45.02020221489201, 'maximum_ramp_edge_slope_deg': 13.591913057091693, 'longest_ramp_cells': 9, 'ramp_cells_total': 387, 'floor_floor_max_slope_deg': 0.021826745915861954, 'limiter_role_change_share_max': 0.07, 'limiter_role_change_share_mean': 0.04986, 'ramp_cells_mean_per_map': 19.35}
partial {'minimum_height_m': 0.0, 'minimum_plateau_floor_gap_m': 72.29255318736875, 'maximum_neighbor_step_m': 45.02020221489201, 'maximum_ramp_edge_slope_deg': 13.707912099116964, 'longest_ramp_cells': 9, 'ramp_cells_total': 243, 'floor_floor_max_slope_deg': 0.021826745915861954, 'limiter_role_change_share_max': 0.0468, 'limiter_role_change_share_mean': 0.034260000000000006, 'ramp_cells_mean_per_map': 12.15}
```

## Appendix B. Relevant files

| File | Responsibility |
|---|---|
| `src/environment/gorges.py` | Gorge layout, roles, regions, branches and hex geometry. |
| `src/environment/gorge_heights.py` | Height composition, bounded ramp repair, limiter and report. |
| `src/environment/generator.py` | Procedural terrain, base elevation preservation and class assignment. |
| `server/terrain_data.py` | Gorge height and role payload. |
| `server/js/terrain/GorgeTerrainMesh.js` | Shared-corner mesh arrays, plateau seams, skirts and surface samplers. |
| `server/js/terrain/GorgeCellPartition.js` | Assigns payload cells to plateau cubes or the continuous gorge mesh. |
| `server/js/terrain/GorgeLighting.js` | Gorge/legacy lighting plans and query-gated debug modes. |
| `server/js/terrain/TerrainRenderer.js` | Three.js hybrid meshes, objects and exaggeration. |
| `server/js/scene/TerrainScene.js` | Camera, lighting and controls. |
| `server/js/rover/RoverLayer.js` | Rover, trail and marker surface sampling. |
| `show_map.py` | Parallel local 3D server and Matplotlib preview. |
