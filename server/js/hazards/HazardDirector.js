/**
 * Demonstrations of three hazards the simulation does not model yet: an
 * electrified dust storm, a collapsing ravine edge and a rock avalanche in
 * the ravine. A separate demonstration rover plays them, and its reactions
 * come from conditioned fear (ConditionedFear.js; Bielecki et al. 2017,
 * Bielecki & Bielecki 2025):
 *
 *   - the first time, the signs that come before the accident mean nothing
 *     to the rover: it drives on, is hurt, and the alarm stores the signs
 *     held in its short-term memory as a danger pattern;
 *   - the next time the same signs raise that fear, and the rover withdraws
 *     before the accident happens.
 *
 * The hull is kept between runs until Reset, so the control rover without
 * conditioned fear is destroyed by its fourth accident.
 *
 * Display only: nothing here changes the Python simulation. The meteor
 * shower is not a demonstration: the hazard panel starts it in the
 * simulation, where it hits the simulated rovers (src/environment/events.py).
 */
import * as THREE from "three";
import { RoverModel } from "../rover/RoverModel.js";
import { ConditionedFear, RESPONSE_LEVEL } from "./ConditionedFear.js";
import { EffectPool, GroundSampler, TerrainBody, clamp01, glowTexture, randRange, smokeTexture } from "./HazardFx.js";
import { Ravine } from "./Ravine.js";
import { RockAvalanche } from "./RockAvalanche.js";
import { StormEffect } from "./StormEffect.js";

const SCENARIO_ROVER_ID = 90;
const FEAR_COLOR = 0xff5a4a;
/** Hull lost in one accident: an alarm (stress 120), never fatal the first time. */
export const DEMO_DAMAGE = 30;

export const SCENARIOS = {
  storm: {
    title: "Dust storm with lightning",
    hazard: "storm",
    pattern: "the sky darkens, dust thickens, the solar current falls",
    accident: "Lightning struck the mast",
    withdrawal: "turns back out of the storm before the lightning",
    summary: "A storm builds up around the rover; after a while lightning strikes the highest point around, the rover's mast.",
  },
  ravineFall: {
    title: "Ravine edge collapse",
    hazard: "edge",
    pattern: "cracks on the rim, the ground tilts towards the gorge",
    accident: "The rim gave way under the wheels",
    withdrawal: "moves away from the rim before it breaks",
    summary: "The rover drives along the rim of a gorge; a little further on, the edge breaks off under it.",
  },
  avalanche: {
    title: "Rock avalanche in the ravine",
    hazard: "rockfall",
    pattern: "the ground trembles, dust trickles from the walls",
    accident: "Boulders fell from the walls",
    withdrawal: "reverses out of the gorge before the rocks fall",
    summary: "The rover drives along the gorge floor; the walls start to tremble and then the rocks come down.",
  },
};

export class HazardDirector {
  /**
   * @param {import("../scene/TerrainScene.js").TerrainScene} terrainScene
   */
  constructor(terrainScene) {
    this.view = terrainScene;
    this.terrain = terrainScene.terrain;
    this.group = new THREE.Group();
    this.group.name = "hazards";
    terrainScene.scene.add(this.group);
    this.ground = new GroundSampler(this.terrain, terrainScene.terrainRenderer);
    this.effects = new EffectPool(this.group);
    this.fear = new ConditionedFear();
    const shake = (amount) => this.view.shake?.(amount);
    this.ravine = new Ravine(this.terrain, terrainScene.terrainRenderer, this.ground, this.effects);
    this.storm = new StormEffect(terrainScene, this.group, this.effects, {
      shake,
      groundAt: (x, z) => this.ground.heightAt(x, z),
    });
    this.avalanche = new RockAvalanche(this.group, terrainScene.assets, this.ground, this.effects, {
      shake,
      onRockImpact: (position, radius) => this._onRockImpact(position, radius),
    });
    this.fearMarks = new THREE.Group();
    this.group.add(this.fearMarks);

    this.time = 0;
    this.token = 0;
    this.waits = [];
    this.behaviors = new Set();
    this.listeners = new Set();
    this.rover = null;
    this.roverState = null;
    this.scenario = null;
    this.hud = {};
  }

  // ------------------------------------------------------------------
  // Events for the panel
  // ------------------------------------------------------------------
  onChange(listener) {
    this.listeners.add(listener);
  }

  _hud(patch) {
    this.hud = { ...this.hud, ...patch };
    for (const listener of this.listeners) {
      listener({ type: "hud", hud: this.hud });
    }
  }

  _log(text, tone = "info") {
    for (const listener of this.listeners) {
      listener({ type: "log", text, tone, time: this.time });
    }
  }

  // ------------------------------------------------------------------
  // Timeline
  // ------------------------------------------------------------------
  /** Promise resolved after `seconds` of animation time (dropped on reset). */
  wait(seconds) {
    const token = this.token;
    return new Promise((resolve) => {
      this.waits.push({ at: this.time + seconds, resolve, token });
    });
  }

  /** Promise resolved once `predicate()` becomes true. */
  until(predicate) {
    return new Promise((resolve) => {
      this.behaviors.add(() => {
        if (predicate()) {
          resolve();
          return false;
        }
        return true;
      });
    });
  }

  /** Runs `fn(dt)` every frame while it returns true. */
  every(fn) {
    this.behaviors.add(fn);
  }

  _alive(token) {
    return token === this.token;
  }

  update(dt) {
    this.time += dt;
    for (let index = this.waits.length - 1; index >= 0; index -= 1) {
      const item = this.waits[index];
      if (item.token !== this.token) {
        this.waits.splice(index, 1);
      } else if (this.time >= item.at) {
        this.waits.splice(index, 1);
        item.resolve();
      }
    }
    for (const behavior of [...this.behaviors]) {
      if (!behavior(dt)) {
        this.behaviors.delete(behavior);
      }
    }
    this.ravine.update(dt);
    this.storm.update(dt);
    this.avalanche.update(dt);
    this.effects.update(dt);
    this._updateRover(dt);
    for (const mark of this.fearMarks.children) {
      mark.userData.phase += dt * 2.4;
      const pulse = 0.5 + 0.5 * Math.sin(mark.userData.phase);
      mark.scale.setScalar(0.9 + pulse * 0.25);
      mark.material.opacity = 0.3 + pulse * 0.35;
    }
  }

  // ------------------------------------------------------------------
  // Demonstration rover
  // ------------------------------------------------------------------
  _spawnRover(position, heading = Math.PI / 2) {
    if (!this.rover) {
      this.rover = new RoverModel(SCENARIO_ROVER_ID, { accent: 0xffd166 });
      this.group.add(this.rover.group);
    }
    const rover = this.rover;
    rover.resetVisualState();
    rover.group.rotation.set(0, heading, 0);
    rover.mastPivot.scale.set(1, 1, 1);
    rover.place({ x: position.x, y: position.y + 0.025, z: position.z, headingRad: heading });
    rover.group.visible = true;
    this.battery = 100;
    this.stress = 0;
    this.roverState = { mode: "idle", path: null, speed: 0, distance: 0, body: null, settle: null };
    this._telemetry({ status: "active" });
    this.view.followSceneObject(rover.group);
  }

  _telemetry({ status } = {}) {
    if (!this.rover) {
      return;
    }
    if (status) {
      this.roverStatus = status;
    }
    this.rover.setTelemetry({
      battery: this.battery,
      stress: this.stress,
      mission_status: this.roverStatus ?? "active",
    });
  }

  _setStress(value) {
    this.stress = Math.max(0, Math.min(100, value));
    this._telemetry();
  }

  /** Drives along world points at `speed` units per second. */
  _drive(points, speed) {
    const lengths = [0];
    for (let index = 1; index < points.length; index += 1) {
      lengths.push(lengths[index - 1] + points[index].distanceTo(points[index - 1]));
    }
    this.roverState = { ...this.roverState, mode: "drive", path: points, lengths, speed, distance: 0 };
  }

  _stop() {
    if (this.roverState && this.roverState.mode === "drive") {
      this.roverState.mode = "idle";
    }
  }

  /** Quick straight move (getting back onto firm ground). */
  _dash(direction, distance, seconds, { faceForward = false } = {}) {
    const start = this.rover.group.position.clone();
    const end = start.clone().addScaledVector(direction.clone().setY(0).normalize(), distance);
    end.y = this.ground.heightAt(end.x, end.z);
    const heading = this.rover.group.rotation.y;
    const targetHeading = faceForward ? Math.atan2(end.x - start.x, end.z - start.z) : heading;
    this.roverState = { ...this.roverState, mode: "dash", start, end, elapsed: 0, seconds, heading, targetHeading };
  }

  /** Hands the rover over to the rigid-body integrator (fall / knock-back). */
  _throwRover(velocity, spin) {
    const body = new TerrainBody(this.rover.group, { velocity, spin, radius: 0.18, bounce: 0.32, friction: 1.4 });
    body.onImpact = (speed, position) => {
      this.effects.dust(position, { count: 6, spread: 0.9, size: 0.7, life: 2.2 });
      this.effects.debris(position, this.ground, { count: 6, speed: 2.2, size: 0.05 });
      this.view.shake?.(Math.min(0.3, speed * 0.04));
      this.battery = Math.max(0, this.battery - speed * 3);
      this._telemetry();
    };
    this.roverState = { ...this.roverState, mode: "physics", body };
  }

  _updateRover(dt) {
    const rover = this.rover;
    const state = this.roverState;
    if (!rover || !state || !rover.group.visible) {
      return;
    }
    const position = rover.group.position;
    if (state.mode === "drive") {
      state.distance += state.speed * dt;
      const { path, lengths } = state;
      let segment = 1;
      while (segment < path.length - 1 && lengths[segment] < state.distance) {
        segment += 1;
      }
      const a = path[segment - 1];
      const b = path[segment];
      const span = Math.max(1e-6, lengths[segment] - lengths[segment - 1]);
      const t = clamp01((state.distance - lengths[segment - 1]) / span);
      const previous = position.clone();
      const x = THREE.MathUtils.lerp(a.x, b.x, t);
      const z = THREE.MathUtils.lerp(a.z, b.z, t);
      const groundY = THREE.MathUtils.lerp(a.y, b.y, t);
      const heading = Math.atan2(b.x - a.x, b.z - a.z);
      const current = rover.group.rotation.y;
      let delta = heading - current;
      delta = Math.atan2(Math.sin(delta), Math.cos(delta));
      rover.place({ x, y: groundY + 0.025, z, headingRad: current + delta * Math.min(1, dt * 6) });
      rover.addWheelDistance(Math.hypot(x - previous.x, z - previous.z));
      if (state.distance >= lengths[lengths.length - 1]) {
        state.mode = "idle";
      }
    } else if (state.mode === "dash") {
      state.elapsed += dt;
      const t = clamp01(state.elapsed / state.seconds);
      const eased = 1 - (1 - t) * (1 - t);
      const previous = position.clone();
      position.lerpVectors(state.start, state.end, eased);
      position.y = Math.max(this.ground.heightAt(position.x, position.z), THREE.MathUtils.lerp(state.start.y, state.end.y, eased)) + 0.025;
      const headingDelta = Math.atan2(Math.sin(state.targetHeading - state.heading), Math.cos(state.targetHeading - state.heading));
      rover.group.rotation.y = state.heading + headingDelta * Math.min(1, t * 2.5);
      const travelled = position.distanceTo(previous);
      rover.addWheelDistance(-travelled);
      if (travelled > 0.002) {
        this._kickDust(position, 0.2);
      }
      if (t >= 1) {
        state.mode = "idle";
      }
    } else if (state.mode === "physics") {
      state.body.step(Math.min(dt, 1 / 60), this.ground);
      if (state.body.settled) {
        state.mode = "settle";
        state.settle = {
          from: rover.group.rotation.clone(),
          side: 1,
          elapsed: 0,
        };
      }
    } else if (state.mode === "settle") {
      state.settle.elapsed += dt;
      const t = clamp01(state.settle.elapsed / 0.6);
      rover.group.rotation.x = THREE.MathUtils.lerp(state.settle.from.x % (Math.PI * 2), 0.15, t);
      rover.group.rotation.z = THREE.MathUtils.lerp(state.settle.from.z % (Math.PI * 2), 0.65 * state.settle.side, t);
      const groundY = this.ground.heightAt(position.x, position.z);
      position.y = THREE.MathUtils.lerp(position.y, groundY + 0.16, t);
      if (t >= 1) {
        state.mode = "wreck";
      }
    } else if (state.mode === "idle") {
      // Stay on the ground even if the cube underneath sinks.
      const groundY = this.ground.heightAt(position.x, position.z) + 0.025;
      position.y += (groundY - position.y) * Math.min(1, dt * 10);
    }
    rover.update(dt, this.time);
  }

  _kickDust(position, opacity) {
    if (Math.random() > 0.35) {
      return;
    }
    this.effects.dust(position, { count: 1, spread: 0.4, size: 0.3, life: 0.9, opacity, rise: 0.3 });
  }

  /** Flames and smoke rising from a wrecked rover. */
  _burn(seconds = 8) {
    let elapsed = 0;
    let timer = 0;
    const token = this.token;
    this.every((dt) => {
      if (!this._alive(token) || !this.rover) {
        return false;
      }
      elapsed += dt;
      timer += dt;
      if (timer > 0.07) {
        timer = 0;
        const origin = this.rover.group.position.clone().add(new THREE.Vector3(randRange(-0.12, 0.12), 0.25, randRange(-0.12, 0.12)));
        const fade = 1 - elapsed / seconds;
        const flame = new THREE.Sprite(new THREE.SpriteMaterial({
          map: glowTexture(),
          color: 0xff7a2a,
          transparent: true,
          depthWrite: false,
          blending: THREE.AdditiveBlending,
        }));
        flame.position.copy(origin);
        this.effects.add(flame, 0.5, (object, t, step) => {
          object.position.y += step * 0.8;
          const scale = 0.35 * (1 - t) * Math.max(0.2, fade);
          object.scale.set(scale, scale * 1.4, 1);
          object.material.opacity = (1 - t) * 0.9;
        });
        const smoke = new THREE.Sprite(new THREE.SpriteMaterial({
          map: smokeTexture(),
          color: 0x2a2420,
          transparent: true,
          depthWrite: false,
        }));
        smoke.position.copy(origin);
        this.effects.add(smoke, 2.6, (object, t, step) => {
          object.position.y += step * 0.7;
          object.position.x += step * 0.25;
          const scale = 0.3 + t * 1.4;
          object.scale.set(scale, scale, 1);
          object.material.opacity = (1 - t) * 0.55;
        });
      }
      return elapsed < seconds;
    });
  }

  _sparks(position, count = 18) {
    this.effects.debris(position, this.ground, { count, speed: 3, size: 0.025, life: 0.9, color: 0xfff2b0, emissive: 0x9fd0ff });
    this.effects.flash(position, { color: 0xbfd8ff, size: 1.6, life: 0.3 });
  }

  /** Red ring on the ground where the rover was hurt (the feared place). */
  _fearMark(position) {
    const mark = new THREE.Mesh(
      new THREE.RingGeometry(0.3, 0.42, 40),
      new THREE.MeshBasicMaterial({ color: FEAR_COLOR, transparent: true, opacity: 0.5, side: THREE.DoubleSide, depthWrite: false }),
    );
    mark.rotation.x = -Math.PI / 2;
    mark.position.set(position.x, this.ground.heightAt(position.x, position.z) + 0.04, position.z);
    mark.userData.phase = 0;
    this.fearMarks.add(mark);
    this.rover?.pulseFear();
  }

  // ------------------------------------------------------------------
  // Conditioned fear (ConditionedFear.js)
  // ------------------------------------------------------------------
  _fearHud(scenario) {
    const value = this.fear.fearOf(scenario.hazard);
    return {
      value,
      threshold: RESPONSE_LEVEL,
      text: this.fear.enabled ? `${value.toFixed(2)} (acts from ${RESPONSE_LEVEL.toFixed(2)})` : "off (control rover)",
    };
  }

  /**
   * The signs that come before the accident reach short-term memory. Returns
   * true when the fear they raise makes the rover withdraw.
   */
  _sense(scenario) {
    const fear = this.fear.fearOf(scenario.hazard);
    const recognised = this.fear.recognises(scenario.hazard);
    let response;
    if (recognised) {
      response = { text: scenario.withdrawal, tone: "ok" };
    } else if (!this.fear.enabled) {
      response = { text: "no conditioned fear: drives on", tone: "warn" };
    } else if (fear > 0) {
      response = { text: `fear ${fear.toFixed(2)} below ${RESPONSE_LEVEL.toFixed(2)}: drives on`, tone: "info" };
    } else {
      response = { text: "the signs mean nothing yet: drives on", tone: "info" };
    }
    this._hud({
      memory: { text: scenario.pattern, active: true },
      fear: this._fearHud(scenario),
      response,
    });
    this._log(`Short-term memory: ${scenario.pattern}.`, "warn");
    if (recognised) {
      // The pattern raises fear (stress), not an alarm.
      this._setStress(40 * fear);
      this.rover?.pulseFear();
      this._log(`The pattern is feared (${fear.toFixed(2)}): the rover ${scenario.withdrawal}.`, "ok");
    } else {
      this._log(response.text.charAt(0).toUpperCase() + response.text.slice(1) + ".");
    }
    return recognised;
  }

  /** The accident hit the rover: damage, alarm, and the pattern stored. */
  _hurt(scenario, where) {
    const result = this.fear.hurt(scenario.hazard, DEMO_DAMAGE);
    this._setStress(Math.min(100, result.stress));
    if (where) {
      this._fearMark(where);
    }
    let text;
    let tone;
    if (result.destroyed) {
      text = `${scenario.accident}: hull −${DEMO_DAMAGE}, nothing left. Rover lost; a lost rover learns nothing.`;
      tone = "bad";
    } else if (result.learnt) {
      text = `${scenario.accident}: hull −${DEMO_DAMAGE} (${result.hull} left), stress ${result.stress} ≥ 55: alarm. `
        + `The signs in short-term memory are stored as a danger pattern (fear ${result.fear.toFixed(2)}).`;
      tone = "warn";
    } else {
      text = `${scenario.accident}: hull −${DEMO_DAMAGE} (${result.hull} left). Without conditioned fear nothing is learnt.`;
      tone = "warn";
    }
    this._hud({
      hull: result.hull,
      fear: this._fearHud(scenario),
      response: result.destroyed
        ? { text: "none: the rover is lost", tone: "bad" }
        : { text: "gets away from the place that hurt it", tone: "warn" },
      outcome: { text, tone },
    });
    this._log(text, tone);
    return result;
  }

  /** The rover withdrew in time; the danger came and confirmed the pattern. */
  _avoided(scenario) {
    const text = `${scenario.accident} where the rover would have been. No damage: it withdrew in time.`;
    this._hud({ outcome: { text, tone: "ok" }, hull: this.fear.hull });
    this._log(text, "ok");
  }

  // ------------------------------------------------------------------
  // Scenario control
  // ------------------------------------------------------------------
  /** Stops everything, removes temporary effects, keeps the ravine. */
  stop() {
    this.token += 1;
    this.waits = [];
    this.behaviors.clear();
    this.storm.clearNow();
    this.avalanche.clear();
    this.effects.clear();
    this.ravine.repair();
    for (const mark of [...this.fearMarks.children]) {
      mark.removeFromParent();
      mark.geometry.dispose();
      mark.material.dispose();
    }
    if (this.rover) {
      this.rover.group.visible = false;
      this.rover.group.rotation.set(0, 0, 0);
    }
    this.roverState = null;
    this.scenario = null;
    this._hud({ scenario: null, outcome: null });
  }

  /** Full reset: the ravine, and a new rover with a whole hull and no fears. */
  resetAll() {
    this.stop();
    this.ravine.restoreNow();
    this.fear.reset();
    this.view.resetView?.();
  }

  async toggleRavine() {
    if (this.ravine.animating) {
      return;
    }
    if (this.ravine.active) {
      this.stop();
      this._log("Filling the ravine.");
      await this.ravine.fill();
    } else {
      this.view.lookAtPoint(this.ravine.focusPoint(), new THREE.Vector3(10, 11, 13));
      this._log("Carving the ravine.");
      await this.ravine.carve();
    }
    this._hud({ ravine: this.ravine.active });
  }

  play(id) {
    const scenario = SCENARIOS[id];
    if (!scenario) {
      return;
    }
    this.stop();
    if (this.fear.hull <= 0) {
      this.fear.reset();
      this._log("A new rover: whole hull, empty fear memory.", "title");
    }
    this.scenario = id;
    const token = this.token;
    this._hud({
      source: "demo",
      scenario: id,
      title: scenario.title,
      summary: scenario.summary,
      memory: { text: "nothing unusual yet", active: false },
      fear: this._fearHud(scenario),
      response: { text: "drives on with its task", tone: "info" },
      hull: this.fear.hull,
      outcome: null,
    });
    this._log(`Demonstration: ${scenario.title}`, "title");
    const runner = {
      storm: () => this._stormScenario(token),
      ravineFall: () => this._ravineFallScenario(token),
      avalanche: () => this._avalancheScenario(token),
    }[id];
    runner().catch((error) => console.error("Hazard scenario failed:", error));
  }

  /** A drivable straight run of grid cells away from the ravine. */
  _openCells(length = 7) {
    const row = this.ravine.active
      ? Math.max(2, Math.min(this.terrain.height - 3, this.ravine.centerRow - 9))
      : Math.floor(this.terrain.height / 2);
    const startX = Math.max(1, Math.floor(this.terrain.width / 2) - Math.floor(length / 2));
    const cells = [];
    for (let gx = startX; gx < Math.min(this.terrain.width - 1, startX + length); gx += 1) {
      cells.push([gx, row]);
    }
    return cells;
  }

  async _ensureRavine(token) {
    if (this.ravine.active) {
      return;
    }
    this._log("Carving the ravine for this scenario.");
    this.view.lookAtPoint(this.ravine.focusPoint(), new THREE.Vector3(10, 11, 13));
    await this.ravine.carve();
    this._hud({ ravine: true });
    if (!this._alive(token)) {
      throw new Error("cancelled");
    }
  }

  // ------------------------------------------------------------------
  // Scenario: electrified dust storm
  // ------------------------------------------------------------------
  async _stormScenario(token) {
    const scenario = SCENARIOS.storm;
    const cells = this._openCells(7);
    const path = cells.map(([gx, gy]) => this.ground.toWorld(gx, gy));
    this._spawnRover(path[0]);
    this._drive(path, 0.4);
    const center = path[Math.floor(path.length / 2)];
    this.storm.start(center);
    this._log("A dust storm is coming.");
    const drain = (dt) => {
      if (!this._alive(token) || !this.rover) return false;
      this.battery = Math.max(0, this.battery - dt * 1.6);
      this._telemetry();
      return true;
    };
    this.every(drain);
    await this.wait(2.4);
    if (!this._alive(token)) return;

    if (this._sense(scenario)) {
      // Back the way it came, out of the storm.
      const [gx, gy] = cells[0];
      const exit = [1, 2, 3].map((k) => this.ground.toWorld(Math.max(0, gx - k), gy));
      this._drive([this.rover.group.position.clone(), path[0], ...exit], 0.9);
      await this.wait(3.2);
      if (!this._alive(token)) return;
      this.storm.startLightning(center, { radius: 4, minDistance: 0.5 });
      await this.wait(2.2);
      if (!this._alive(token)) return;
      const strikePoint = center.clone().add(new THREE.Vector3(0, 0.1, 0));
      this.storm.strike(strikePoint, { power: 1.4 });
      this._sparks(strikePoint, 18);
      this._avoided(scenario);
    } else {
      await this.wait(1.6);
      if (!this._alive(token)) return;
      this.storm.startLightning(center, { radius: 10, minDistance: 3 });
      this._log("Electric discharges in the storm cloud.");
      await this.wait(3.4);
      if (!this._alive(token)) return;
      this._stop();
      this._corona(0.75);
      await this.wait(0.55);
      if (!this._alive(token)) return;
      const strikePoint = this.rover.group.position.clone().add(new THREE.Vector3(0, 0.75, 0));
      this.storm.strike(strikePoint, { power: 1.5 });
      this._sparks(strikePoint, 26);
      const result = this._hurt(scenario, this.rover.group.position);
      if (result.destroyed) {
        this.battery = 0;
        this._telemetry({ status: "destroyed" });
        this._burn(7);
      } else {
        this._lowerMast();
        const [gx, gy] = cells[0];
        const exit = [1, 2].map((k) => this.ground.toWorld(Math.max(0, gx - k), gy));
        await this.wait(0.8);
        if (!this._alive(token)) return;
        this._drive([this.rover.group.position.clone(), path[0], ...exit], 0.7);
      }
    }
    await this.wait(4);
    if (!this._alive(token)) return;
    this.storm.stop();
    this._log("The storm passes.");
  }

  _corona(seconds) {
    if (!this.rover) return;
    const sprite = new THREE.Sprite(new THREE.SpriteMaterial({
      map: glowTexture(),
      color: 0x9fc4ff,
      transparent: true,
      depthWrite: false,
      blending: THREE.AdditiveBlending,
    }));
    const tip = this.rover.antennaTip;
    this.effects.add(sprite, seconds, (object, t) => {
      tip.getWorldPosition(object.position);
      const scale = 0.4 + Math.random() * 0.35 + t * 0.4;
      object.scale.set(scale, scale, 1);
      object.material.opacity = 0.5 + Math.random() * 0.5;
    });
  }

  _lowerMast() {
    const mast = this.rover?.mastPivot;
    if (!mast) return;
    let elapsed = 0;
    this.every((dt) => {
      elapsed += dt;
      const t = clamp01(elapsed / 0.25);
      mast.scale.y = 1 - 0.55 * t;
      return t < 1;
    });
  }

  // ------------------------------------------------------------------
  // Scenario: ravine edge collapse
  // ------------------------------------------------------------------
  async _ravineFallScenario(token) {
    try {
      await this._ensureRavine(token);
    } catch {
      return;
    }
    const scenario = SCENARIOS.ravineFall;
    const start = Math.max(1, Math.floor(this.terrain.width * 0.3));
    const side = 1;
    const cells = [];
    for (let gx = start; gx < Math.min(this.terrain.width - 1, start + 9); gx += 1) {
      cells.push(this.ravine.rimCell(gx, side));
    }
    const path = cells.map(([gx, gy]) => this.ground.toWorld(gx, gy));
    this._spawnRover(path[0]);
    this.view.followSceneObject(this.rover.group, new THREE.Vector3(-1.5, 7.5, 5.5));
    this._drive(path, 0.7);
    this._log("Driving along the rim of the gorge.");
    const collapseIndex = 4;
    const signIndex = 2;
    await this.until(() => !this._alive(token) || (this.roverState?.distance ?? 0) >= this.roverState.lengths[signIndex]);
    if (!this._alive(token)) return;
    // First cracks along the rim ahead.
    const [sgx, sgy] = cells[collapseIndex];
    this.effects.dust(this.ground.toWorld(sgx, sgy), { count: 3, spread: 0.6, size: 0.4, life: 1.6, opacity: 0.35 });
    this.view.shake?.(0.03);
    const recognised = this._sense(scenario);

    const [cgx, cgy] = cells[collapseIndex];
    const [ngx, ngy] = cells[collapseIndex + 1];
    const edge = this.ground.toWorld(cgx, cgy);
    const floor = this.ravine.floorPoint(cgx);
    const collapse = () => {
      this.every(this.ravine.collapseCell(cgx, cgy, 0.9));
      this.wait(0.15).then(() => this._alive(token) && this.every(this.ravine.collapseCell(ngx, ngy, 0.9)));
      for (let index = 0; index < 8; index += 1) {
        this.avalanche.drop(edge.clone().add(new THREE.Vector3(randRange(-0.4, 0.4), 0.05, randRange(-0.4, 0.4))), floor, { delay: randRange(0, 0.6), radius: randRange(0.08, 0.18) });
      }
      this.effects.dust(edge, { count: 8, spread: 1.0, size: 0.9, life: 2.4 });
      this.view.shake?.(0.12);
    };

    if (recognised) {
      // One cell away from the rim, and on along it there.
      const away = cells.slice(signIndex).map(([gx, gy]) => this.ground.toWorld(gx, gy + side));
      this._drive([this.rover.group.position.clone(), ...away], 0.6);
      await this.wait(1.6);
      if (!this._alive(token)) return;
      collapse();
      await this.wait(1.0);
      if (!this._alive(token)) return;
      this._avoided(scenario);
      return;
    }

    await this.until(() => !this._alive(token) || (this.roverState?.distance ?? 0) >= this.roverState.lengths[collapseIndex] - 0.05);
    if (!this._alive(token)) return;
    this._stop();
    collapse();
    await this.wait(0.45);
    if (!this._alive(token)) return;
    const result = this._hurt(scenario, edge);
    if (!result.destroyed) {
      // The rear wheels are still on firm ground: it pulls itself back.
      this._sparks(this.rover.group.position.clone().add(new THREE.Vector3(0, 0.2, 0)), 10);
      const back = path[collapseIndex - 1].clone().sub(this.rover.group.position);
      this._dash(back, back.length(), 0.9);
      return;
    }
    // Lost: the rover slides off the edge into the gorge.
    this.roverState.mode = "idle";
    const into = floor.clone().sub(this.rover.group.position).setY(0).normalize();
    this._throwRover(new THREE.Vector3(into.x * 1.4, 0.6, into.z * 1.4), new THREE.Vector3(into.z * 6, randRange(-1, 1), -into.x * 6));
    this._log("The rover slides off the collapsing edge.", "bad");
    await this.until(() => !this._alive(token) || this.roverState?.mode === "wreck");
    if (!this._alive(token)) return;
    this._telemetry({ status: "destroyed" });
  }

  // ------------------------------------------------------------------
  // Scenario: rock avalanche in the ravine
  // ------------------------------------------------------------------
  async _avalancheScenario(token) {
    try {
      await this._ensureRavine(token);
    } catch {
      return;
    }
    const scenario = SCENARIOS.avalanche;
    const start = Math.max(1, Math.floor(this.terrain.width * 0.22));
    const path = [];
    for (let gx = start; gx < Math.min(this.terrain.width - 1, start + 16); gx += 1) {
      path.push(this.ravine.floorPoint(gx));
    }
    this._spawnRover(path[0]);
    this.view.followSceneObject(this.rover.group, new THREE.Vector3(-3.0, 9.0, 4.5));
    this._drive(path, 0.85);
    this._log("Driving along the gorge floor.");
    const signIndex = 3;
    const triggerIndex = 5;
    await this.until(() => !this._alive(token) || (this.roverState?.distance ?? 0) >= this.roverState.lengths[signIndex]);
    if (!this._alive(token)) return;

    // The walls start to tremble.
    let rumble = 0;
    this.every((dt) => {
      rumble += dt;
      this.view.shake?.(0.035);
      return this._alive(token) && rumble < 2.2;
    });
    for (const side of [-1, 1]) {
      this.effects.dust(this.ravine.rimPoint(start + triggerIndex, side), { count: 3, spread: 0.5, size: 0.4, life: 1.8, opacity: 0.35, rise: -0.2 });
    }
    const recognised = this._sense(scenario);
    const roverGx = start + triggerIndex;
    const sources = [];
    for (let gx = roverGx; gx <= Math.min(this.terrain.width - 2, roverGx + 4); gx += 1) {
      for (const side of [-1, 1]) {
        sources.push({ rim: this.ravine.rimPoint(gx, side), floor: this.ravine.floorPoint(gx) });
      }
    }

    if (recognised) {
      this._stop();
      const back = path[0].clone().sub(this.rover.group.position);
      this._dash(back, back.length(), 1.6);
      await this.wait(1.2);
      if (!this._alive(token)) return;
      this.avalanche.release(sources, { count: 46, duration: 2.0 });
      await this.wait(2.4);
      if (!this._alive(token)) return;
      this._avoided(scenario);
      return;
    }

    await this.until(() => !this._alive(token) || (this.roverState?.distance ?? 0) >= this.roverState.lengths[triggerIndex]);
    if (!this._alive(token)) return;
    this._stop();
    const at = this.rover.group.position.clone();
    this.avalanche.release(sources, { count: 46, duration: 2.0 });
    // Rocks that come down on the rover itself.
    for (const side of [-1, 1]) {
      this.avalanche.drop(this.ravine.rimPoint(roverGx, side), at, { delay: 0.05, radius: 0.3 });
    }
    await this.wait(0.8);
    if (!this._alive(token)) return;
    const result = this._hurt(scenario, at);
    if (result.destroyed) {
      for (let index = 0; index < 3; index += 1) {
        const above = at.clone().add(new THREE.Vector3(randRange(-0.25, 0.25), 2.6 + index * 0.4, randRange(-0.25, 0.25)));
        this.avalanche.drop(above, at, { delay: 0.1 + index * 0.12, radius: randRange(0.22, 0.3) });
      }
      this.battery = 0;
      this._telemetry({ status: "destroyed" });
      this.effects.dust(at, { count: 12, spread: 1.2, size: 1.0, life: 3 });
      this.view.shake?.(0.25);
      return;
    }
    const back = path[Math.max(0, triggerIndex - 4)].clone().sub(this.rover.group.position);
    this._dash(back, back.length(), 1.1);
  }

  _onRockImpact(position, radius) {
    if (!this.rover || this.roverStatus === "destroyed" || !this.rover.group.visible) {
      return;
    }
    const distance = position.distanceTo(this.rover.group.position);
    if (distance < 0.3 + radius) {
      this.rover.pulseFear();
      this._sparks(this.rover.group.position.clone().add(new THREE.Vector3(0, 0.3, 0)), 6);
    }
  }
}
