import test from "node:test";
import assert from "node:assert/strict";
import {
  automaticReliefBoost,
  clampReliefBoost,
  displayHeightM,
  PLATEAU_RELIEF_TARGET_UNITS,
  reliefBoostForTerrain,
} from "../ReliefBoost.js";

test("display-height transform is continuous, monotone and identity below the plateau rim", () => {
  const lowestPlateauHeightM = 100;
  assert.equal(displayHeightM(0, lowestPlateauHeightM, 2), 0);
  assert.equal(displayHeightM(100, lowestPlateauHeightM, 2), 100);
  assert.equal(displayHeightM(101, lowestPlateauHeightM, 2), 102);
  assert.equal(displayHeightM(140, lowestPlateauHeightM, 2), 180);

  const transformed = [0, 25, 50, 99, 100, 101, 120, 140].map((height) =>
    displayHeightM(height, lowestPlateauHeightM, 2),
  );
  assert.ok(transformed.every((height, index) =>
    index === 0 || height > transformed[index - 1]
  ));
});

test("automatic boost targets two world units and clamps to the specified range", () => {
  assert.equal(PLATEAU_RELIEF_TARGET_UNITS, 2);
  assert.equal(automaticReliefBoost(1), 2);
  assert.equal(automaticReliefBoost(0.5), 4);
  assert.equal(automaticReliefBoost(4), 1);
  assert.equal(automaticReliefBoost(0), 1);
  assert.equal(clampReliefBoost(0), 1);
  assert.equal(clampReliefBoost(3), 3);
  assert.equal(clampReliefBoost(20), 6);
  assert.equal(clampReliefBoost("bad"), 1);
});

function terrain() {
  return {
    width: 3,
    height: 1,
    view_metres_per_unit: 20,
    gorge_role: [0, 3, 0],
    cells: [
      { x: 0, y: 0, type: "SafeRegolith", height_m: 100 },
      { x: 1, y: 0, type: "SafeRegolith", height_m: 0 },
      { x: 2, y: 0, type: "SafeRegolith", height_m: 140 },
    ],
  };
}

test("automatic and URL-overridden map boosts use plateau heights only", () => {
  const data = terrain();
  const automatic = reliefBoostForTerrain(data);
  assert.equal(automatic.lowestPlateauHeightM, 100);
  assert.equal(automatic.highestPlateauHeightM, 140);
  assert.equal(automatic.plateauRangeUnits, 2);
  assert.equal(automatic.boostFactor, 1);
  assert.equal(reliefBoostForTerrain(data, "?relief=2").boostFactor, 2);
  assert.equal(reliefBoostForTerrain(data, "?relief=0").boostFactor, 1);
  assert.equal(reliefBoostForTerrain(data, "?relief=9").boostFactor, 6);
  assert.equal(reliefBoostForTerrain(data, "?relief=bad").boostFactor, 1);

  const transformed = data.cells.map((cell) =>
    displayHeightM(cell.height_m, automatic.lowestPlateauHeightM, 4),
  );
  assert.equal(Math.min(...transformed), 0);
  assert.ok(transformed.every((height) => height >= 0));
});
