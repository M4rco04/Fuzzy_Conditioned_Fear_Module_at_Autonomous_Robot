/**
 * Creates grid-aligned terrain cubes and the navigation grid helper.
 */
import * as THREE from "three";
import { TerrainMaterial } from "./TerrainMaterial.js";

/**
 * Terrain grid mesh factory.
 */
export class TerrainGrid {
  /**
   * @param {object} assets Loaded terrain assets.
   */
  constructor(assets) {
    this.materials = new TerrainMaterial(assets);
  }

  /**
   * @param {{x: number, y: number, type: string}} cell Terrain cell.
   * @param {number} height Cube height.
   * @returns {THREE.Mesh} Textured terrain cube.
   */
  createCube(cell, height, { unlit = false, normals = false } = {}) {
    const material = normals
      ? new THREE.MeshNormalMaterial({ flatShading: true })
      : this.materials.create(cell, { unlit });
    const cube = new THREE.Mesh(
      new THREE.BoxGeometry(1, height, 1),
      material,
    );
    cube.position.set(cell.x, height / 2, cell.y);
    cube.userData.gridPosition = { x: cell.x, y: cell.y };
    cube.userData.terrain = cell;
    return cube;
  }

  /**
   * @param {number} width Grid width.
   * @param {number} height Grid height.
   * @returns {THREE.GridHelper} Visible grid helper.
   */
  createHelper(width, height, cells = null, heightAt = null) {
    if (cells === null) {
      const grid = new THREE.GridHelper(
        Math.max(width, height),
        Math.max(width, height),
        0x8b6a52,
        0x3a2d27,
      );
      grid.position.y = -0.01;
      return grid;
    }

    const positions = [];
    const segments = new Set();
    for (const cell of cells) {
      const x0 = cell.x - 0.5;
      const x1 = cell.x + 0.5;
      const z0 = cell.y - 0.5;
      const z1 = cell.y + 0.5;
      const y = (heightAt?.(cell) ?? 0) + 0.002;
      for (const [ax, az, bx, bz] of [
        [x0, z0, x1, z0],
        [x1, z0, x1, z1],
        [x1, z1, x0, z1],
        [x0, z1, x0, z0],
      ]) {
        const a = `${ax},${y},${az}`;
        const b = `${bx},${y},${bz}`;
        const key = [a, b].sort().join("|");
        if (segments.has(key)) {
          continue;
        }
        segments.add(key);
        positions.push(ax, y, az, bx, y, bz);
      }
    }

    const geometry = new THREE.BufferGeometry();
    geometry.setAttribute(
      "position",
      new THREE.Float32BufferAttribute(positions, 3),
    );
    const lines = new THREE.LineSegments(
      geometry,
      new THREE.LineBasicMaterial({
        color: 0x8b6a52,
        depthWrite: false,
      }),
    );
    lines.frustumCulled = false;
    return lines;
  }
}
