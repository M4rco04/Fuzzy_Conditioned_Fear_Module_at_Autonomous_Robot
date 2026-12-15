import test from "node:test";
import assert from "node:assert/strict";
import { partitionGorgeCells } from "../GorgeCellPartition.js";

function terrain() {
  return {
    width: 2,
    height: 2,
    gorge_role: [0, 2, 1, 3],
    cells: [
      { x: 0, y: 0, type: "SafeRegolith" },
      { x: 1, y: 0, type: "SteepSlope" },
      { x: 0, y: 1, type: "SafeRegolith" },
      { x: 1, y: 1, type: "SafeRegolith" },
    ],
  };
}

test("partition assigns every payload cell exactly once by gorge role", () => {
  const data = terrain();
  const { cubeCells, meshCells } = partitionGorgeCells(data);
  const assigned = [...cubeCells, ...meshCells];

  assert.deepEqual(cubeCells.map(({ x, y }) => [x, y]), [[0, 0]]);
  assert.deepEqual(
    meshCells.map(({ x, y }) => [x, y]),
    [[1, 0], [0, 1], [1, 1]],
  );
  assert.equal(new Set(assigned).size, data.width * data.height);
  for (const cell of cubeCells) {
    assert.equal(data.gorge_role[cell.x * data.height + cell.y], 0);
  }
  for (const cell of meshCells) {
    assert.ok(data.gorge_role[cell.x * data.height + cell.y] >= 1);
  }
});

test("partition rejects missing, duplicate, or invalid cells and roles", () => {
  const missing = terrain();
  missing.cells.pop();
  assert.throws(() => partitionGorgeCells(missing), /every cell/);

  const duplicate = terrain();
  duplicate.cells[3] = duplicate.cells[2];
  assert.throws(() => partitionGorgeCells(duplicate), /duplicate cell/);

  const invalidRole = terrain();
  invalidRole.gorge_role[1] = 4;
  assert.throws(() => partitionGorgeCells(invalidRole), /invalid role/);
});
