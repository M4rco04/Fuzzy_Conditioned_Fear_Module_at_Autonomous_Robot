/**
 * Composes terrain cubes and terrain-specific overlays.
 */
import * as THREE from "three";
import { DustStormEffect } from "./DustStormEffect.js";
import { RockCluster } from "./RockCluster.js";
import { TerrainGrid } from "./TerrainGrid.js";

export class TerrainRenderer {
  constructor(assets) {
    this.assets = assets;
    this.grid = new TerrainGrid(assets);
    this.dustStorm = new DustStormEffect(assets.dustStorm);
    this.rocks = new RockCluster(assets);
    this.cubes = [];
    this.cellHeights = new Map();
    this.cubeByCell = new Map();
    this.overlayByCell = new Map();
  }

  /**
   * Changes the top height of a terrain cube (used by the ravine hazard).
   *
   * @param {number} x Grid x coordinate.
   * @param {number} y Grid y coordinate.
   * @param {number} height New cube top height in world units.
   */
  setHeight(x, y, height) {
    const key = `${x},${y}`;
    const cube = this.cubeByCell.get(key);
    if (!cube) {
      return;
    }
    const base = cube.userData.baseHeight;
    const clamped = Math.max(0.02, height);
    cube.scale.y = clamped / base;
    cube.position.y = clamped / 2;
    this.cellHeights.set(key, clamped);
    const overlay = this.overlayByCell.get(key);
    if (overlay) {
      overlay.position.y = clamped;
    }
  }

  /**
   * Returns the top surface height of a terrain cube.
   *
   * @param {number} x Grid x coordinate.
   * @param {number} y Grid y coordinate.
   * @returns {number} Cube top height in world units.
   */
  heightAt(x, y) {
    return this.cellHeights.get(`${x},${y}`) ?? 0.15;
  }

  /**
   * @param {{width: number, height: number, cells: Array<object>}} terrain Terrain payload.
   * @returns {THREE.Group} Centered terrain group.
   */
  create(terrain) {
    const groundCells = terrain.cells.filter((cell) => cell.type !== "Boulders");
    const elevationCells = groundCells.length > 0 ? groundCells : terrain.cells;
    const elevations = elevationCells.map((cell) => cell.elevation);
    const minimum = Math.min(...elevations);
    const range = Math.max(Math.max(...elevations) - minimum, 0.001);
    const groundElevations = new Map(
      elevationCells.map((cell) => [`${cell.x},${cell.y}`, cell.elevation]),
    );
    const groundQueue = [...elevationCells];
    for (let index = 0; index < groundQueue.length; index += 1) {
      const cell = groundQueue[index];
      const elevation = groundElevations.get(`${cell.x},${cell.y}`);
      for (const [x, y] of [
        [cell.x - 1, cell.y],
        [cell.x + 1, cell.y],
        [cell.x, cell.y - 1],
        [cell.x, cell.y + 1],
      ]) {
        const key = `${x},${y}`;
        if (
          x >= 0 &&
          x < terrain.width &&
          y >= 0 &&
          y < terrain.height &&
          !groundElevations.has(key)
        ) {
          groundElevations.set(key, elevation);
          groundQueue.push({ x, y });
        }
      }
    }
    const group = new THREE.Group();
    for (const cell of terrain.cells) {
      const elevation =
        groundElevations.get(`${cell.x},${cell.y}`) ?? cell.elevation;
      const height = 0.15 + ((elevation - minimum) / range) * 2.5;
      this.cellHeights.set(`${cell.x},${cell.y}`, height);
      const cube = this.grid.createCube(cell, height);
      cube.userData.baseHeight = height;
      group.add(cube);
      this.cubes.push(cube);
      this.cubeByCell.set(`${cell.x},${cell.y}`, cube);
      if (cell.type === "DustStorm") {
        const effect = this.dustStorm.create();
        effect.position.copy(cube.position);
        effect.position.y += height / 2;
        group.add(effect);
        this.overlayByCell.set(`${cell.x},${cell.y}`, effect);
      } else if (cell.type === "Boulders" || cell.type === "Ventifacts") {
        const cluster = this.rocks.create(cell);
        cluster.position.copy(cube.position);
        cluster.position.y += height / 2;
        group.add(cluster);
        this.overlayByCell.set(`${cell.x},${cell.y}`, cluster);
      }
    }
    group.position.set(-(terrain.width - 1) / 2, 0, -(terrain.height - 1) / 2);
    return group;
  }
}
