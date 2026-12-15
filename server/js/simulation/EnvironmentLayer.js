/**
 * Shows the meteor showers of the Python simulation (src/environment/events.py).
 *
 * The simulation decides everything; this layer only draws it:
 *   - warning sign (phase "warning"): the sky turns to the sign colour with
 *     flashes on the horizon and a low rumble (camera shake),
 *   - impacts (snapshot.environment.impacts): one bolide of the
 *     MeteorShower animation per impact, landing on the simulated cell,
 *   - the impact field when it lands: the cell hit (a rover there is
 *     destroyed) and the rings of cells the fragments reach, up to
 *     `impact_radius` (MeteorConfig.hull_damage).
 * No random background bolides: every meteor on screen is a simulated one.
 */
import * as THREE from "three";
import { cellsWithin } from "../core/HexGrid.js";
import { EffectPool, GroundSampler, randRange } from "../hazards/HazardFx.js";
import { MeteorShower } from "../hazards/MeteorShower.js";

const SIGN_FLASH_COLOR = 0xcfe0ff;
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
    // Created on the first snapshot with meteors on (no extra lights otherwise).
    this.effects = null;
    this.meteors = null;
    this._meteorHooks = {
      shake: (amount) => this.view.shake?.(amount),
      onImpact: (meteor) => this._showField(meteor.tag),
    };
    // Background colour this layer wrote last; anything else in the scene
    // background was written by someone else (e.g. the storm scenario).
    this._written = null;
    this.baseBackground = this.scene.background.clone();
    this.signColor = new THREE.Color(0x8cb4ff);
    this.sign = 0;
    this.targetSign = 0;
    this.flashTimer = 0;
    this.center = null;
    this.radius = 8;
    this.lastStep = -1;
    this.launchedSteps = new Set();
    this.phase = "idle";
  }

  /**
   * @param {object} snapshot Simulation snapshot.
   * @param {{durationMs?: number}} options Duration of one displayed step.
   */
  apply(snapshot, { durationMs = 450 } = {}) {
    const env = snapshot.environment;
    if (!env || !env.enabled) {
      this.targetSign = 0;
      return;
    }
    this._ensureEffects();
    if (snapshot.step < this.lastStep) {
      this.reset();
    }
    this.lastStep = snapshot.step;
    this.phase = env.phase;
    this.targetSign = env.cs_active ? 1 : 0;
    if (env.cs_active && env.sky_color) {
      this.signColor.set(env.sky_color);
    }
    this.center = env.center ? this.ground.toWorld(env.center[0], env.center[1]) : null;
    this.radius = env.radius ?? Math.max(this.view.terrain.width, this.view.terrain.height) / 2;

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
    this.effects = new EffectPool(this.group, 3);
    this.meteors = new MeteorShower(this.group, this.ground, this.effects, this._meteorHooks);
  }

  update(dt) {
    const previous = this.sign;
    const rate = this.targetSign > this.sign ? 1.6 : 0.8;
    this.sign += Math.sign(this.targetSign - this.sign) * Math.min(Math.abs(this.targetSign - this.sign), dt * rate);
    if (this.sign > 0.001 || previous > 0.001) {
      // Tint the sky someone else drew this frame (a storm scenario), or our
      // own base sky when the background is still the colour we wrote.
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
        this.effects?.flash(point, { color: SIGN_FLASH_COLOR, size: randRange(3, 6), life: 0.35 });
        this.effects?.light(point, { color: SIGN_FLASH_COLOR, intensity: 25, distance: 20, life: 0.4 });
        this.view.shake?.(0.04);
      }
    }
    this.meteors?.update(dt);
    this.effects?.update(dt);
  }

  reset() {
    this.meteors?.clear();
    this.effects?.clear();
    this.launchedSteps.clear();
    if (this.sign > 0.001 || this._written) {
      this.scene.background.copy(this.baseBackground);
    }
    this.sign = 0;
    this.targetSign = 0;
    this._written = null;
  }
}
