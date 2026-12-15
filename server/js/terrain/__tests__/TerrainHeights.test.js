import test from "node:test";
import assert from "node:assert/strict";
import {
  centeredCellPosition,
  gorgeCubeHeight,
  legacyCubeHeight,
} from "../TerrainHeights.js";

test("gorge cube height uses the shared metre scale and exaggeration", () => {
  assert.equal(gorgeCubeHeight(0, 20, 3), 0);
  assert.equal(gorgeCubeHeight(100, 20, 3), 15);
});

test("cell centres use the same centered unit grid as the gorge mesh", () => {
  assert.deepEqual(centeredCellPosition({ x: 0, y: 0 }, 4, 6), [-1.5, -2.5]);
  assert.deepEqual(centeredCellPosition({ x: 3, y: 5 }, 4, 6), [1.5, 2.5]);
});

test("legacy cube heights remain equal to the existing non-gorge formula", () => {
  const minimum = -1;
  const range = 2;
  assert.deepEqual(
    [-1, 0, 1].map((elevation) => legacyCubeHeight(elevation, minimum, range)),
    [0.15, 1.4, 2.65],
  );
});
