import math
import random
from collections import deque

import numpy as np

try:
    from perlin_noise import PerlinNoise
except ImportError:
    class PerlinNoise:
        """Deterministic value-noise fallback for installations without perlin-noise."""

        def __init__(self, octaves, seed):
            self.octaves = max(1, int(octaves))
            self.seed = int(seed)

        def __call__(self, point):
            x, y = float(point[0]), float(point[1])
            value = 0.0
            amplitude = 1.0
            amplitude_sum = 0.0
            frequency = 1.0
            for octave in range(self.octaves):
                px = x * frequency
                py = y * frequency
                ix, iy = math.floor(px), math.floor(py)
                fx, fy = px - ix, py - iy
                fx = fx * fx * (3.0 - 2.0 * fx)
                fy = fy * fy * (3.0 - 2.0 * fy)

                def gradient(gx, gy, octave_index=octave):
                    hashed = (
                        gx * 374761393
                        + gy * 668265263
                        + (self.seed + octave_index * 1013) * 1274126177
                    )
                    hashed = (hashed ^ (hashed >> 13)) * 1274126177
                    hashed &= 0xFFFFFFFF
                    return (hashed / 0xFFFFFFFF) * 2.0 - 1.0

                v00 = gradient(ix, iy)
                v10 = gradient(ix + 1, iy)
                v01 = gradient(ix, iy + 1)
                v11 = gradient(ix + 1, iy + 1)
                top = v00 + (v10 - v00) * fx
                bottom = v01 + (v11 - v01) * fx
                value += (top + (bottom - top) * fy) * amplitude
                amplitude_sum += amplitude
                amplitude *= 0.5
                frequency *= 2.0
            return value / amplitude_sum

from src.environment.gorge_heights import GorgeLayoutError, compose_gorge_heights
from src.environment.gorges import (
    ELEVATION_UNIT_M,
    GorgeParams,
    build_gorge_layout,
)
from src.environment.gorges import (
    neighbours as gorges_neighbours,
)
from src.environment.terrain import (
    Boulders,
    DeepShadow,
    DustStorm,
    LooseSand,
    SafeRegolith,
    SteepSlope,
    Ventifacts,
)

# Gorge layouts tried for one seed before the generator gives up.
GORGE_LAYOUT_ATTEMPTS = 20


class MarsMapGenerator:
    """Generate natural, seeded Martian terrain with a persistent route network."""

    def __init__(
        self,
        width,
        height,
        seed=None,
        *,
        safe_coverage=0.58,
        hazard_density=0.38,
        dune_density=0.16,
        boulder_density=0.07,
        sharp_rock_density=0.10,
        topographic_variation=1.0,
        slope_intensity=0.75,
        cell_m=50.0,
        gorges_enabled=False,
        gorge_extent="full",
        gorge_length_fraction=0.6,
        gorge_trunk_count=1,
        gorge_meander=0.5,
        gorge_branch_probability=0.5,
        gorge_max_branch_depth=2,
        gorge_trunk_width=3,
        gorge_branch_width=2,
        gorge_wall_thickness=1,
        gorge_wall_slope_deg=36.0,
        gorge_depth_m=None,
        gorge_depth_variation=0.10,
        gorge_ramp_spacing=14,
        gorge_ramp_width=2,
        gorge_ramp_max_slope_deg=14.0,
        gorge_ramp_geometry="gradual",
        gorge_min_separation=3,
        gorge_max_area_fraction=0.35,
        gorge_floor_sand_bias=1.5,
        gorge_floor_boulder_bias=1.3,
    ):
        if width <= 0 or height <= 0:
            raise ValueError("Generator dimensions must be positive")
        for name, value in (
            ("safe_coverage", safe_coverage),
            ("hazard_density", hazard_density),
            ("dune_density", dune_density),
            ("boulder_density", boulder_density),
            ("sharp_rock_density", sharp_rock_density),
            ("topographic_variation", topographic_variation),
            ("slope_intensity", slope_intensity),
        ):
            if not math.isfinite(value) or value < 0:
                raise ValueError(f"{name} must be finite and >= 0")
        if not 0.0 <= safe_coverage <= 1.0:
            raise ValueError("safe_coverage must be between 0 and 1")
        if not 0.0 <= hazard_density <= 1.0:
            raise ValueError("hazard_density must be between 0 and 1")

        self.width = int(width)
        self.height = int(height)
        self.seed = int(seed) if seed is not None else random.SystemRandom().randint(0, 2**31 - 1)
        self.safe_coverage = float(safe_coverage)
        self.hazard_density = float(hazard_density)
        self.dune_density = float(dune_density)
        self.boulder_density = float(boulder_density)
        self.sharp_rock_density = float(sharp_rock_density)
        self.topographic_variation = float(topographic_variation)
        self.slope_intensity = float(slope_intensity)
        self.rng = random.Random(self.seed)
        self.cell_m = float(cell_m)
        self.gorges_enabled = bool(gorges_enabled)
        self.gorge_extent = str(gorge_extent)
        self.gorge_length_fraction = float(gorge_length_fraction)
        self.gorge_trunk_count = int(gorge_trunk_count)
        self.gorge_meander = float(gorge_meander)
        self.gorge_branch_probability = float(gorge_branch_probability)
        self.gorge_max_branch_depth = int(gorge_max_branch_depth)
        self.gorge_trunk_width = int(gorge_trunk_width)
        self.gorge_branch_width = int(gorge_branch_width)
        self.gorge_wall_thickness = int(gorge_wall_thickness)
        self.gorge_wall_slope_deg = float(gorge_wall_slope_deg)
        self.gorge_depth_m = None if gorge_depth_m is None else float(gorge_depth_m)
        self.gorge_depth_variation = float(gorge_depth_variation)
        self.gorge_ramp_spacing = int(gorge_ramp_spacing)
        self.gorge_ramp_width = int(gorge_ramp_width)
        self.gorge_ramp_max_slope_deg = float(gorge_ramp_max_slope_deg)
        self.gorge_ramp_geometry = str(gorge_ramp_geometry)
        self.gorge_min_separation = int(gorge_min_separation)
        self.gorge_max_area_fraction = float(gorge_max_area_fraction)
        self.gorge_floor_sand_bias = float(gorge_floor_sand_bias)
        self.gorge_floor_boulder_bias = float(gorge_floor_boulder_bias)
        self.gorge_delta_m = np.zeros((self.width, self.height), dtype=float)
        self.gorge_report = {
            "enabled": self.gorges_enabled,
            "role_counts": {"plateau": self.width * self.height, "wall": 0, "floor": 0, "ramp": 0},
        }

        if self.gorges_enabled:
            if self.width < 16 or self.height < 16:
                raise ValueError("Gorge generation requires a map at least 16x16 cells")
            if gorge_extent not in ("full", "partial"):
                raise ValueError("gorge_extent must be 'full' or 'partial'")
            if not 0.0 <= gorge_meander <= 1.0:
                raise ValueError("gorge_meander must be in [0, 1]")
            if not 0.0 <= gorge_branch_probability <= 1.0:
                raise ValueError("gorge_branch_probability must be in [0, 1]")
            if not 2 <= gorge_trunk_width <= 5:
                raise ValueError("gorge_trunk_width must be in [2, 5]")
            if not 1 <= gorge_branch_width <= 3:
                raise ValueError("gorge_branch_width must be in [1, 3]")
            if not 1 <= gorge_wall_thickness <= 3:
                raise ValueError("gorge_wall_thickness must be in [1, 3]")
            if not 30.0 <= gorge_wall_slope_deg <= 42.0:
                raise ValueError("gorge_wall_slope_deg must be in [30, 42]")
            if gorge_depth_m is not None and gorge_depth_m < 20.0:
                raise ValueError("gorge_depth_m must be >= 20")
            if not 0.0 <= gorge_ramp_max_slope_deg <= 18.0:
                raise ValueError("gorge_ramp_max_slope_deg must be in [0, 18]")
            if gorge_ramp_geometry not in ("gradual", "compact"):
                raise ValueError("gorge_ramp_geometry must be 'gradual' or 'compact'")

        self.broad_noise = PerlinNoise(octaves=3, seed=self.seed)
        self.detail_noise = PerlinNoise(octaves=7, seed=self.seed + 101)
        self.warp_noise_x = PerlinNoise(octaves=2, seed=self.seed + 202)
        self.warp_noise_y = PerlinNoise(octaves=2, seed=self.seed + 303)
        self.dune_noise = PerlinNoise(octaves=5, seed=self.seed + 404)
        self.rock_noise = PerlinNoise(octaves=8, seed=self.seed + 505)
        self.dust_noise = PerlinNoise(octaves=4, seed=self.seed + 606)
        if self.gorges_enabled:
            self.gorge_rng = random.Random(self.seed + 707)
            self.gorge_noise = PerlinNoise(octaves=3, seed=self.seed + 808)

    def _neighbours(self, x, y):
        offsets = (
            ((-1, 0), (1, 0), (0, -1), (0, 1), (-1, -1), (1, -1))
            if x & 1
            else ((-1, 0), (1, 0), (0, -1), (0, 1), (-1, 1), (1, 1))
        )
        return [
            (x + dx, y + dy)
            for dx, dy in offsets
            if 0 <= x + dx < self.width and 0 <= y + dy < self.height
        ]

    def generate_topography(self):
        elevation = np.zeros((self.width, self.height), dtype=float)
        crater_field = np.zeros((self.width, self.height), dtype=float)
        ridge_field = np.zeros((self.width, self.height), dtype=float)

        crater_count = max(4, round((self.width * self.height) / 650))
        ridge_count = max(3, round((self.width * self.height) / 700))

        features = []
        for _ in range(crater_count):
            cx = self.rng.randint(2, max(2, self.width - 3))
            cy = self.rng.randint(2, max(2, self.height - 3))
            radius = self.rng.uniform(2.2, 5.5)
            depth = self.rng.uniform(0.20, 0.48)
            features.append((cx, cy, radius, depth))

        for cx, cy, radius, depth in features:
            for x in range(self.width):
                for y in range(self.height):
                    distance = math.hypot(x - cx, y - cy)
                    ring = math.exp(-((distance - radius * 0.72) ** 2) / (2 * (radius * 0.25) ** 2))
                    depression = math.exp(-(distance ** 2) / (2 * (radius * 0.70) ** 2))
                    crater_field[x, y] = max(crater_field[x, y], ring)
                    elevation[x, y] -= depth * depression

        for _ in range(ridge_count):
            cx = self.rng.randint(3, max(3, self.width - 4))
            cy = self.rng.randint(3, max(3, self.height - 4))
            angle = self.rng.uniform(0.0, math.pi)
            length = self.rng.uniform(6.0, max(6.0, min(self.width, self.height) * 0.45))
            width = self.rng.uniform(1.2, 3.2)
            dx_axis, dy_axis = math.cos(angle), math.sin(angle)
            nx_axis, ny_axis = -dy_axis, dx_axis
            for x in range(self.width):
                for y in range(self.height):
                    dx, dy = x - cx, y - cy
                    along = dx * dx_axis + dy * dy_axis
                    across = dx * nx_axis + dy * ny_axis
                    if abs(along) <= length:
                        ridge = math.exp(-(across ** 2) / (2 * width ** 2))
                        ridge *= max(0.0, 1.0 - (abs(along) / length) ** 2)
                        ridge_field[x, y] = max(ridge_field[x, y], ridge)
                        elevation[x, y] += 0.25 * ridge

        for x in range(self.width):
            for y in range(self.height):
                wx = x / max(1, self.width - 1)
                wy = y / max(1, self.height - 1)
                warped_x = wx + 0.10 * self.warp_noise_x([wx, wy])
                warped_y = wy + 0.10 * self.warp_noise_y([wx, wy])
                broad = self.broad_noise([warped_x, warped_y])
                detail = self.detail_noise([wx * 2.0, wy * 2.0])
                elevation[x, y] += (
                    broad * 0.48
                    + 0.10 * detail
                    + 0.28 * ridge_field[x, y]
                    - 0.18 * crater_field[x, y]
                ) * self.topographic_variation

        elevation -= float(np.mean(elevation))
        elevation = np.clip(elevation, -1.5, 1.5)
        self.base_elevation = np.array(elevation, copy=True, dtype=np.float64)

        crater_field = np.clip(crater_field, 0.0, 1.0)
        ridge_field = np.clip(ridge_field, 0.0, 1.0)
        self.crater_field = crater_field
        self.ridge_field = ridge_field

        raw_slope = np.zeros_like(elevation)
        for x in range(self.width):
            for y in range(self.height):
                wx = x / max(1, self.width - 1)
                wy = y / max(1, self.height - 1)
                gradient_x = (
                    elevation[min(self.width - 1, x + 1), y]
                    - elevation[max(0, x - 1), y]
                )
                gradient_y = (
                    elevation[x, min(self.height - 1, y + 1)]
                    - elevation[x, max(0, y - 1)]
                )
                geological_transition = crater_field[x, y] + ridge_field[x, y]
                base_slope = math.sqrt(gradient_x ** 2 + gradient_y ** 2) * 18.0
                structure_slope = geological_transition * 34.0
                raw_slope[x, y] = min(
                    42.0,
                    (base_slope + structure_slope) * self.slope_intensity,
                )

        if self.gorges_enabled:
            scaled_width = min(
                self.gorge_trunk_width,
                max(2, min(5, round(self.gorge_trunk_width * min(self.width, self.height) / 30))),
            )
            scaled_branch_width = min(
                self.gorge_branch_width,
                max(1, min(3, round(self.gorge_branch_width * min(self.width, self.height) / 30))),
            )
            scaled_wall_thickness = self.gorge_wall_thickness
            if min(self.width, self.height) >= 16:
                scaled_spacing = max(
                    1,
                    round(self.gorge_ramp_spacing * min(self.width, self.height) / 50),
                )
            else:
                scaled_spacing = self.gorge_ramp_spacing

            derived_depth = (
                (scaled_wall_thickness + 1)
                * self.cell_m
                * math.tan(math.radians(self.gorge_wall_slope_deg))
            )
            depth_m = derived_depth if self.gorge_depth_m is None else float(self.gorge_depth_m)
            if depth_m > derived_depth:
                while (
                    (scaled_wall_thickness + 1)
                    * self.cell_m
                    * math.tan(math.radians(self.gorge_wall_slope_deg))
                    < depth_m
                    and scaled_wall_thickness < 3
                ):
                    scaled_wall_thickness += 1
                derived_depth = (
                    (scaled_wall_thickness + 1)
                    * self.cell_m
                    * math.tan(math.radians(self.gorge_wall_slope_deg))
                )

            params = GorgeParams(
                extent=self.gorge_extent,
                length_fraction=self.gorge_length_fraction,
                trunk_count=self.gorge_trunk_count,
                meander=self.gorge_meander,
                branch_probability=self.gorge_branch_probability,
                max_branch_depth=self.gorge_max_branch_depth,
                trunk_width=scaled_width,
                branch_width=scaled_branch_width,
                wall_thickness=scaled_wall_thickness,
                min_separation=self.gorge_min_separation,
                max_area_fraction=self.gorge_max_area_fraction,
                ramp_spacing=scaled_spacing,
                ramp_width=self.gorge_ramp_width,
                ramp_geometry=self.gorge_ramp_geometry,
            )
            self._base_slope = np.array(raw_slope, copy=True)
            # Some layouts cannot be finished: two ramps side by side end at different
            # heights, or a plateau has no room for a ramp. The next layout continues
            # the random stream of the seed, so a seed still gives one map.
            for attempt in range(1, GORGE_LAYOUT_ATTEMPTS + 1):
                if getattr(self, "gorge_layout", None) is None:
                    self.gorge_layout = build_gorge_layout(
                        self.width,
                        self.height,
                        params,
                        self.gorge_rng,
                        gorges_neighbours,
                        self.gorge_noise,
                        d=self.cell_m,
                    )
                layout = self.gorge_layout
                try:
                    final_height_m, raw_slope = compose_gorge_heights(
                        self,
                        layout,
                        self.base_elevation,
                        depth_m,
                        scaled_wall_thickness,
                    )
                    break
                except GorgeLayoutError:
                    if attempt == GORGE_LAYOUT_ATTEMPTS:
                        raise
                    self.gorge_layout = None
            layout.report["layout_attempts"] = attempt
            self.final_height_m = np.array(final_height_m, copy=True, dtype=np.float64)
            self.gorge_delta_m = self.final_height_m - (
                self.base_elevation * ELEVATION_UNIT_M
            )
            self.gorge_report = layout.report
            elevation = self.final_height_m / ELEVATION_UNIT_M
            return elevation, raw_slope

        return elevation, raw_slope

    def _safe_corridors(self):
        safe = np.zeros((self.width, self.height), dtype=bool)
        protected = set()

        horizontal_count = 3 if min(self.width, self.height) >= 24 else 2
        for index in range(horizontal_count):
            phase = self.rng.uniform(0.0, 2 * math.pi)
            amplitude = self.rng.uniform(0.12, 0.22)
            center = (index + 1) / (horizontal_count + 1) * self.height
            width = self.rng.randint(2, 4)
            frequency = self.rng.uniform(1.0, 2.4)
            for x in range(self.width):
                curve = center + math.sin(
                    2 * math.pi * frequency * x / max(1, self.width)
                    + phase
                ) * amplitude * self.height
                for y in range(self.height):
                    if abs(y - curve) <= width:
                        safe[x, y] = True
                protected.add((x, min(self.height - 1, max(0, round(curve)))))

        vertical_count = 3 if min(self.width, self.height) >= 24 else 2
        for index in range(vertical_count):
            phase = self.rng.uniform(0.0, 2 * math.pi)
            center = (index + 1) / (vertical_count + 1) * self.width
            width = self.rng.randint(2, 4)
            frequency = self.rng.uniform(1.0, 2.2)
            for y in range(self.height):
                curve = center + math.sin(
                    2 * math.pi * frequency * y / max(1, self.height)
                    + phase
                ) * 0.12 * self.width
                for x in range(self.width):
                    if abs(x - curve) <= width:
                        safe[x, y] = True
                protected.add((min(self.width - 1, max(0, round(curve))), y))

        target = round(self.width * self.height * self.safe_coverage)
        candidates = []
        for x in range(self.width):
            for y in range(self.height):
                if not safe[x, y]:
                    wx = x / max(1, self.width - 1)
                    wy = y / max(1, self.height - 1)
                    network = self.broad_noise([wx * 1.6 + 0.2, wy * 1.6])
                    detail = self.detail_noise([wx * 4.0, wy * 4.0])
                    candidates.append((network + 0.30 * detail, x, y))
        candidates.sort(reverse=True)
        current = int(safe.sum())
        for _, x, y in candidates[:max(0, target - current)]:
            safe[x, y] = True
        if int(safe.sum()) > target:
            removable = [
                (x, y)
                for x in range(self.width)
                for y in range(self.height)
                if safe[x, y] and (x, y) not in protected
            ]
            self.rng.shuffle(removable)
            for x, y in removable[: int(safe.sum()) - target]:
                safe[x, y] = False
        return safe

    def _cluster_field(self, density, radius_range, octaves_noise):
        field = np.zeros((self.width, self.height), dtype=float)
        count = max(7, round((self.width * self.height) * density / 20))
        for _ in range(count):
            cx = self.rng.randint(0, self.width - 1)
            cy = self.rng.randint(0, self.height - 1)
            radius = self.rng.uniform(*radius_range)
            strength = self.rng.uniform(0.7, 1.0)
            for x in range(max(0, int(cx - radius)), min(self.width, int(cx + radius + 1))):
                for y in range(max(0, int(cy - radius)), min(self.height, int(cy + radius + 1))):
                    distance = math.hypot(x - cx, y - cy)
                    if distance <= radius:
                        influence = (1.0 - distance / radius) ** 1.5 * strength
                        wx = x / max(1, self.width - 1)
                        wy = y / max(1, self.height - 1)
                        field[x, y] = max(field[x, y], influence * (0.75 + 0.25 * octaves_noise([wx, wy])))
        return field

    def _bfs_component(self, blocked):
        start = (0, 0)
        if blocked[start]:
            for y in range(self.height):
                if not blocked[(0, y)]:
                    start = (0, y)
                    break
            else:
                return set()
        seen = {start}
        queue = [start]
        for x, y in queue:
            for nx, ny in self._neighbours(x, y):
                if not blocked[nx, ny] and (nx, ny) not in seen:
                    seen.add((nx, ny))
                    queue.append((nx, ny))
        return seen

    def _can_cross(self, blocked, horizontal=True):
        if horizontal:
            starts = [(0, y) for y in range(self.height) if not blocked[0, y]]
            goals = {(self.width - 1, y) for y in range(self.height)}
        else:
            starts = [(x, 0) for x in range(self.width) if not blocked[x, 0]]
            goals = {(x, self.height - 1) for x in range(self.width)}
        queue = list(starts)
        seen = set(starts)
        for x, y in queue:
            if (x, y) in goals:
                return True
            for nx, ny in self._neighbours(x, y):
                if not blocked[nx, ny] and (nx, ny) not in seen:
                    seen.add((nx, ny))
                    queue.append((nx, ny))
        return False

    def _gorge_crossing_path(self, roles, horizontal=True):
        if horizontal:
            starts = [(0, y) for y in range(self.height) if roles[0, y] != 1]
            goals = {(self.width - 1, y) for y in range(self.height)}
        else:
            starts = [(x, 0) for x in range(self.width) if roles[x, 0] != 1]
            goals = {(x, self.height - 1) for x in range(self.width)}
        queue = deque(starts)
        parent = {position: None for position in starts}
        endpoint = None
        while queue:
            position = queue.popleft()
            if position in goals:
                endpoint = position
                break
            for neighbor in self._neighbours(*position):
                if roles[neighbor] == 1 or neighbor in parent:
                    continue
                parent[neighbor] = position
                queue.append(neighbor)
        if endpoint is None:
            return None
        path = []
        while endpoint is not None:
            path.append(endpoint)
            endpoint = parent[endpoint]
        return list(reversed(path))

    def _ensure_crossings(self, blocked):
        paths = (
            [
                (x, round((self.height - 1) * (0.24 + 0.12 * math.sin(x / 3.7 + 0.4))))
                for x in range(self.width)
            ],
            [
                (x, round((self.height - 1) * (0.76 + 0.10 * math.sin(x / 4.6 + 2.1))))
                for x in range(self.width)
            ],
        )
        for path in paths:
            for x, y in path:
                blocked[x, y] = False
                if y + 1 < self.height and (x + y) % 5 == 0:
                    blocked[x, y + 1] = False

        vertical_phase = self.rng.uniform(0.0, math.pi)
        for y in range(self.height):
            x = round(
                (self.width - 1)
                * (0.50 + 0.16 * math.sin(y / 5.5 + vertical_phase))
            )
            blocked[x, y] = False

        if not self._can_cross(blocked, True):
            for y in range(self.height):
                blocked[self.width // 2, y] = False
        if not self._can_cross(blocked, False):
            for x in range(self.width):
                blocked[x, self.height // 2] = False

    def assign_terrain_classes(self, model, elevation_map, slope_map):
        safe = self._safe_corridors()
        crater_field = getattr(
            self,
            "crater_field",
            np.zeros((self.width, self.height), dtype=float),
        )
        ridge_field = getattr(
            self,
            "ridge_field",
            np.zeros((self.width, self.height), dtype=float),
        )

        boulder_field = self._cluster_field(
            self.boulder_density,
            (2.0, 5.8),
            self.rock_noise,
        )
        ventifact_field = self._cluster_field(
            self.sharp_rock_density,
            (1.5, 4.2),
            self.rock_noise,
        )

        dune_field = np.zeros((self.width, self.height), dtype=float)
        for x in range(self.width):
            for y in range(self.height):
                wx = x / max(1, self.width - 1)
                wy = y / max(1, self.height - 1)
                rotated = wx * 0.70 + wy * 0.35
                dune_field[x, y] = self.dune_noise([rotated * 3.0, wy * 7.0])
        dune_field = (dune_field - dune_field.min()) / max(1e-6, dune_field.max() - dune_field.min())

        dust_field = np.zeros((self.width, self.height), dtype=float)
        for x in range(self.width):
            for y in range(self.height):
                wx = x / max(1, self.width - 1)
                wy = y / max(1, self.height - 1)
                dust_field[x, y] = self.dust_noise([wx * 1.5, wy * 1.5])

        terrain_type = np.full((self.width, self.height), "SafeRegolith", dtype=object)
        base_elevation = elevation_map
        if self.gorges_enabled:
            base_elevation = getattr(
                self,
                "base_elevation",
                elevation_map,
            )
            if getattr(self, "gorge_layout", None) is None:
                scaled_width = min(
                    self.gorge_trunk_width,
                    max(2, min(5, round(self.gorge_trunk_width * min(self.width, self.height) / 30))),
                )
                params = GorgeParams(
                    extent=self.gorge_extent,
                    length_fraction=self.gorge_length_fraction,
                    trunk_count=self.gorge_trunk_count,
                    meander=self.gorge_meander,
                    branch_probability=self.gorge_branch_probability,
                    max_branch_depth=self.gorge_max_branch_depth,
                    trunk_width=scaled_width,
                    branch_width=self.gorge_branch_width,
                    wall_thickness=self.gorge_wall_thickness,
                    min_separation=self.gorge_min_separation,
                    max_area_fraction=self.gorge_max_area_fraction,
                    ramp_spacing=self.gorge_ramp_spacing,
                    ramp_width=self.gorge_ramp_width,
                    ramp_geometry=self.gorge_ramp_geometry,
                )
                self.gorge_layout = build_gorge_layout(
                    self.width,
                    self.height,
                    params,
                    self.gorge_rng,
                    gorges_neighbours,
                    self.gorge_noise,
                    d=self.cell_m,
                )

        for x in range(self.width):
            for y in range(self.height):
                z = base_elevation[x, y]
                slope = slope_map[x, y]
                if safe[x, y]:
                    terrain_type[x, y] = "SafeRegolith"
                    continue

                random_threshold = self.rng.random()
                hazard_gate = random_threshold < self.hazard_density
                structure_field = max(ridge_field[x, y], crater_field[x, y])

                if hazard_gate and boulder_field[x, y] > 0.04:
                    terrain_type[x, y] = "Boulders"
                elif hazard_gate and ventifact_field[x, y] > 0.12 and slope < 36.0:
                    terrain_type[x, y] = "Ventifacts"
                elif (
                    hazard_gate
                    and z < 0.05
                    and dune_field[x, y] > max(0.70, 0.76 - self.dune_density)
                ):
                    terrain_type[x, y] = "LooseSand"
                elif (
                    hazard_gate
                    and structure_field > 0.35
                    and z < 0.15
                    and self.rng.random() < 0.32
                ):
                    terrain_type[x, y] = "DeepShadow"
                elif (
                    hazard_gate
                    and (
                        slope >= 10.0
                        or structure_field > 0.28
                        or (z > 0.20 and ridge_field[x, y] > 0.18)
                    )
                ):
                    terrain_type[x, y] = "SteepSlope"
                elif (
                    hazard_gate
                    and z < 0.05
                    and (
                        crater_field[x, y] > 0.10
                        or ridge_field[x, y] > 0.12
                    )
                ):
                    terrain_type[x, y] = "DeepShadow"
                else:
                    if (
                        z < 0.05
                        and dune_field[x, y] >= 0.68
                        and dune_field[x, y] >= ventifact_field[x, y]
                    ):
                        terrain_type[x, y] = "LooseSand"
                    elif ventifact_field[x, y] >= max(0.08, boulder_field[x, y]):
                        terrain_type[x, y] = "Ventifacts"
                    elif boulder_field[x, y] >= 0.03:
                        terrain_type[x, y] = "Boulders"
                    elif structure_field >= 0.25:
                        terrain_type[x, y] = "SteepSlope"
                    elif z < -0.05 and (crater_field[x, y] >= 0.08 or ridge_field[x, y] >= 0.08):
                        terrain_type[x, y] = "DeepShadow"
                    else:
                        terrain_type[x, y] = "Ventifacts"

        blocked = np.zeros((self.width, self.height), dtype=bool)
        for x in range(self.width):
            for y in range(self.height):
                if terrain_type[x, y] == "Boulders":
                    blocked[x, y] = True
        original_boulders = blocked.copy()
        self._ensure_crossings(blocked)
        for x in range(self.width):
            for y in range(self.height):
                if (
                    original_boulders[x, y]
                    and blocked[x, y] is False
                    and terrain_type[x, y] == "Boulders"
                ):
                    terrain_type[x, y] = (
                        "LooseSand"
                        if self.rng.random() < 0.35
                        else "Ventifacts"
                    )

        # Shadowed cells sit on the leeward side of ridges and crater rims.
        for x in range(self.width):
            for y in range(1, self.height):
                if (
                    terrain_type[x, y] == "SteepSlope"
                    and base_elevation[x, y - 1] < base_elevation[x, y] - 0.05
                    and self.rng.random() < 0.45
                ):
                    terrain_type[x, y - 1] = "DeepShadow"

        # Dust is a localized overlay, never a replacement for the terrain network.
        for x in range(self.width):
            for y in range(self.height):
                if (
                    terrain_type[x, y] not in ("Boulders", "SteepSlope")
                    and not safe[x, y]
                    and dust_field[x, y] > 0.32
                ):
                    terrain_type[x, y] = "DustStorm"

        repairs = 0
        if self.gorges_enabled:
            layout = self.gorge_layout
            floor_positions = {
                (x, y)
                for x in range(self.width)
                for y in range(self.height)
                if layout.role[x, y] == 2
            }
            wall_positions = {
                (x, y)
                for x in range(self.width)
                for y in range(self.height)
                if layout.role[x, y] == 1
            }
            ramp_positions = {
                (x, y)
                for x in range(self.width)
                for y in range(self.height)
                if layout.role[x, y] == 3
            }

            for x, y in wall_positions:
                terrain_type[x, y] = "SteepSlope"
            for x, y in ramp_positions:
                terrain_type[x, y] = "SafeRegolith"

            for x, y in floor_positions:
                adjacent_wall = any(
                    layout.role[nx, ny] == 1
                    for nx, ny in self._neighbours(x, y)
                )
                if terrain_type[x, y] == "SteepSlope":
                    terrain_type[x, y] = (
                        "LooseSand" if self.gorge_rng.random() < 0.35
                        else "Ventifacts"
                    )
                wx = x / max(1, self.width - 1)
                wy = y / max(1, self.height - 1)
                sand = 0.5 * (self.dune_noise([wx * 3.0, wy * 7.0]) + 1.0)
                if sand > 0.58 and self.gorge_rng.random() < min(
                    0.95,
                    0.35 * self.gorge_floor_sand_bias,
                ):
                    terrain_type[x, y] = "LooseSand"
                if (
                    adjacent_wall
                    and self.gorge_rng.random() < min(
                        0.95,
                        0.30 * self.gorge_floor_boulder_bias,
                    )
                ):
                    terrain_type[x, y] = "Boulders"
                if (
                    adjacent_wall
                    and self.gorge_rng.random() < 0.45
                    and terrain_type[x, y] not in ("Boulders",)
                ):
                    terrain_type[x, y] = "DeepShadow"

            # Ramp aprons stay traversable.
            for x, y in ramp_positions:
                for nx, ny in self._neighbours(x, y):
                    if (
                        layout.role[nx, ny] in (0, 2)
                        and terrain_type[nx, ny] in ("Boulders", "SteepSlope")
                    ):
                        terrain_type[nx, ny] = (
                            "LooseSand"
                            if self.gorge_rng.random() < 0.35
                            else "Ventifacts"
                        )
                        repairs += 1

            # Convert blocked cells on the floor network using deterministic 0-1 BFS.
            floor_targets = sorted(floor_positions)
            if floor_targets:
                start = floor_targets[0]
                distance = {start: 0}
                queue = deque([start])
                while queue:
                    position = queue.popleft()
                    if position not in floor_positions:
                        continue
                    for neighbor in self._neighbours(*position):
                        if neighbor not in floor_positions:
                            continue
                        cost = (
                            1
                            if terrain_type[neighbor] in ("Boulders", "SteepSlope")
                            else 0
                        )
                        candidate = distance[position] + cost
                        if candidate < distance.get(neighbor, 10**9):
                            distance[neighbor] = candidate
                            if cost:
                                queue.appendleft(neighbor)
                            else:
                                queue.append(neighbor)
                for position in floor_targets:
                    if position not in distance or terrain_type[position] in ("Boulders", "SteepSlope"):
                        terrain_type[position] = (
                            "LooseSand"
                            if self.gorge_rng.random() < 0.35
                            else "Ventifacts"
                        )
                        repairs += 1

            # Ensure ramp cells are traversable.
            for x, y in ramp_positions:
                if terrain_type[x, y] in ("Boulders", "SteepSlope"):
                    terrain_type[x, y] = "SafeRegolith"
                    repairs += 1

            blocked = np.array([
                [
                    terrain_type[x, y] in ("Boulders", "SteepSlope")
                    for y in range(self.height)
                ]
                for x in range(self.width)
            ], dtype=bool)
            for horizontal in (True, False):
                if self._can_cross(blocked, horizontal):
                    continue
                path = self._gorge_crossing_path(layout.role, horizontal)
                if path is None:
                    continue
                for x, y in path:
                    if terrain_type[x, y] in ("Boulders", "SteepSlope"):
                        terrain_type[x, y] = "Ventifacts"
                        blocked[x, y] = False
                        repairs += 1

            floor_reachable = 0
            floor_total = len(floor_positions)
            if floor_total:
                blocked_mask = {
                    (x, y)
                    for x in range(self.width)
                    for y in range(self.height)
                    if terrain_type[x, y] in ("Boulders", "SteepSlope")
                }
                seen = set(floor_positions)
                queue = deque(sorted(floor_positions))
                while queue:
                    position = queue.popleft()
                    if position in floor_positions:
                        floor_reachable += 1
                    for neighbor in self._neighbours(*position):
                        if neighbor not in blocked_mask and neighbor not in seen:
                            seen.add(neighbor)
                            queue.append(neighbor)

            pass_a = all(
                position in seen
                for position in floor_positions
            ) if floor_positions else True
            pass_b = all(
                terrain_type[x, y] not in ("Boulders", "SteepSlope")
                for x, y in ramp_positions
            )
            pass_c = bool(ramp_positions)
            report = getattr(self.gorge_layout, "report", {})
            report.update({
                "repairs": int(repairs),
                "checks": {
                    "a_floor_component": bool(pass_a),
                    "b_ramps_traversable": bool(pass_b),
                    "c_plateau_ramps": bool(pass_c),
                    "d_horizontal": bool(self._can_cross(blocked, True)),
                    "d_vertical": bool(self._can_cross(blocked, False)),
                },
                "region_reachable_floor_fraction": (
                    floor_reachable / floor_total if floor_total else 1.0
                ),
            })
            self.gorge_report = report

        terrain_agents = []
        uid_counter = 10000
        classes = {
            "SafeRegolith": SafeRegolith,
            "Boulders": Boulders,
            "LooseSand": LooseSand,
            "Ventifacts": Ventifacts,
            "SteepSlope": SteepSlope,
            "DeepShadow": DeepShadow,
            "DustStorm": DustStorm,
        }
        for x in range(self.width):
            for y in range(self.height):
                cls = classes[terrain_type[x, y]]
                patch = cls(
                    uid_counter,
                    model,
                    float(elevation_map[x, y]),
                    float(slope_map[x, y]),
                )
                terrain_agents.append(((x, y), patch))
                uid_counter += 1

        return terrain_agents
