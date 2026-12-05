/**
 * Carves a meandering ravine (gorge) into the cube terrain and animates
 * the cubes sinking / rising. The floor is three cells wide, the rims are
 * raised into steep walls so that the rover can drive along the edge or
 * through the bottom of the gorge.
 */
import * as THREE from "three";
import { clamp01, ease } from "./HazardFx.js";

const FLOOR_HALF_WIDTH = 1;
const FLOOR_HEIGHT = 0.08;
const RIM_HEIGHT = 2.6;
const CARVE_SECONDS = 2.2;

export class Ravine {
  /**
   * @param {object} terrain Terrain payload.
   * @param {object} terrainRenderer TerrainRenderer with setHeight().
   * @param {import("./HazardFx.js").GroundSampler} ground
   * @param {import("./HazardFx.js").EffectPool} effects
   */
  constructor(terrain, terrainRenderer, ground, effects) {
    this.terrain = terrain;
    this.renderer = terrainRenderer;
    this.ground = ground;
    this.effects = effects;
    this.active = false;
    this.animating = null;
    this.original = new Map();
    this.target = new Map();
    this.hiddenOverlays = [];
    this.swappedMaterials = new Map();
    this.collapsed = new Map();
    const wallTexture = terrainRenderer.assets?.cubeTextures?.SteepSlope;
    this.wallMaterial = new THREE.MeshStandardMaterial({ map: wallTexture ?? null, color: 0xd9a27e, roughness: 0.95 });
    this.centerRow = Math.floor(terrain.height / 2);
    this.centers = [];
    for (let gx = 0; gx < terrain.width; gx += 1) {
      const offset = 2.2 * Math.sin(gx * 0.21) + 1.0 * Math.sin(gx * 0.067 + 1.3);
      const center = Math.round(this.centerRow + offset);
      this.centers.push(Math.max(4, Math.min(terrain.height - 5, center)));
    }
    // Keep consecutive columns at most one row apart so the walls stay continuous.
    for (let gx = 1; gx < this.centers.length; gx += 1) {
      const delta = this.centers[gx] - this.centers[gx - 1];
      if (Math.abs(delta) > 1) {
        this.centers[gx] = this.centers[gx - 1] + Math.sign(delta);
      }
    }
  }

  /** Signed row distance of a cell from the ravine axis. */
  offset(gx, gy) {
    return gy - this.centers[gx];
  }

  isFloor(gx, gy) {
    return Math.abs(this.offset(gx, gy)) <= FLOOR_HALF_WIDTH;
  }

  /** World point on the ravine floor axis. */
  floorPoint(gx) {
    return this.ground.toWorld(gx, this.centers[gx]);
  }

  /** World point on the rim (side = +1 south, -1 north). */
  rimPoint(gx, side = 1) {
    return this.ground.toWorld(gx, this.centers[gx] + side * (FLOOR_HALF_WIDTH + 1));
  }

  rimCell(gx, side = 1) {
    return [gx, this.centers[gx] + side * (FLOOR_HALF_WIDTH + 1)];
  }

  get floorHeight() {
    return FLOOR_HEIGHT;
  }

  get rimHeight() {
    return RIM_HEIGHT;
  }

  _plan() {
    this.original.clear();
    this.target.clear();
    for (let gx = 0; gx < this.terrain.width; gx += 1) {
      for (let gy = 0; gy < this.terrain.height; gy += 1) {
        const distance = Math.abs(this.offset(gx, gy));
        if (distance > FLOOR_HALF_WIDTH + 3) {
          continue;
        }
        const current = this.renderer.heightAt(gx, gy);
        let height;
        if (distance <= FLOOR_HALF_WIDTH) {
          height = FLOOR_HEIGHT + ((gx * 7 + gy * 3) % 5) * 0.012;
        } else if (distance === FLOOR_HALF_WIDTH + 1) {
          height = RIM_HEIGHT;
        } else if (distance === FLOOR_HALF_WIDTH + 2) {
          height = Math.max(current, RIM_HEIGHT - 0.25);
        } else {
          height = Math.max(current, RIM_HEIGHT * 0.55 + current * 0.4);
        }
        const key = `${gx},${gy}`;
        this.original.set(key, current);
        this.target.set(key, height);
      }
    }
  }

  /** Animates the carving; resolves after the cubes have settled. */
  carve() {
    if (this.active) {
      return Promise.resolve();
    }
    this._plan();
    this.active = true;
    for (const key of this.target.keys()) {
      const [gx, gy] = key.split(",").map(Number);
      const overlay = this.renderer.overlayByCell.get(key);
      if (overlay && overlay.visible) {
        overlay.visible = false;
        this.hiddenOverlays.push(overlay);
      }
      // Walls read as bare rock (dark DeepShadow cubes would turn into black slabs).
      const cube = this.renderer.cubeByCell.get(key);
      if (cube && !this.isFloor(gx, gy) && !this.swappedMaterials.has(key)) {
        this.swappedMaterials.set(key, cube.material);
        cube.material = this.wallMaterial;
      }
    }
    return this._animate(this.original, this.target, true);
  }

  /** Fills the ravine back in. */
  fill() {
    if (!this.active) {
      return Promise.resolve();
    }
    this.repair();
    const current = new Map();
    for (const key of this.original.keys()) {
      const [gx, gy] = key.split(",").map(Number);
      current.set(key, this.renderer.heightAt(gx, gy));
    }
    this.active = false;
    return this._animate(current, this.original, false).then(() => {
      for (const overlay of this.hiddenOverlays) {
        overlay.visible = true;
      }
      this.hiddenOverlays = [];
      this._restoreMaterials();
    });
  }

  _restoreMaterials() {
    for (const [key, material] of this.swappedMaterials) {
      const cube = this.renderer.cubeByCell.get(key);
      if (cube) {
        cube.material = material;
      }
    }
    this.swappedMaterials.clear();
  }

  /** Instantly restores the original heights (scene reset). */
  restoreNow() {
    this.collapsed.clear();
    for (const [key, height] of this.original) {
      const [gx, gy] = key.split(",").map(Number);
      this.renderer.setHeight(gx, gy, height);
    }
    for (const overlay of this.hiddenOverlays) {
      overlay.visible = true;
    }
    this.hiddenOverlays = [];
    this._restoreMaterials();
    this.active = false;
    this.animating = null;
  }

  /** Sinks one rim cell (edge collapse). */
  collapseCell(gx, gy, seconds = 0.6) {
    const key = `${gx},${gy}`;
    const start = this.renderer.heightAt(gx, gy);
    const end = FLOOR_HEIGHT + 0.35;
    if (!this.original.has(key)) {
      this.original.set(key, start);
    }
    if (!this.collapsed.has(key)) {
      this.collapsed.set(key, start);
    }
    let elapsed = 0;
    const stepper = (dt) => {
      elapsed += dt;
      const t = clamp01(elapsed / seconds);
      this.renderer.setHeight(gx, gy, start + (end - start) * (t * t));
      return t < 1;
    };
    return stepper;
  }

  /** Rebuilds rim cells that collapsed in an earlier run. */
  repair() {
    for (const [key, height] of this.collapsed) {
      const [gx, gy] = key.split(",").map(Number);
      this.renderer.setHeight(gx, gy, height);
    }
    this.collapsed.clear();
  }

  _animate(from, to, carving) {
    return new Promise((resolve) => {
      let elapsed = 0;
      let dustTimer = 0;
      this.animating = (dt) => {
        elapsed += dt;
        dustTimer += dt;
        const t = clamp01(elapsed / CARVE_SECONDS);
        for (const [key, end] of to) {
          const [gx, gy] = key.split(",").map(Number);
          const start = from.get(key) ?? end;
          // Wave travelling along the ravine axis.
          const local = clamp01(t * 1.6 - (gx / this.terrain.width) * 0.6);
          this.renderer.setHeight(gx, gy, start + (end - start) * ease(local));
        }
        if (dustTimer > 0.12 && t < 0.95) {
          dustTimer = 0;
          const gx = Math.floor(clamp01(t * 1.6 - 0.1) * (this.terrain.width - 1));
          const point = this.floorPoint(gx);
          point.y = carving ? RIM_HEIGHT * 0.6 : FLOOR_HEIGHT + 0.4;
          this.effects.dust(point, { count: 3, spread: 1.4, size: 1.4, life: 2.4, opacity: 0.4 });
        }
        if (t >= 1) {
          this.animating = null;
          resolve();
        }
      };
    });
  }

  update(dt) {
    this.animating?.(dt);
  }

  /** Centre of the ravine as a world vector, for the camera. */
  focusPoint(gx = Math.floor(this.terrain.width / 2)) {
    const point = this.floorPoint(gx);
    point.y = RIM_HEIGHT * 0.5;
    return point;
  }
}

export const RAVINE_CONSTANTS = { FLOOR_HALF_WIDTH, FLOOR_HEIGHT, RIM_HEIGHT };
