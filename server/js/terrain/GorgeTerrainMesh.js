/**
 * Pure gorge mesh construction and surface sampling.
 * This module has no Three.js dependency.
 */
import { partitionGorgeCells } from "./GorgeCellPartition.js";
import {
  depthTint,
  GORGE_DEPTH_DARKENING,
} from "./GorgeLighting.js";
import { displayHeightM, reliefBoostForTerrain } from "./ReliefBoost.js";

function add(a, b) {
  return [a[0] + b[0], a[1] + b[1], a[2] + b[2]];
}

function sub(a, b) {
  return [a[0] - b[0], a[1] - b[1], a[2] - b[2]];
}

function cross(a, b) {
  return [
    a[1] * b[2] - a[2] * b[1],
    a[2] * b[0] - a[0] * b[2],
    a[0] * b[1] - a[1] * b[0],
  ];
}

function normalize(v) {
  const length = Math.hypot(v[0], v[1], v[2]) || 1;
  return [v[0] / length, v[1] / length, v[2] / length];
}

function roleColor(role) {
  if (role === 1) return [1, 0.4, 0.4];
  if (role === 2) return [0.82, 0.66, 0.48];
  if (role === 3) return [0.45, 1, 0.82];
  return [0.35, 0.65, 1];
}

function pointInTriangle(px, pz, a, b, c) {
  const abx = b[0] - a[0];
  const abz = b[2] - a[2];
  const acx = c[0] - a[0];
  const acz = c[2] - a[2];
  const apx = px - a[0];
  const apz = pz - a[2];
  const denom = abx * acz - abz * acx;
  if (Math.abs(denom) < 1e-9) {
    return null;
  }
  const bWeight = (apx * acz - apz * acx) / denom;
  const cWeight = (abx * apz - abz * apx) / denom;
  const aWeight = 1 - bWeight - cWeight;
  if (aWeight >= -1e-6 && bWeight >= -1e-6 && cWeight >= -1e-6) {
    return [aWeight, bWeight, cWeight];
  }
  return null;
}

export function buildGorgeTerrainMesh(terrain, exaggeration = 1, options = {}) {
  const width = terrain.width;
  const height = terrain.height;
  const scale = Number(terrain.view_metres_per_unit) || 20;
  const cells = terrain.cells;
  const { meshCells } = partitionGorgeCells(terrain);
  const relief = options.relief ?? reliefBoostForTerrain(terrain);
  const depthDarkening = options.depthDarkening ?? GORGE_DEPTH_DARKENING;
  const tintEnabled = options.tintEnabled !== false;
  const heightByCell = new Map();
  const displayHeightByCell = new Map();
  for (const cell of cells) {
    const key = `${cell.x},${cell.y}`;
    const heightM = Number(cell.height_m);
    heightByCell.set(key, heightM);
    displayHeightByCell.set(
      key,
      displayHeightM(heightM, relief.lowestPlateauHeightM, relief.boostFactor),
    );
  }

  const roleAt = (x, z) => terrain.gorge_role[x * height + z];
  function cellsAtCoordinate(value, maximum) {
    const boundary = value + 0.5;
    const boundaryIndex = Math.round(boundary);
    const indices = Math.abs(boundary - boundaryIndex) < 1e-8
      ? [boundaryIndex - 1, boundaryIndex]
      : [Math.round(value)];
    return [...new Set(indices)]
      .map((index) => Math.max(0, Math.min(maximum - 1, index)));
  }
  function sampleCellAt(x, z) {
    const xCells = cellsAtCoordinate(x, width);
    const zCells = cellsAtCoordinate(z, height);
    const candidates = xCells.flatMap((cx) =>
      zCells.map((cz) => [cx, cz]),
    );
    return (
      candidates.find(([cx, cz]) => roleAt(cx, cz) !== 0)
      ?? candidates[0]
    );
  }
  const cornerMap = new Map();
  const cornerPositions = [];
  const cornerHeightsM = [];
  for (let x = 0; x <= width; x += 1) {
    for (let z = 0; z <= height; z += 1) {
      const heights = [];
      const displayHeights = [];
      const cubeHeights = [];
      const cubeDisplayHeights = [];
      for (const [dx, dz] of [[0, 0], [-1, 0], [0, -1], [-1, -1]]) {
        const cx = x + dx;
        const cz = z + dz;
        const value = heightByCell.get(`${cx},${cz}`);
        if (Number.isFinite(value)) {
          heights.push(value);
          displayHeights.push(displayHeightByCell.get(`${cx},${cz}`));
          if (roleAt(cx, cz) === 0) {
            cubeHeights.push(value);
            cubeDisplayHeights.push(displayHeightByCell.get(`${cx},${cz}`));
          }
        }
      }
      const usesCubeHeight = cubeHeights.length > 0;
      const cornerHeightValues = usesCubeHeight ? cubeHeights : heights;
      const cornerDisplayValues = usesCubeHeight
        ? cubeDisplayHeights
        : displayHeights;
      const meanHeight = cornerDisplayValues.length
        ? cornerDisplayValues.reduce((sum, value) => sum + value, 0) / cornerDisplayValues.length
        : 0;
      const y = meanHeight / scale * exaggeration;
      cornerMap.set(`${x},${z}`, cornerPositions.length);
      cornerPositions.push([x - width / 2, y, z - height / 2]);
      cornerHeightsM.push(
        cornerHeightValues.length
          ? cornerHeightValues.reduce((sum, value) => sum + value, 0) / cornerHeightValues.length
          : 0,
      );
    }
  }

  const positions = cornerPositions.map((point) => [...point]);
  const vertexHeightsM = [...cornerHeightsM];
  const groups = new Map();
  const triangles = [];
  const centreIndexByCell = new Map();
  const roleVertexSets = { 1: new Set(), 2: new Set(), 3: new Set() };
  const overlayPositions = [];
  const overlayColors = [];
  const overlayIndices = [];
  const surfaceCells = [];

  for (const cell of meshCells) {
    const cx = cell.x;
    const cz = cell.y;
    const centre = [
      cx - (width - 1) / 2,
      displayHeightByCell.get(`${cx},${cz}`) / scale * exaggeration,
      cz - (height - 1) / 2,
    ];
    const centreIndex = positions.length;
    positions.push(centre);
    vertexHeightsM.push(Number(cell.height_m));
    centreIndexByCell.set(`${cx},${cz}`, centreIndex);
    surfaceCells.push(cx, cz);
    const role = roleAt(cx, cz);

    const sw = cornerMap.get(`${cx},${cz}`);
    const se = cornerMap.get(`${cx + 1},${cz}`);
    const ne = cornerMap.get(`${cx + 1},${cz + 1}`);
    const nw = cornerMap.get(`${cx},${cz + 1}`);
    if (![sw, se, ne, nw].every((index) => Number.isInteger(index))) {
      continue;
    }
    if (roleVertexSets[role]) {
      for (const index of [sw, se, ne, nw, centreIndex]) {
        roleVertexSets[role].add(index);
      }
    }

    const className = cell.type;
    if (!groups.has(className)) {
      groups.set(className, []);
    }
    const fan = [
      [sw, centreIndex, se],
      [se, centreIndex, ne],
      [ne, centreIndex, nw],
      [nw, centreIndex, sw],
    ];
    for (const [a, b, c] of fan) {
      const indexArray = groups.get(className);
      indexArray.push(a, b, c);
      triangles.push([a, b, c]);
    }

    const color = roleColor(role);
    const overlayStart = overlayPositions.length / 3;
    for (const index of [sw, se, ne, nw, centreIndex]) {
      overlayPositions.push(...positions[index]);
      const tint = tintEnabled
        ? depthTint(vertexHeightsM[index], relief.lowestPlateauHeightM, depthDarkening)
        : 1;
      overlayColors.push(...color.map((component) => component * tint));
    }
    for (const [a, b, c] of [
      [0, 4, 1],
      [1, 4, 2],
      [2, 4, 3],
      [3, 4, 0],
    ]) {
      overlayIndices.push(overlayStart + a, overlayStart + b, overlayStart + c);
    }
  }

  const skirtIndices = [];
  const edges = [];
  for (let x = 0; x < width; x += 1) {
    if (roleAt(x, 0) !== 0) {
      edges.push({
        a: cornerMap.get(`${x},0`),
        b: cornerMap.get(`${x + 1},0`),
        normal: [0, 0, -1],
        cell: [x, 0],
        side: "z-min",
      });
    }
    if (roleAt(x, height - 1) !== 0) {
      edges.push({
        a: cornerMap.get(`${x},${height}`),
        b: cornerMap.get(`${x + 1},${height}`),
        normal: [0, 0, 1],
        cell: [x, height - 1],
        side: "z-max",
      });
    }
  }
  for (let z = 0; z < height; z += 1) {
    if (roleAt(0, z) !== 0) {
      edges.push({
        a: cornerMap.get(`0,${z}`),
        b: cornerMap.get(`0,${z + 1}`),
        normal: [-1, 0, 0],
        cell: [0, z],
        side: "x-min",
      });
    }
    if (roleAt(width - 1, z) !== 0) {
      edges.push({
        a: cornerMap.get(`${width},${z}`),
        b: cornerMap.get(`${width},${z + 1}`),
        normal: [1, 0, 0],
        cell: [width - 1, z],
        side: "x-max",
      });
    }
  }
  const skirtEdges = [];
  function addOutwardTriangle(a, b, c, expectedNormal) {
    const faceNormal = cross(
      sub(positions[b], positions[a]),
      sub(positions[c], positions[a]),
    );
    if (
      faceNormal[0] * expectedNormal[0]
        + faceNormal[1] * expectedNormal[1]
        + faceNormal[2] * expectedNormal[2] < 0
    ) {
      [b, c] = [c, b];
    }
    skirtIndices.push(a, b, c);
    return [a, b, c];
  }
  for (const edge of edges) {
    const { a: topA, b: topB, normal } = edge;
    const a = positions[topA];
    const b = positions[topB];
    const bottomAIndex = positions.length;
    positions.push([a[0], 0, a[2]]);
    vertexHeightsM.push(0);
    const bottomBIndex = positions.length;
    positions.push([b[0], 0, b[2]]);
    vertexHeightsM.push(0);
    const first = addOutwardTriangle(
      topA,
      bottomAIndex,
      topB,
      normal,
    );
    const second = addOutwardTriangle(
      topB,
      bottomAIndex,
      bottomBIndex,
      normal,
    );
    skirtEdges.push({
      cell: edge.cell,
      side: edge.side,
      normal,
      indices: [...first, ...second],
    });
  }

  const skirtNormalAccum = positions.map(() => [0, 0, 0]);
  const skirtFallbackNormals = positions.map(() => [0, 0, 0]);
  edges.forEach(({ a: topA, b: topB, normal: sideNormal }, edgeIndex) => {
    const bottomA = cornerPositions.length + meshCells.length + edgeIndex * 2;
    const bottomB = bottomA + 1;
    for (const vertexIndex of [topA, topB, bottomA, bottomB]) {
      skirtFallbackNormals[vertexIndex] = add(
        skirtFallbackNormals[vertexIndex],
        sideNormal,
      );
    }
  });
  for (let index = 0; index < skirtIndices.length; index += 3) {
    const [a, b, c] = skirtIndices.slice(index, index + 3);
    const normal = normalize(
      cross(sub(positions[b], positions[a]), sub(positions[c], positions[a])),
    );
    for (const vertexIndex of [a, b, c]) {
      skirtNormalAccum[vertexIndex] = add(
        skirtNormalAccum[vertexIndex],
        normal,
      );
    }
  }
  const skirtNormals = skirtNormalAccum.map((normal, index) =>
    normalize(
      Math.hypot(...normal) > 1e-9 ? normal : skirtFallbackNormals[index],
    ),
  );

  const normalAccum = positions.map(() => [0, 0, 0]);
  for (const [a, b, c] of triangles) {
    const ab = sub(positions[b], positions[a]);
    const ac = sub(positions[c], positions[a]);
    const normal = normalize(cross(ab, ac));
    normalAccum[a] = add(normalAccum[a], normal);
    normalAccum[b] = add(normalAccum[b], normal);
    normalAccum[c] = add(normalAccum[c], normal);
  }
  const normals = normalAccum.map(normalize);
  const vertexTints = new Float32Array(vertexHeightsM.length);
  const colors = new Float32Array(vertexHeightsM.length * 3);
  for (let index = 0; index < vertexHeightsM.length; index += 1) {
    const tint = tintEnabled
      ? depthTint(
        vertexHeightsM[index],
        relief.lowestPlateauHeightM,
        depthDarkening,
      )
      : 1;
    vertexTints[index] = tint;
    colors[index * 3] = tint;
    colors[index * 3 + 1] = tint;
    colors[index * 3 + 2] = tint;
  }

  const uv = [];
  for (const point of positions) {
    uv.push(point[0], point[2]);
  }

  function terrainHeightAt(x, z) {
    const gx = x + (width - 1) / 2;
    const gz = z + (height - 1) / 2;
    const [cx, cz] = sampleCellAt(gx, gz);
    const cell = displayHeightByCell.get(`${cx},${cz}`);
    if (!Number.isFinite(cell)) {
      return 0;
    }
    if (roleAt(cx, cz) === 0) {
      return cell / scale * exaggeration;
    }
    const sw = cornerMap.get(`${cx},${cz}`);
    const se = cornerMap.get(`${cx + 1},${cz}`);
    const ne = cornerMap.get(`${cx + 1},${cz + 1}`);
    const nw = cornerMap.get(`${cx},${cz + 1}`);
    const centreIndex = centreIndexByCell.get(`${cx},${cz}`);
    if (!Number.isInteger(centreIndex)) {
      return cell / scale * exaggeration;
    }
    const centre = positions[centreIndex];
    const fans = [
      [sw, centreIndex, se],
      [se, centreIndex, ne],
      [ne, centreIndex, nw],
      [nw, centreIndex, sw],
    ];
    for (const [a, b, c] of fans) {
      const weights = pointInTriangle(
        x,
        z,
        positions[a],
        positions[b],
        positions[c],
      );
      if (weights) {
        return (
          weights[0] * positions[a][1]
          + weights[1] * positions[b][1]
          + weights[2] * positions[c][1]
        );
      }
    }
    return centre[1];
  }

  function terrainNormalAt(x, z) {
    const gx = x + (width - 1) / 2;
    const gz = z + (height - 1) / 2;
    const [cx, cz] = sampleCellAt(gx, gz);
    if (roleAt(cx, cz) === 0) {
      return [0, 1, 0];
    }
    const sw = cornerMap.get(`${cx},${cz}`);
    const se = cornerMap.get(`${cx + 1},${cz}`);
    const ne = cornerMap.get(`${cx + 1},${cz + 1}`);
    const nw = cornerMap.get(`${cx},${cz + 1}`);
    const centreIndex = centreIndexByCell.get(`${cx},${cz}`);
    if (!Number.isInteger(centreIndex)) {
      return [0, 1, 0];
    }
    const fans = [
      [sw, centreIndex, se],
      [se, centreIndex, ne],
      [ne, centreIndex, nw],
      [nw, centreIndex, sw],
    ];
    for (const [a, b, c] of fans) {
      const weights = pointInTriangle(
        x,
        z,
        positions[a],
        positions[b],
        positions[c],
      );
      if (weights) {
        return normalize(
          cross(sub(positions[b], positions[a]), sub(positions[c], positions[a])),
        );
      }
    }
    return [0, 1, 0];
  }

  return {
    positions: new Float32Array(positions.flat()),
    normals: new Float32Array(normals.flat()),
    vertexHeightsM: new Float32Array(vertexHeightsM),
    vertexTints,
    colors,
    roleVertexIndices: Object.fromEntries(
      Object.entries(roleVertexSets).map(([role, indices]) => [
        role,
        Uint32Array.from(indices),
      ]),
    ),
    skirtNormals: new Float32Array(skirtNormals.flat()),
    uvs: new Float32Array(uv.flat()),
    surfaceCells: new Int32Array(surfaceCells),
    skirtEdges,
    groups: Object.fromEntries(
      [...groups.entries()].map(([name, indices]) => [name, new Uint32Array(indices)])
    ),
    skirts: new Uint32Array(skirtIndices),
    overlayPositions: new Float32Array(overlayPositions),
    overlayColors: new Float32Array(overlayColors),
    overlayIndices: new Uint32Array(overlayIndices),
    terrainHeightAt,
    terrainNormalAt,
  };
}
