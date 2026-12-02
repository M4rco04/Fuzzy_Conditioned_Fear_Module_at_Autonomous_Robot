import test from "node:test";
import assert from "node:assert/strict";
import { surfaceSampleCoordinates } from "../RoverSurfaceSampling.js";

test("gorge samples preserve interpolated positions while legacy maps round", () => {
  const gorge = { gorge_role: [0] };
  const legacy = {};

  assert.deepEqual(surfaceSampleCoordinates(gorge, 0.5, 1.25), [0.5, 1.25]);
  assert.deepEqual(surfaceSampleCoordinates(legacy, 0.5, 1.25), [1, 1]);
});
