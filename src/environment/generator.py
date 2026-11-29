import math
import random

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

from src.environment.terrain import (
    Boulders,
    DeepShadow,
    DustStorm,
    LooseSand,
    SafeRegolith,
    SteepSlope,
    Ventifacts,
)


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

        self.broad_noise = PerlinNoise(octaves=3, seed=self.seed)
        self.detail_noise = PerlinNoise(octaves=7, seed=self.seed + 101)
        self.warp_noise_x = PerlinNoise(octaves=2, seed=self.seed + 202)
        self.warp_noise_y = PerlinNoise(octaves=2, seed=self.seed + 303)
        self.dune_noise = PerlinNoise(octaves=5, seed=self.seed + 404)
        self.rock_noise = PerlinNoise(octaves=8, seed=self.seed + 505)
        self.dust_noise = PerlinNoise(octaves=4, seed=self.seed + 606)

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

        for x in range(self.width):
            for y in range(self.height):
                z = elevation_map[x, y]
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
                    and elevation_map[x, y - 1] < elevation_map[x, y] - 0.05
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
