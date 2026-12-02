/**
 * Pure lighting and depth-tint decisions for gorge maps.
 */
export const GORGE_DEPTH_DARKENING = 0.25;
export const GORGE_FILL_INTENSITY = 1.5;
export const GORGE_FLOOR_FILL_INTENSITY = 0.4;
export const GORGE_FILL_LAYER = 1;
export const GORGE_FLOOR_FILL_LAYER = 2;
export const UNIFORM_GORGE_AMBIENT_INTENSITY = Math.PI;

const NON_GORGE_PLAN = {
  shadowMapEnabled: true,
  shadowMapType: "PCFSoftShadowMap",
  fog: false,
  lights: [
    {
      type: "hemisphere",
      skyColor: 0xffe0bf,
      groundColor: 0x202735,
      intensity: 2,
    },
    {
      type: "directional",
      color: 0xffffff,
      intensity: 3,
      position: [10, 20, 10],
      castShadow: true,
      shadow: {
        mapSize: 2048,
        near: 0.1,
        far: 1000,
        bias: -0.0005,
        normalBias: 0.02,
      },
    },
  ],
};

const GORGE_LIGHTS = NON_GORGE_PLAN.lights.map((light) => {
  if (light.type !== "directional") {
    return { ...light };
  }
  const { shadow, ...withoutShadow } = light;
  return { ...withoutShadow, castShadow: false };
});

export function lightDebugModeFor(isGorge, search) {
  if (!isGorge) {
    return null;
  }
  const mode = new URLSearchParams(search).get("lightdebug");
  return ["albedo", "normals", "uniform", "notint", "tint"].includes(mode)
    ? mode
    : null;
}

export function depthDarkeningFor(search) {
  const value = new URLSearchParams(search).get("gorgedark");
  const parsed = value === null ? NaN : Number(value);
  return Number.isFinite(parsed)
    ? Math.max(0, Math.min(0.5, parsed))
    : GORGE_DEPTH_DARKENING;
}

export function gorgeFillLayersForClass(terrain, className) {
  const layers = new Set();
  for (const cell of terrain.cells) {
    if (cell.type !== className) {
      continue;
    }
    const role = terrain.gorge_role[cell.x * terrain.height + cell.y];
    if (role === 1) {
      layers.add(GORGE_FILL_LAYER);
    } else if (role === 2 || role === 3) {
      layers.add(GORGE_FLOOR_FILL_LAYER);
    }
  }
  return [...layers];
}

export function depthTint(heightM, lowestPlateauHeightM, darkening = GORGE_DEPTH_DARKENING) {
  const parsedAmount = Number(darkening);
  const amount = Number.isFinite(parsedAmount)
    ? Math.max(0, Math.min(0.5, parsedAmount))
    : GORGE_DEPTH_DARKENING;
  const t = lowestPlateauHeightM > 0
    ? Math.max(0, Math.min(1, 1 - heightM / lowestPlateauHeightM))
    : heightM < lowestPlateauHeightM ? 1 : 0;
  const smooth = t * t * (3 - 2 * t);
  return 1 - amount * smooth;
}

export function sceneLightingPlan(
  isGorge,
  {
    debugMode = null,
    fillIntensity = GORGE_FILL_INTENSITY,
    floorFillIntensity = GORGE_FLOOR_FILL_INTENSITY,
  } = {},
) {
  if (!isGorge) {
    return structuredClone(NON_GORGE_PLAN);
  }
  if (debugMode === "uniform") {
    return {
      shadowMapEnabled: false,
      shadowMapType: null,
      fog: false,
      lights: [{
        type: "ambient",
        color: 0xffffff,
        intensity: UNIFORM_GORGE_AMBIENT_INTENSITY,
      }],
    };
  }

  const lights = GORGE_LIGHTS.map((light) => ({ ...light }));
  if (fillIntensity > 0) {
    lights.push({
      type: "ambient",
      color: 0xffffff,
      intensity: fillIntensity,
      layer: GORGE_FILL_LAYER,
    });
  }
  if (floorFillIntensity > 0) {
    lights.push({
      type: "ambient",
      color: 0xffffff,
      intensity: floorFillIntensity,
      layer: GORGE_FLOOR_FILL_LAYER,
    });
  }
  return {
    shadowMapEnabled: false,
    shadowMapType: null,
    fog: false,
    lights,
  };
}

function linearChannel(channel) {
  const value = channel / 255;
  return value <= 0.04045
    ? value / 12.92
    : ((value + 0.055) / 1.055) ** 2.4;
}

function linearColor(hex) {
  return [
    linearChannel((hex >> 16) & 0xff),
    linearChannel((hex >> 8) & 0xff),
    linearChannel(hex & 0xff),
  ];
}

export function lightIrradianceForNormal(normal, plan) {
  const length = Math.hypot(...normal) || 1;
  const n = normal.map((component) => component / length);
  const irradiance = [0, 0, 0];

  for (const light of plan.lights) {
    if (light.type === "ambient") {
      const color = linearColor(light.color);
      color.forEach((value, index) => {
        irradiance[index] += value * light.intensity;
      });
    } else if (light.type === "hemisphere") {
      const blend = Math.max(0, Math.min(1, 0.5 * n[1] + 0.5));
      const sky = linearColor(light.skyColor);
      const ground = linearColor(light.groundColor);
      for (let index = 0; index < 3; index += 1) {
        const color = ground[index] * (1 - blend) + sky[index] * blend;
        irradiance[index] += color * light.intensity;
      }
    } else if (light.type === "directional") {
      const positionLength = Math.hypot(...light.position) || 1;
      const cosine = Math.max(
        0,
        n[0] * light.position[0] / positionLength
          + n[1] * light.position[1] / positionLength
          + n[2] * light.position[2] / positionLength,
      );
      const color = linearColor(light.color);
      color.forEach((value, index) => {
        irradiance[index] += value * light.intensity * cosine;
      });
    }
  }
  return irradiance;
}

export function luminance(rgb) {
  return 0.2126 * rgb[0] + 0.7152 * rgb[1] + 0.0722 * rgb[2];
}

export function brightnessForNormal(normal, plan, tint = 1) {
  return luminance(lightIrradianceForNormal(normal, plan)) * tint;
}
