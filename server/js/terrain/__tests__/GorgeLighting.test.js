import test from "node:test";
import assert from "node:assert/strict";
import {
  brightnessForNormal,
  depthDarkeningFor,
  depthTint,
  GORGE_DEPTH_DARKENING,
  GORGE_FLOOR_FILL_INTENSITY,
  GORGE_FLOOR_FILL_LAYER,
  GORGE_FILL_INTENSITY,
  GORGE_FILL_LAYER,
  gorgeFillLayersForClass,
  lightDebugModeFor,
  sceneLightingPlan,
  UNIFORM_GORGE_AMBIENT_INTENSITY,
} from "../GorgeLighting.js";

test("gorge lighting restores the original rig and scopes fill to a wall layer", () => {
  const plan = sceneLightingPlan(true);
  assert.equal(GORGE_FILL_INTENSITY, 1.5);
  assert.equal(plan.shadowMapEnabled, false);
  assert.equal(plan.shadowMapType, null);
  assert.equal(plan.fog, false);
  assert.deepEqual(plan.lights.slice(0, 2), [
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
      castShadow: false,
    },
  ]);
  assert.deepEqual(plan.lights[2], {
    type: "ambient",
    color: 0xffffff,
    intensity: 1.5,
    layer: GORGE_FILL_LAYER,
  });
  assert.deepEqual(plan.lights[3], {
    type: "ambient",
    color: 0xffffff,
    intensity: GORGE_FLOOR_FILL_INTENSITY,
    layer: GORGE_FLOOR_FILL_LAYER,
  });
  assert.equal(sceneLightingPlan(true, {
    fillIntensity: 0,
    floorFillIntensity: 0,
  }).lights.length, 2);
});

test("optional ambient fill is scoped to gorge mesh layers", () => {
  const plan = sceneLightingPlan(true, {
    fillIntensity: 0.3,
    floorFillIntensity: 0,
  });
  assert.deepEqual(plan.lights[2], {
    type: "ambient",
    color: 0xffffff,
    intensity: 0.3,
    layer: GORGE_FILL_LAYER,
  });
  assert.equal(plan.lights[1].intensity, 3);
});

test("gorge mesh fill layers follow terrain roles", () => {
  const terrain = {
    height: 2,
    gorge_role: [1, 2, 3, 0],
    cells: [
      { x: 0, y: 0, type: "SteepSlope" },
      { x: 0, y: 1, type: "LooseSand" },
      { x: 1, y: 0, type: "SafeRegolith" },
      { x: 1, y: 1, type: "Crater" },
    ],
  };
  assert.deepEqual(gorgeFillLayersForClass(terrain, "SteepSlope"), [GORGE_FILL_LAYER]);
  assert.deepEqual(gorgeFillLayersForClass(terrain, "LooseSand"), [GORGE_FLOOR_FILL_LAYER]);
  assert.deepEqual(gorgeFillLayersForClass(terrain, "SafeRegolith"), [GORGE_FLOOR_FILL_LAYER]);
  assert.deepEqual(gorgeFillLayersForClass(terrain, "Crater"), []);
});

test("non-gorge lighting plan preserves the original light and shadow settings", () => {
  assert.deepEqual(sceneLightingPlan(false), {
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
  });
});

test("uniform debug mode reproduces the former single ambient rig", () => {
  assert.deepEqual(sceneLightingPlan(true, { debugMode: "uniform" }), {
    shadowMapEnabled: false,
    shadowMapType: null,
    fog: false,
    lights: [{
      type: "ambient",
      color: 0xffffff,
      intensity: UNIFORM_GORGE_AMBIENT_INTENSITY,
    }],
  });
});

test("depth tint anchors, monotonicity and query overrides", () => {
  assert.equal(GORGE_DEPTH_DARKENING, 0.25);
  assert.equal(depthTint(120, 100), 1);
  assert.equal(depthTint(100, 100), 1);
  assert.equal(depthTint(0, 100), 0.75);
  assert.ok(depthTint(50, 100) > depthTint(0, 100));
  assert.ok(depthTint(50, 100) < depthTint(100, 100));
  assert.equal(depthTint(0, 100, 0), 1);
  assert.equal(depthTint(0, 100, 2), 0.5);
  assert.equal(depthDarkeningFor("?gorgedark=0.15"), 0.15);
  assert.equal(depthDarkeningFor("?gorgedark=-1"), 0);
  assert.equal(depthDarkeningFor("?gorgedark=2"), 0.5);
  assert.equal(depthDarkeningFor("?gorgedark=bad"), GORGE_DEPTH_DARKENING);
});

test("the upper surface brightness reference and tinted floor ratio are numeric", () => {
  const plan = sceneLightingPlan(true);
  const plateau = brightnessForNormal([0, 1, 0], plan);
  const floor = brightnessForNormal([0, 1, 0], plan, depthTint(0, 100));
  assert.ok(plateau > 0);
  assert.ok(Math.abs(floor / plateau - 0.75) < 1e-6);
});

test("all lighting debug modes are gorge-only and query-gated", () => {
  for (const mode of ["albedo", "normals", "uniform", "notint", "tint"]) {
    assert.equal(
      lightDebugModeFor(true, `?map_only=1&lightdebug=${mode}`),
      mode,
    );
    assert.equal(lightDebugModeFor(false, `?lightdebug=${mode}`), null);
  }
  assert.equal(lightDebugModeFor(true, "?lightdebug=shadows"), null);
});
