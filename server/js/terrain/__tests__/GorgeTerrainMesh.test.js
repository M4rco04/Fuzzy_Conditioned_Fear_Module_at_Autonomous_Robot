import test from "node:test";
import assert from "node:assert/strict";
import { buildGorgeTerrainMesh } from "../GorgeTerrainMesh.js";
import { depthTint } from "../GorgeLighting.js";

function terrain() {
  return {
    width: 2,
    height: 2,
    view_metres_per_unit: 20,
    gorge_role: [0, 2, 1, 3],
    cells: [
      { x: 0, y: 0, type: "SafeRegolith", height_m: 0 },
      { x: 1, y: 0, type: "SteepSlope", height_m: 20 },
      { x: 0, y: 1, type: "SafeRegolith", height_m: 40 },
      { x: 1, y: 1, type: "SteepSlope", height_m: 60 },
    ],
  };
}

function vertex(positions, index) {
  return [
    positions[index * 3],
    positions[index * 3 + 1],
    positions[index * 3 + 2],
  ];
}

test("terrain classes share corner indices and the surface stays above zero", () => {
  const mesh = buildGorgeTerrainMesh(terrain(), 1);
  const positions = mesh.positions;
  for (let i = 0; i < positions.length; i += 3) {
    assert.ok(positions[i + 1] >= -1e-9);
  }
  assert.equal(Math.min(...positions.filter((_, index) => index % 3 === 1)), 0);

  const sharedCornerIndex = 1 * (terrain().height + 1) + 1;
  assert.ok(mesh.groups.SafeRegolith.includes(sharedCornerIndex));
  assert.ok(mesh.groups.SteepSlope.includes(sharedCornerIndex));

  const cornerCount = (terrain().width + 1) * (terrain().height + 1);
  const topPositions = Array.from({ length: cornerCount }, (_, index) =>
    vertex(positions, index),
  );
  assert.equal(
    new Set(topPositions.map(([x, , z]) => `${x},${z}`)).size,
    cornerCount,
  );
});

test("sampling matches every surface corner and cell centre", () => {
  const data = terrain();
  const mesh = buildGorgeTerrainMesh(data, 1);
  const cornerCount = (data.width + 1) * (data.height + 1);
  const surfaceIndices = new Set(
    Object.values(mesh.groups).flatMap((indices) => Array.from(indices)),
  );
  for (let index of surfaceIndices) {
    const [x, y, z] = vertex(mesh.positions, index);
    const sampled = mesh.terrainHeightAt(x, z);
    assert.ok(
      Math.abs(sampled - y) < 1e-6,
      `vertex ${index} at (${x}, ${z}) has ${y}, sampled ${sampled}`,
    );
  }

  mesh.surfaceCells.forEach((value, index) => {
    if (index % 2 !== 0) return;
    const centreIndex = cornerCount + index / 2;
    const [x, y, z] = vertex(mesh.positions, centreIndex);
    assert.ok(Math.abs(mesh.terrainHeightAt(x, z) - y) < 1e-6);
  });

  for (const cell of data.cells) {
    const x = cell.x - (data.width - 1) / 2;
    const z = cell.y - (data.height - 1) / 2;
    assert.ok(
      Math.abs(mesh.terrainHeightAt(x, z) - cell.height_m / 20) < 1e-6,
    );
  }
});

test("sampling is continuous across a shared cell border", () => {
  const mesh = buildGorgeTerrainMesh(terrain(), 1);
  const epsilon = 1e-7;
  const left = mesh.terrainHeightAt(-epsilon, -0.5);
  const right = mesh.terrainHeightAt(epsilon, -0.5);

  assert.ok(Math.abs(left - right) < 1e-5);
});

test("exaggeration scales the surface around zero and skirts reach zero", () => {
  const data = terrain();
  const mesh = buildGorgeTerrainMesh(data, 2);
  const centre = mesh.terrainHeightAt(0.5, 0.5);
  assert.ok(Math.abs(centre - 6) < 1e-6);

  const skirtHeights = Array.from(mesh.skirts, (index) => mesh.positions[index * 3 + 1]);
  assert.ok(skirtHeights.includes(0));
  for (const index of mesh.skirts) {
    const normal = [
      mesh.skirtNormals[index * 3],
      mesh.skirtNormals[index * 3 + 1],
      mesh.skirtNormals[index * 3 + 2],
    ];
    assert.ok(Math.abs(Math.hypot(...normal) - 1) < 1e-6);
  }

  for (const edge of mesh.skirtEdges) {
    const [nx, ny, nz] = edge.normal;
    let nondegenerateFaces = 0;
    for (let index = 0; index < edge.indices.length; index += 3) {
      const a = vertex(mesh.positions, edge.indices[index]);
      const b = vertex(mesh.positions, edge.indices[index + 1]);
      const c = vertex(mesh.positions, edge.indices[index + 2]);
      const ab = [b[0] - a[0], b[1] - a[1], b[2] - a[2]];
      const ac = [c[0] - a[0], c[1] - a[1], c[2] - a[2]];
      const faceNormal = [
        ab[1] * ac[2] - ab[2] * ac[1],
        ab[2] * ac[0] - ab[0] * ac[2],
        ab[0] * ac[1] - ab[1] * ac[0],
      ];
      const outwardDot =
        faceNormal[0] * nx + faceNormal[1] * ny + faceNormal[2] * nz;
      assert.ok(outwardDot >= 0);
      if (outwardDot > 0) nondegenerateFaces += 1;
    }
    assert.ok(nondegenerateFaces > 0);
  }
});

test("role overlay supplies per-cell colors on the continuous surface", () => {
  const mesh = buildGorgeTerrainMesh(terrain(), 1);
  assert.equal(mesh.overlayPositions.length, 3 * 5 * 3);
  assert.equal(mesh.overlayIndices.length, 3 * 4 * 3);
  const floorColor = Array.from(mesh.overlayColors.slice(15, 18));
  const rampColor = Array.from(mesh.overlayColors.slice(30, 33));
  assert.ok(floorColor.every((value, index) =>
    Math.abs(value - [0.82, 0.66, 0.48][index]) < 1e-6
  ));
  assert.ok(rampColor.every((value, index) =>
    Math.abs(value - [0.45, 1, 0.82][index]) < 1e-6
  ));
});

test("surface normals are unit length and point upward", () => {
  const mesh = buildGorgeTerrainMesh(terrain(), 1);
  const surfaceIndices = new Set(
    Object.values(mesh.groups).flatMap((indices) => Array.from(indices)),
  );
  for (const index of surfaceIndices) {
    const [nx, ny, nz] = [
      mesh.normals[index * 3],
      mesh.normals[index * 3 + 1],
      mesh.normals[index * 3 + 2],
    ];
    assert.ok(Math.abs(Math.hypot(nx, ny, nz) - 1) < 1e-6);
    assert.ok(ny > 0);
  }

  for (const indices of Object.values(mesh.groups)) {
    for (let index = 0; index < indices.length; index += 3) {
      const a = vertex(mesh.positions, indices[index]);
      const b = vertex(mesh.positions, indices[index + 1]);
      const c = vertex(mesh.positions, indices[index + 2]);
      const ab = [b[0] - a[0], b[1] - a[1], b[2] - a[2]];
      const ac = [c[0] - a[0], c[1] - a[1], c[2] - a[2]];
      assert.ok(ab[2] * ac[0] - ab[0] * ac[2] > 0);
    }
  }
});

test("terrainNormalAt is unit length and points upward", () => {
  const mesh = buildGorgeTerrainMesh(terrain(), 1);
  const normal = mesh.terrainNormalAt(0, 0);
  const length = Math.hypot(normal[0], normal[1], normal[2]);
  assert.ok(Math.abs(length - 1) < 1e-6);
  assert.ok(normal[1] >= 0);
});

test("terrain normals match vertical exaggeration", () => {
  const baseNormal = buildGorgeTerrainMesh(terrain(), 1).terrainNormalAt(
    -0.25,
    -0.25,
  );
  const exaggeratedNormal = buildGorgeTerrainMesh(terrain(), 2).terrainNormalAt(
    -0.25,
    -0.25,
  );
  const scaled = [
    baseNormal[0],
    baseNormal[1] / 2,
    baseNormal[2],
  ];
  const length = Math.hypot(...scaled);
  assert.ok(
    exaggeratedNormal.every(
      (value, index) => Math.abs(value - scaled[index] / length) < 1e-6,
    ),
  );
});

test("plateau sampling is flat and mesh skirts only cover gorge map edges", () => {
  const data = terrain();
  const mesh = buildGorgeTerrainMesh(data, 1);
  const plateau = mesh.terrainHeightAt(-0.5, -0.5);
  assert.equal(plateau, 0);
  assert.deepEqual(mesh.terrainNormalAt(-0.5, -0.5), [0, 1, 0]);

  const roles = (x, y) => data.gorge_role[x * data.height + y];
  for (const edge of mesh.skirtEdges) {
    assert.notEqual(roles(...edge.cell), 0);
    if (edge.side === "x-min") assert.equal(edge.cell[0], 0);
    if (edge.side === "x-max") assert.equal(edge.cell[0], data.width - 1);
    if (edge.side === "z-min") assert.equal(edge.cell[1], 0);
    if (edge.side === "z-max") assert.equal(edge.cell[1], data.height - 1);
  }
  assert.equal(mesh.skirtEdges.length, 6);
  assert.equal(mesh.groups.SafeRegolith.length + mesh.groups.SteepSlope.length, 36);
});

test("every mesh cell edge meets a mesh cell, plateau cube, or border skirt", () => {
  const data = terrain();
  const mesh = buildGorgeTerrainMesh(data, 1);
  const skirtKeys = new Set(
    mesh.skirtEdges.map(({ cell, side }) => `${cell[0]},${cell[1]},${side}`),
  );
  const roles = (x, y) => data.gorge_role[x * data.height + y];
  const sides = [
    [-1, 0, "x-min"],
    [1, 0, "x-max"],
    [0, -1, "z-min"],
    [0, 1, "z-max"],
  ];

  for (let x = 0; x < data.width; x += 1) {
    for (let y = 0; y < data.height; y += 1) {
      if (roles(x, y) === 0) continue;
      for (const [dx, dy, side] of sides) {
        const nx = x + dx;
        const ny = y + dy;
        if (nx < 0 || nx >= data.width || ny < 0 || ny >= data.height) {
          assert.ok(skirtKeys.has(`${x},${y},${side}`));
        } else {
          assert.ok(roles(nx, ny) === 0 || roles(nx, ny) > 0);
        }
      }
    }
  }
});

test("mesh output contains no plateau-cell triangles", () => {
  const data = terrain();
  const mesh = buildGorgeTerrainMesh(data, 1);
  assert.equal(mesh.surfaceCells.length / 2, 3);
  assert.equal(
    Object.values(mesh.groups).reduce((sum, indices) => sum + indices.length, 0),
    3 * 4 * 3,
  );
  for (let index = 0; index < mesh.surfaceCells.length; index += 2) {
    const [x, y] = mesh.surfaceCells.slice(index, index + 2);
    assert.notEqual(data.gorge_role[x * data.height + y], 0);
  }
  assert.equal(mesh.colors.length, mesh.vertexHeightsM.length * 3);
  for (let index = 0; index < mesh.vertexTints.length; index += 1) {
    assert.ok(mesh.vertexTints[index] > 0);
    for (let component = 0; component < 3; component += 1) {
      assert.equal(mesh.colors[index * 3 + component], mesh.vertexTints[index]);
    }
  }
});

test("ramp-to-plateau sampler jump stays within the seam bound", () => {
  const data = {
    width: 2,
    height: 1,
    view_metres_per_unit: 20,
    gorge_role: [0, 3],
    cells: [
      { x: 0, y: 0, type: "SafeRegolith", height_m: 100 },
      { x: 1, y: 0, type: "SafeRegolith", height_m: 98 },
    ],
  };
  const mesh = buildGorgeTerrainMesh(data, 2);
  const epsilon = 1e-6;
  const cubeSide = mesh.terrainHeightAt(-epsilon, 0);
  const rampSide = mesh.terrainHeightAt(epsilon, 0);

  assert.ok(Math.abs(cubeSide - rampSide) <= 0.25);
  assert.deepEqual(mesh.terrainNormalAt(-0.5, 0), [0, 1, 0]);
});

test("relief boost is shared by cubes, mesh corners, centres and sampling", () => {
  const data = {
    width: 3,
    height: 1,
    view_metres_per_unit: 20,
    gorge_role: [0, 3, 0],
    cells: [
      { x: 0, y: 0, type: "SafeRegolith", height_m: 100 },
      { x: 1, y: 0, type: "SafeRegolith", height_m: 80 },
      { x: 2, y: 0, type: "SafeRegolith", height_m: 140 },
    ],
  };
  const mesh = buildGorgeTerrainMesh(data, 2, {
    relief: { lowestPlateauHeightM: 100, boostFactor: 2 },
  });
  const cornerCount = (data.width + 1) * (data.height + 1);

  assert.equal(mesh.terrainHeightAt(-1, 0), 10);
  assert.equal(mesh.terrainHeightAt(0, 0), 8);
  assert.equal(mesh.terrainHeightAt(1, 0), 18);
  assert.equal(mesh.positions[2 * 3 + 1], 10);
  assert.equal(mesh.positions[4 * 3 + 1], 18);
  assert.equal(mesh.positions[cornerCount * 3 + 1], 8);
  assert.equal(mesh.terrainHeightAt(-0.5, 0), 10);
  assert.equal(mesh.terrainHeightAt(0.5, 0), 18);
});

test("vertex and role-overlay colours always contain the explicit depth tint", () => {
  const data = terrain();
  data.cells = [
    { x: 0, y: 0, type: "SafeRegolith", height_m: 100 },
    { x: 1, y: 0, type: "SafeRegolith", height_m: 0 },
    { x: 0, y: 1, type: "SteepSlope", height_m: 50 },
    { x: 1, y: 1, type: "SafeRegolith", height_m: 80 },
  ];
  const mesh = buildGorgeTerrainMesh(data, 1, {
    relief: { lowestPlateauHeightM: 100, boostFactor: 1 },
  });
  const floorTint = depthTint(50, 100);
  const floorCenter = (data.width + 1) * (data.height + 1) + 1;

  assert.equal(mesh.vertexTints[floorCenter], floorTint);
  assert.deepEqual(
    Array.from(mesh.colors.slice(floorCenter * 3, floorCenter * 3 + 3)),
    [floorTint, floorTint, floorTint],
  );
  assert.ok(
    Array.from(mesh.overlayColors.slice(27, 30)).every(
      (value, index) =>
        Math.abs(value - [0.82, 0.66, 0.48][index] * floorTint) < 1e-6,
    ),
  );

  const unTinted = buildGorgeTerrainMesh(data, 1, {
    relief: { lowestPlateauHeightM: 100, boostFactor: 1 },
    tintEnabled: false,
  });
  assert.ok(Array.from(unTinted.vertexTints).every((value) => value === 1));
  assert.ok(
    Array.from(unTinted.overlayColors.slice(27, 30)).every(
      (value, index) => Math.abs(value - [0.82, 0.66, 0.48][index]) < 1e-6,
    ),
  );
});
