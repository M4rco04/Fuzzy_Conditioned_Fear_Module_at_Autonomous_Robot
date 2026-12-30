/**
 * Composes terrain cubes and terrain-specific overlays.
 */
import * as THREE from "three";
import { DustStormEffect } from "./DustStormEffect.js";
import { RockCluster } from "./RockCluster.js";
import { TerrainGrid } from "./TerrainGrid.js";
import { buildGorgeTerrainMesh } from "./GorgeTerrainMesh.js";
import { partitionGorgeCells } from "./GorgeCellPartition.js";
import {
  centeredCellPosition,
  gorgeCubeHeight,
  legacyCubeHeight,
} from "./TerrainHeights.js";
import {
  GORGE_DEPTH_DARKENING,
  gorgeFillLayersForClass,
} from "./GorgeLighting.js";
import { displayHeightM, reliefBoostForTerrain } from "./ReliefBoost.js";

export class TerrainRenderer {
  constructor(
    assets,
    {
      lightDebugMode = null,
      relief = null,
      depthDarkening = GORGE_DEPTH_DARKENING,
    } = {},
  ) {
    this.assets = assets;
    this.lightDebugMode = lightDebugMode;
    this.relief = relief;
    this.depthDarkening = depthDarkening;
    this.grid = new TerrainGrid(assets);
    this.dustStorm = new DustStormEffect(assets.dustStorm);
    this.rocks = new RockCluster(assets);
    this.cubes = [];
    this.cellHeights = new Map();
    this.cubeByCell = new Map();
    this.overlayByCell = new Map();
    this.exaggeration = 1;
    this.terrain = null;
    this.gorgeSurface = null;
    this.surfaceGroup = null;
    this.gorgeOverlayMesh = null;
    this.gorgeObjects = [];
    // Cells whose terrain changed during the run: what they were at the
    // start (type, colour, height, material) and what now marks them.
    this.objectGroup = null;
    this.changedCells = new Map();
  }

  /**
   * Shows a cell whose terrain the simulation changed during the run: a
   * large boulder left by rocks, an edge that broke off and slid down
   * (src/model/model.py change_terrain). The same call with the cell's
   * first type puts it back (after a reset).
   *
   * @param {{x: number, y: number, type: string, color?: string}} change New terrain.
   * @returns {boolean} The cell was found.
   */
  changeCell(change) {
    if (!this.terrain) {
      return false;
    }
    const key = `${change.x},${change.y}`;
    const cell = this.terrain.cells.find((item) => item.x === change.x && item.y === change.y);
    if (!cell) {
      return false;
    }
    const cube = this.cubeByCell.get(key);
    let entry = this.changedCells.get(key);
    if (!entry) {
      entry = {
        type: cell.type,
        color: cell.color,
        height: this.cellHeights.get(key),
        material: cube?.material ?? null,
        marker: null,
      };
      this.changedCells.set(key, entry);
    }
    const restoring = change.type === entry.type;
    cell.type = change.type;
    cell.color = restoring ? entry.color : change.color ?? cell.color;
    if (entry.marker) {
      entry.marker.removeFromParent();
      this.gorgeObjects = this.gorgeObjects.filter(([object]) => object !== entry.marker);
      entry.marker = null;
    }
    const overlay = this.overlayByCell.get(key);
    if (overlay) {
      overlay.visible = restoring;
    }
    if (cube && entry.material) {
      // Cube maps: the cube takes the material of the new terrain; a broken
      // edge sinks to a lower step.
      cube.material = restoring ? entry.material : this.grid.materials.create(cell);
      if (entry.height !== undefined) {
        this.setHeight(change.x, change.y, restoring || change.type !== "SteepSlope" ? entry.height : entry.height * 0.7);
      }
    }
    if (restoring) {
      this.changedCells.delete(key);
      return true;
    }
    const marker = this._changeMarker(cell, Boolean(cube && entry.material));
    if (marker) {
      entry.marker = marker;
      this.gorgeObjects.push([marker, cell]);
    }
    return true;
  }

  /** Object that shows the new terrain of a changed cell (null: the cube does). */
  _changeMarker(cell, onCube) {
    let marker = null;
    if (cell.type === "Boulders" || cell.type === "Ventifacts") {
      marker = this.rocks.create(cell);
    } else if (!onCube) {
      // The gorge surface is one mesh: a darker patch marks the broken edge.
      marker = new THREE.Mesh(
        new THREE.CircleGeometry(0.48, 6).rotateX(-Math.PI / 2),
        new THREE.MeshStandardMaterial({
          color: 0x5a2a1c,
          roughness: 1,
          transparent: true,
          opacity: 0.75,
          depthWrite: false,
          polygonOffset: true,
          polygonOffsetFactor: -2,
        }),
      );
    }
    if (!marker) {
      return null;
    }
    const parent = this.objectGroup ?? this.cubeByCell.get(`${cell.x},${cell.y}`)?.parent;
    if (!parent) {
      return null;
    }
    if (this.gorgeSurface) {
      const [x, z] = centeredCellPosition(cell, this.terrain.width, this.terrain.height);
      marker.position.set(x, this.heightAt(cell.x, cell.y) + 0.01, z);
    } else {
      marker.position.set(cell.x, this.heightAt(cell.x, cell.y), cell.y);
    }
    parent.add(marker);
    return marker;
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
    if (this.gorgeSurface) {
      const worldX = x - (this.terrain.width - 1) / 2;
      const worldZ = y - (this.terrain.height - 1) / 2;
      return this.gorgeSurface.terrainHeightAt(worldX, worldZ) * this.exaggeration;
    }
    const base = this.cellHeights.get(`${x},${y}`) ?? 0.15;
    return this.terrain?.gorge_role
      ? 0.15 + (base - 0.15) * this.exaggeration
      : base;
  }

  setExaggeration(exaggeration) {
    if (!this.gorgeSurface || !this.terrain) {
      return;
    }
    this.exaggeration = exaggeration;
    this.surfaceGroup.scale.y = exaggeration;
    for (const [object, cell] of this.gorgeObjects) {
      object.position.y = this.heightAt(cell.x, cell.y);
    }
  }

  setGorgeOverlay(enabled) {
    if (this.gorgeOverlayMesh) {
      this.gorgeOverlayMesh.visible =
        enabled && this.lightDebugMode !== "tint";
    }
  }

  terrainNormalAt(x, y) {
    if (!this.gorgeSurface) {
      return [0, 1, 0];
    }
    const worldX = x - (this.terrain.width - 1) / 2;
    const worldZ = y - (this.terrain.height - 1) / 2;
    const normal = this.gorgeSurface.terrainNormalAt(worldX, worldZ);
    const scaled = [
      normal[0],
      normal[1] / this.exaggeration,
      normal[2],
    ];
    const length = Math.hypot(...scaled) || 1;
    return scaled.map((value) => value / length);
  }

  /**
   * @param {{width: number, height: number, cells: Array<object>}} terrain Terrain payload.
   * @returns {THREE.Group} Centered terrain group.
   */
  create(terrain) {
    this.terrain = terrain;
    const hasGorges = Array.isArray(terrain.gorge_role);
    if (hasGorges) {
      const group = new THREE.Group();
      const surfaceGroup = new THREE.Group();
      const cubeGroup = new THREE.Group();
      const objectGroup = new THREE.Group();
      const { cubeCells } = partitionGorgeCells(terrain);
      const metresPerUnit = Number(terrain.view_metres_per_unit) || 20;
      this.relief ??= reliefBoostForTerrain(terrain);
      const tintEnabled = ![
        "albedo",
        "normals",
        "uniform",
        "notint",
      ].includes(this.lightDebugMode);
      this.surfaceGroup = surfaceGroup;
      const data = buildGorgeTerrainMesh(terrain, 1, {
        relief: this.relief,
        depthDarkening: this.depthDarkening,
        tintEnabled,
      });
      this.gorgeSurface = data;
      for (const [className, indices] of Object.entries(data.groups)) {
        const geometry = new THREE.BufferGeometry();
        geometry.setAttribute("position", new THREE.BufferAttribute(data.positions, 3));
        geometry.setAttribute("normal", new THREE.BufferAttribute(data.normals, 3));
        geometry.setAttribute("uv", new THREE.BufferAttribute(data.uvs, 2));
        geometry.setAttribute("color", new THREE.BufferAttribute(data.colors, 3));
        geometry.setIndex(new THREE.BufferAttribute(indices, 1));
        const representative = terrain.cells.find((cell) => cell.type === className);
        const material = this.lightDebugMode === "normals"
          ? new THREE.MeshNormalMaterial()
          : this.lightDebugMode === "tint"
            ? new THREE.MeshBasicMaterial({ vertexColors: true })
            : this.grid.materials.create(
              representative ?? { type: "SafeRegolith", x: 0, y: 0 },
              {
                unlit: this.lightDebugMode === "albedo",
                vertexColors: true,
              },
            );
        const mesh = new THREE.Mesh(geometry, material);
        mesh.castShadow = false;
        mesh.receiveShadow = false;
        for (const layer of gorgeFillLayersForClass(terrain, className)) {
          mesh.layers.enable(layer);
        }
        surfaceGroup.add(mesh);
        this.cubes.push(mesh);
      }
      const skirtGeometry = new THREE.BufferGeometry();
      skirtGeometry.setAttribute("position", new THREE.BufferAttribute(data.positions, 3));
      skirtGeometry.setAttribute("normal", new THREE.BufferAttribute(data.skirtNormals, 3));
      skirtGeometry.setAttribute("color", new THREE.BufferAttribute(data.colors, 3));
      skirtGeometry.setIndex(new THREE.BufferAttribute(data.skirts, 1));
      const skirtMaterial = new THREE.MeshStandardMaterial({
        color: 0x4a3024,
        roughness: 0.95,
        vertexColors: true,
      });
      const skirt = new THREE.Mesh(
        skirtGeometry,
        this.lightDebugMode === "normals"
          ? new THREE.MeshNormalMaterial()
          : this.lightDebugMode === "albedo"
            ? new THREE.MeshBasicMaterial({ color: 0x4a3024 })
            : this.lightDebugMode === "tint"
              ? new THREE.MeshBasicMaterial({ vertexColors: true })
            : skirtMaterial,
      );
      skirt.castShadow = false;
      skirt.receiveShadow = false;
      surfaceGroup.add(skirt);
      this.cubes.push(skirt);

      const overlayGeometry = new THREE.BufferGeometry();
      overlayGeometry.setAttribute(
        "position",
        new THREE.BufferAttribute(data.overlayPositions, 3),
      );
      overlayGeometry.setAttribute(
        "color",
        new THREE.BufferAttribute(data.overlayColors, 3),
      );
      overlayGeometry.setIndex(new THREE.BufferAttribute(data.overlayIndices, 1));
      overlayGeometry.computeVertexNormals();
      const overlay = new THREE.Mesh(
        overlayGeometry,
        new THREE.MeshBasicMaterial({
          vertexColors: true,
          transparent: true,
          opacity: 0.62,
          depthWrite: false,
          polygonOffset: true,
          polygonOffsetFactor: -1,
        }),
      );
      overlay.castShadow = false;
      overlay.receiveShadow = false;
      overlay.visible = false;
      this.gorgeOverlayMesh = overlay;
      surfaceGroup.add(overlay);

      cubeGroup.position.set(
        -(terrain.width - 1) / 2,
        0,
        -(terrain.height - 1) / 2,
      );
      for (const cell of cubeCells) {
        const heightM = displayHeightM(
          Number(cell.height_m),
          this.relief.lowestPlateauHeightM,
          this.relief.boostFactor,
        );
        const height = gorgeCubeHeight(heightM, metresPerUnit);
        this.cellHeights.set(`${cell.x},${cell.y}`, height);
        const cube = this.grid.createCube(cell, height, {
          unlit: this.lightDebugMode === "albedo",
          normals: this.lightDebugMode === "normals",
        });
        cube.castShadow = false;
        cube.receiveShadow = false;
        cubeGroup.add(cube);
        this.cubes.push(cube);
      }
      cubeGroup.add(this.grid.createHelper(
        terrain.width,
        terrain.height,
        cubeCells,
        (cell) => gorgeCubeHeight(
          displayHeightM(
            Number(cell.height_m),
            this.relief.lowestPlateauHeightM,
            this.relief.boostFactor,
          ),
          metresPerUnit,
        ),
      ));
      surfaceGroup.add(cubeGroup);

      for (const cell of terrain.cells) {
        const [x, z] = centeredCellPosition(cell, terrain.width, terrain.height);
        const surfaceY = this.heightAt(cell.x, cell.y);
        if (cell.type === "DustStorm") {
          const effect = this.dustStorm.create();
          effect.position.set(x, surfaceY, z);
          objectGroup.add(effect);
          this.gorgeObjects.push([effect, cell]);
        } else if (cell.type === "Boulders" || cell.type === "Ventifacts") {
          const cluster = this.rocks.create(cell);
          cluster.position.set(x, surfaceY, z);
          objectGroup.add(cluster);
          this.gorgeObjects.push([cluster, cell]);
        }
      }

      group.add(surfaceGroup, objectGroup);
      group.position.set(0, 0, 0);
      this.objectGroup = objectGroup;
      return group;
    }
    const elevationUnitM = Number(terrain.elevation_unit_m) || 10;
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
      const height = hasGorges
        ? gorgeCubeHeight(
          cell.elevation_m ?? elevation * elevationUnitM,
          Number(terrain.view_metres_per_unit) || 20,
        )
        : legacyCubeHeight(elevation, minimum, range);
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
