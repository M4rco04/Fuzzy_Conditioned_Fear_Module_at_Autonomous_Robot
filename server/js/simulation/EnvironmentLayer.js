/**
 * Shows the sudden hazards of the Python simulation (src/environment/events.py).
 *
 * The simulation decides everything; this layer only draws it:
 *   - meteor shower: the sign in the sky (phase "warning") with flashes on
 *     the horizon and a low rumble; one bolide of the MeteorShower animation
 *     per impact (snapshot.environment.impacts), landing on the simulated
 *     cell, and the impact field when it lands: the cell hit (a rover there
 *     is destroyed) and the rings the fragments reach (MeteorConfig.hull_damage);
 *   - storm: the sky darkens and turns violet (its warning), then the dust,
 *     the fog and a bolt for every simulated lightning strike
 *     (environment.hazards.storm.strikes), on the rover that drew it;
 *   - rock avalanche: the ground trembles at the foot of a wall (camera
 *     shake, dust), then rocks come down from the nearest steep wall onto
 *     every cell the simulation hit (environment.hazards.rockfall.rocks);
 *   - edge collapse: the rim tilts and cracks, then breaks off in a burst of
 *     dust and debris (environment.hazards.collapse.collapsed);
 *   - changes of the terrain (environment.terrain_changes): a boulder left
 *     by rocks, a broken edge (TerrainRenderer.changeCell), undone on reset.
 * No random background effects: everything on screen is simulated.
 */
import * as THREE from "three";
import { cellsWithin } from "../core/HexGrid.js";
import { EffectPool, GroundSampler, randRange } from "../hazards/HazardFx.js";
import { MeteorShower } from "../hazards/MeteorShower.js";
import { RockAvalanche } from "../hazards/RockAvalanche.js";
import { StormEffect } from "../hazards/StormEffect.js";

const SIGN_FLASH_COLOR = 0xcfe0ff;
const STORM_FLASH_COLOR = 0xe2c8ff;
const STORM_SKY = "#78288c";
// Impact field by distance from the cell hit: the hit itself (destroys a
// rover in the open), next to it (35 hull), two cells away (8.75 hull),
// three cells away (3.89 hull).
const FIELD_STYLE = [
  { color: 0xff3b2f, opacity: 0.8 },
  { color: 0xff8c42, opacity: 0.5 },
  { color: 0xffd166, opacity: 0.32 },
  { color: 0xfff1a8, opacity: 0.18 },
];
const FIELD_LIFE = 1.8;
const FIELD_LIFT = 0.05;
// Seconds the fallen rocks lie before they are cleared (a boulder that
// stays is part of the terrain then).
const ROCKS_LINGER = 4;

function busy(state) {
  return Boolean(state?.enabled && (state.phase === "warning" || state.active));
}

export class EnvironmentLayer {
  /**
   * @param {import("../scene/TerrainScene.js").TerrainScene} terrainScene
   */
  constructor(terrainScene) {
    this.view = terrainScene;
    this.scene = terrainScene.scene;
    this.group = new THREE.Group();
    this.group.name = "simulation-environment";
    this.scene.add(this.group);
    this.ground = new GroundSampler(terrainScene.terrain, terrainScene.terrainRenderer);
    // Created on the first snapshot with a hazard on (no extra lights otherwise).
    this.effects = null;
    this.meteors = null;
    this.storm = null;
    this.avalanche = null;
    this._meteorHooks = {
      shake: (amount) => this.view.shake?.(amount),
      onImpact: (meteor) => this._showField(meteor.tag),
    };
    // Background colour this layer wrote last; anything else in the scene
    // background was written by someone else (e.g. the storm effect).
    this._written = null;
    this.baseBackground = this.scene.background.clone();
    this.signColor = new THREE.Color(0x8cb4ff);
    this.flashColor = SIGN_FLASH_COLOR;
    this.sign = 0;
    this.targetSign = 0;
    this.flashTimer = 0;
    this.center = null;
    this.radius = 8;
    this.lastStep = -1;
    this.launchedSteps = new Set();
    this.phase = "idle";
    // Ground signals: the tremor near a wall foot, the tilt of a rim.
    this.tremor = 0;
    this.tremorCells = [];
    this.tremorTimer = 0;
    this.tiltCells = [];
    this.tiltTimer = 0;
    this.rocksLeft = 0;
    this.rockfallActive = false;
    // Terrain changes already shown, and the walls rocks come down from.
    this.changesShown = 0;
    this.cellTypes = null;
  }

  /**
   * @param {object} snapshot Simulation snapshot.
   * @param {{durationMs?: number}} options Duration of one displayed step.
   */
  apply(snapshot, { durationMs = 450 } = {}) {
    const env = snapshot.environment;
    if (!env || !(env.hazards_enabled ?? env.enabled)) {
      this.targetSign = 0;
      this.storm?.stop();
      this.tremor = 0;
      this.tiltCells = [];
      return;
    }
    this._ensureEffects();
    if (snapshot.step < this.lastStep) {
      this.reset();
    }
    this.lastStep = snapshot.step;
    this._showTerrainChanges(env.terrain_changes ?? []);

    const hazards = env.hazards ?? {};
    const storm = hazards.storm;
    const rockfall = hazards.rockfall;
    const collapse = hazards.collapse;
    this.phase = env.phase;

    // The sky shows one sign at a time: the meteor sign or the storm sky.
    if (env.enabled && env.cs_active) {
      this.targetSign = 1;
      if (env.sky_color) {
        this.signColor.set(env.sky_color);
      }
      this.flashColor = SIGN_FLASH_COLOR;
      this._setZone(env.center, env.radius);
    } else if (busy(storm)) {
      this.targetSign = 1;
      this.signColor.set(storm.sky_color ?? STORM_SKY);
      this.flashColor = STORM_FLASH_COLOR;
      this._setZone(storm.center, storm.radius);
    } else {
      this.targetSign = 0;
    }
    if (storm?.enabled && storm.active) {
      const center = storm.center ? this.ground.toWorld(storm.center[0], storm.center[1]) : new THREE.Vector3();
      if (!this.storm.active || this.storm.targetIntensity === 0) {
        this.storm.start(center);
      }
    } else if (this.storm?.active) {
      this.storm.stop();
    }

    this.tremor = busy(rockfall) ? (rockfall.active ? 0.05 : 0.025) : 0;
    this.tremorCells = busy(rockfall) ? rockfall.zone ?? [] : [];
    this.tiltCells = collapse?.enabled && collapse.phase === "warning" ? collapse.zone ?? [] : [];
    if (this.rockfallActive && !rockfall?.active) {
      this.rocksLeft = ROCKS_LINGER;
    }
    this.rockfallActive = Boolean(rockfall?.active);

    if (this.launchedSteps.has(env.step)) {
      return;
    }
    this.launchedSteps.add(env.step);
    if (this.launchedSteps.size > 200) {
      this.launchedSteps.clear();
      this.launchedSteps.add(env.step);
    }
    // The bolide lands before the next snapshot arrives.
    const flightTime = Math.max(0.25, Math.min(1.2, (0.9 * durationMs) / 1000));
    const radius = Number(env.impact_radius ?? 3);
    for (const impact of env.impacts ?? []) {
      const target = this.ground.toWorld(impact.position[0], impact.position[1]);
      this.meteors.launch(target, {
        flightTime,
        size: impact.power ?? 0.2,
        tag: { cell: impact.position, radius },
      });
    }
    for (const strike of storm?.strikes ?? []) {
      const target = this.ground.toWorld(strike.position[0], strike.position[1]);
      this.storm.strike(target, { power: strike.rover_id == null ? 0.9 : 1.2 });
    }
    for (const rock of rockfall?.rocks ?? []) {
      this._dropRock(rock.position, durationMs);
    }
    for (const cell of collapse?.collapsed ?? []) {
      this._breakEdge(cell);
    }
  }

  _setZone(center, radius) {
    this.center = center ? this.ground.toWorld(center[0], center[1]) : null;
    this.radius = radius ?? Math.max(this.view.terrain.width, this.view.terrain.height) / 2;
  }

  /** Terrain of a cell as the viewer knows it (changes included). */
  _typeAt(x, y) {
    if (!this.cellTypes) {
      this.cellTypes = new Map(this.view.terrain.cells.map((cell) => [`${cell.x},${cell.y}`, cell]));
    }
    return this.cellTypes.get(`${x},${y}`)?.type;
  }

  /** Nearest steep wall within three cells of (x, y), or null. */
  _nearestWall(position) {
    let best = null;
    for (const { cell, distance } of cellsWithin(position, 3, this.view.terrain)) {
      if (distance > 0 && this._typeAt(cell[0], cell[1]) === "SteepSlope" && (!best || distance < best.distance)) {
        best = { cell, distance };
      }
    }
    return best?.cell ?? null;
  }

  /** Rocks come down from the nearest wall onto the cell they hit. */
  _dropRock(position, durationMs) {
    const target = this.ground.toWorld(position[0], position[1]);
    const wall = this._nearestWall(position);
    const from = wall ? this.ground.toWorld(wall[0], wall[1]) : target.clone();
    from.y = Math.max(from.y, target.y) + 1.4;
    const spread = Math.max(0.05, Math.min(0.5, (0.6 * durationMs) / 1000));
    for (let index = 0; index < 3; index += 1) {
      const jitter = new THREE.Vector3(randRange(-0.25, 0.25), randRange(0, 0.4), randRange(-0.25, 0.25));
      this.avalanche.drop(from.clone().add(jitter), target, { delay: randRange(0, spread) });
    }
    this.effects.dust(from, { count: 3, spread: 0.8, size: 1.0, life: 2.4, opacity: 0.45 });
    this.view.shake?.(0.05);
  }

  /** The rim breaks off: dust and debris, the cell sinks (terrain change). */
  _breakEdge(position) {
    const point = this.ground.toWorld(position[0], position[1]);
    this.effects.dust(point, { count: 8, spread: 0.7, size: 1.1, life: 2.8, opacity: 0.6 });
    this.effects.debris(point, this.ground, { count: 10, speed: 2.4, size: 0.06, life: 2.2 });
    this.effects.flash(point, { color: 0xffb070, size: 2, life: 0.3 });
    this.view.shake?.(0.15);
  }

  /** Terrain changes not shown yet (all of them again after a reset). */
  _showTerrainChanges(changes) {
    const renderer = this.view.terrainRenderer;
    if (!renderer?.changeCell) {
      return;
    }
    if (changes.length < this.changesShown) {
      this._restoreTerrain();
    }
    for (let index = this.changesShown; index < changes.length; index += 1) {
      renderer.changeCell(changes[index]);
    }
    this.changesShown = changes.length;
  }

  _restoreTerrain() {
    const renderer = this.view.terrainRenderer;
    for (const [key, entry] of [...(renderer?.changedCells ?? new Map())]) {
      const [x, y] = key.split(",").map(Number);
      renderer.changeCell({ x, y, type: entry.type, color: entry.color });
    }
    this.changesShown = 0;
  }

  /** The cell hit and the rings of cells its fragments reach, fading out. */
  _showField(tag) {
    if (!tag || !Array.isArray(tag.cell) || !this.effects) {
      return;
    }
    const rings = new Map();
    for (const { cell, distance } of cellsWithin(tag.cell, tag.radius, this.view.terrain)) {
      if (!rings.has(distance)) {
        rings.set(distance, []);
      }
      rings.get(distance).push(cell);
    }
    const matrix = new THREE.Matrix4();
    for (const [distance, cells] of rings) {
      const style = FIELD_STYLE[Math.min(distance, FIELD_STYLE.length - 1)];
      const mesh = new THREE.InstancedMesh(
        new THREE.CircleGeometry(0.46, 6).rotateX(-Math.PI / 2),
        new THREE.MeshBasicMaterial({
          color: style.color,
          transparent: true,
          opacity: style.opacity,
          side: THREE.DoubleSide,
          depthWrite: false,
        }),
        cells.length,
      );
      cells.forEach(([x, y], index) => {
        const world = this.ground.toWorld(x, y);
        matrix.makeTranslation(world.x, world.y + FIELD_LIFT, world.z);
        mesh.setMatrixAt(index, matrix);
      });
      mesh.instanceMatrix.needsUpdate = true;
      mesh.renderOrder = 3;
      this.effects.add(mesh, FIELD_LIFE, (object, t) => {
        object.material.opacity = style.opacity * (1 - t) * (1 - t);
      });
    }
  }

  _ensureEffects() {
    if (this.effects) {
      return;
    }
    const shake = (amount) => this.view.shake?.(amount);
    this.effects = new EffectPool(this.group, 3);
    this.meteors = new MeteorShower(this.group, this.ground, this.effects, this._meteorHooks);
    this.storm = new StormEffect(this.view, this.group, this.effects, {
      shake,
      groundAt: (x, z) => this.ground.heightAt(x, z),
    });
    this.avalanche = new RockAvalanche(this.group, this.view.assets, this.ground, this.effects, { shake });
  }

  _randomCell(cells) {
    const cell = cells[Math.floor(Math.random() * cells.length)];
    return this.ground.toWorld(cell[0], cell[1]);
  }

  update(dt) {
    // The storm draws its own sky first; the sign tints whatever is there.
    this.storm?.update(dt);
    const previous = this.sign;
    const rate = this.targetSign > this.sign ? 1.6 : 0.8;
    this.sign += Math.sign(this.targetSign - this.sign) * Math.min(Math.abs(this.targetSign - this.sign), dt * rate);
    if (this.sign > 0.001 || previous > 0.001) {
      // Tint the sky someone else drew this frame (the storm), or our own
      // base sky when the background is still the colour we wrote.
      const own = this._written && this.scene.background.equals(this._written);
      const base = own ? this.baseBackground : this.scene.background.clone();
      const background = base.clone().lerp(this.signColor.clone().multiplyScalar(0.35), this.sign);
      this.scene.background.copy(background);
      this._written = this.sign > 0.001 ? background.clone() : null;
    }
    if (this.sign > 0.3 && this.center) {
      this.flashTimer -= dt;
      if (this.flashTimer <= 0) {
        this.flashTimer = randRange(0.45, 1.2);
        const angle = Math.random() * Math.PI * 2;
        const distance = this.radius * randRange(0.8, 1.3);
        const point = this.center.clone().add(new THREE.Vector3(Math.cos(angle) * distance, randRange(3, 6), Math.sin(angle) * distance));
        this.effects?.flash(point, { color: this.flashColor, size: randRange(3, 6), life: 0.35 });
        this.effects?.light(point, { color: this.flashColor, intensity: 25, distance: 20, life: 0.4 });
        this.view.shake?.(0.04);
      }
    }
    if (this.tremor > 0) {
      this.tremorTimer -= dt;
      if (this.tremorTimer <= 0) {
        this.tremorTimer = randRange(0.15, 0.35);
        this.view.shake?.(this.tremor);
        if (this.tremorCells.length && Math.random() < 0.5) {
          this.effects?.dust(this._randomCell(this.tremorCells), { count: 1, spread: 0.4, size: 0.5, life: 1.4, opacity: 0.35 });
        }
      }
    }
    if (this.tiltCells.length) {
      this.tiltTimer -= dt;
      if (this.tiltTimer <= 0) {
        this.tiltTimer = randRange(0.3, 0.7);
        const point = this._randomCell(this.tiltCells);
        this.effects?.flash(point.clone().add(new THREE.Vector3(0, 0.1, 0)), { color: 0xffa25a, size: 0.8, life: 0.25 });
        this.effects?.debris(point, this.ground, { count: 2, speed: 0.8, size: 0.03, life: 1.0 });
        this.view.shake?.(0.02);
      }
    }
    if (this.rocksLeft > 0) {
      this.rocksLeft -= dt;
      if (this.rocksLeft <= 0) {
        this.avalanche?.clear();
      }
    }
    this.meteors?.update(dt);
    this.avalanche?.update(dt);
    this.effects?.update(dt);
  }

  reset() {
    this.meteors?.clear();
    this.storm?.clearNow();
    this.avalanche?.clear();
    this.effects?.clear();
    this.launchedSteps.clear();
    this._restoreTerrain();
    if (this.sign > 0.001 || this._written) {
      this.scene.background.copy(this.baseBackground);
    }
    this.sign = 0;
    this.targetSign = 0;
    this._written = null;
    this.tremor = 0;
    this.tremorCells = [];
    this.tiltCells = [];
    this.rocksLeft = 0;
    this.rockfallActive = false;
  }
}
