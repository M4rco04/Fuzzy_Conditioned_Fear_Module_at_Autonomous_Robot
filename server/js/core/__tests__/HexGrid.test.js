import test from "node:test";
import assert from "node:assert/strict";
import { cellsWithin, hexDistance } from "../HexGrid.js";

test("the neighbours of a cell depend on the parity of its column", () => {
  const around = (center) =>
    cellsWithin(center, 1, { width: 20, height: 20 })
      .filter((item) => item.distance === 1)
      .map((item) => item.cell.join(","))
      .sort();

  // The neighbourhoods of Mesa's HexMultiGrid (see tests/test_hex_geometry.py).
  assert.deepEqual(around([4, 5]), ["3,5", "3,6", "4,4", "4,6", "5,5", "5,6"].sort());
  assert.deepEqual(around([5, 5]), ["4,4", "4,5", "5,4", "5,6", "6,4", "6,5"].sort());
});

test("a field of radius 2 has 1 + 6 + 12 cells, fewer at the edge of the map", () => {
  const count = (cells, distance) => cells.filter((item) => item.distance === distance).length;

  const inside = cellsWithin([10, 10], 2, { width: 20, height: 20 });
  assert.deepEqual([0, 1, 2].map((distance) => count(inside, distance)), [1, 6, 12]);
  const corner = cellsWithin([0, 0], 2, { width: 20, height: 20 });
  assert.ok(corner.length < 19);
  assert.ok(corner.every(({ cell: [x, y] }) => x >= 0 && y >= 0));
});

test("the distance is symmetric and zero only for the same cell", () => {
  assert.equal(hexDistance([7, 3], [7, 3]), 0);
  assert.equal(hexDistance([2, 9], [8, 4]), hexDistance([8, 4], [2, 9]));
});
