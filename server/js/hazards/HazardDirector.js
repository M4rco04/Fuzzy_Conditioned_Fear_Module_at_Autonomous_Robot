/**
 * Runs the scripted 3D hazard scenarios (meteor shower, electrified dust
 * storm, ravine edge collapse with a fall, rock avalanche in the ravine)
 * with a dedicated scenario rover whose reactions are produced by the
 * automatization model of Bielecki (2014) - see ReflexController.js.
 *
 * Display only: the scenarios do not change the Python simulation.
 */
import * as THREE from "three";
import { RoverModel } from "../rover/RoverModel.js";
import { EffectPool, GroundSampler, TerrainBody, clamp01, glowTexture, randRange, smokeTexture } from "./HazardFx.js";
import { MeteorShower } from "./MeteorShower.js";
import { Ravine } from "./Ravine.js";
import { ReflexController } from "./ReflexController.js";
import { RockAvalanche } from "./RockAvalanche.js";
import { StormEffect } from "./StormEffect.js";

const SCENARIO_ROVER_ID = 90;
const FEAR_COLOR = 0xff5a4a;

export const SCENARIOS = {
  meteors: {
    title: "Meteor shower",
    hazard: "meteor",
    summary: "Bolides strike around the rover; one is on a collision course. Evasion succeeds only if the reaction beats the flight time.",
  },
  storm: {
    title: "Dust storm with lightning",
    hazard: "lightning",
    summary: "Visibility and solar charging collapse; an electric-field spike precedes a direct strike. Only a reflex isolates the power bus in time.",
  },
  ravineFall: {
    title: "Ravine edge collapse",
    hazard: "edge",
    summary: "The rover drives along the rim of a gorge; the edge gives way under its wheels. A reflex reverse saves it, a slow reaction ends in a fall.",
  },
  avalanche: {
    title: "Rock avalanche in the ravine",
    hazard: "rockfall",
    summary: "Driving along the gorge floor, the rover hears a rumble: boulders break off both rims. Retreat must start before the rocks land.",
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
    this.reflex = new ReflexController();
    const shake = (amount) => this.view.shake?.(amount);
    this.ravine = new Ravine(this.terrain, terrainScene.terrainRenderer, this.ground, this.effects);
    this.meteors = new MeteorShower(this.group, this.ground, this.effects, {
      shake,
      onImpact: (meteor, point) => this._onMeteorImpact(meteor, point),
    });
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
    this.meteors.update(dt);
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
  // Scenario rover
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
    this._hud({ battery: this.battery, stress: this.stress, status: this.roverStatus });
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

  /** Quick straight move (evasion / retreat). */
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
  // Reaction (paper mechanism)
  // ------------------------------------------------------------------
  /**
   * Runs the stimulus -> processing -> reaction pipeline. `act` is called
   * when the selected level has finished processing.
   */
  _react(hazard, window, stimulus, act) {
    const reaction = this.reflex.react(hazard, window);
    this._setStress(Math.max(this.stress, 55));
    this.rover?.pulseFear();
    this._hud({
      phase: "processing",
      stimulus,
      level: reaction.level.key,
      levelLabel: reaction.level.label,
      latency: reaction.latency,
      window,
      activation: reaction.activation,
      outcome: null,
      reactionStart: this.time,
    });
    this._log(`Stimulus: ${stimulus}`, "warn");
    this._log(`${reaction.level.label}: reaction in ${reaction.latency.toFixed(2)} s (window ${window.toFixed(2)} s)`);
    const token = this.token;
    this.wait(reaction.latency).then(() => {
      if (!this._alive(token)) {
        return;
      }
      if (this.hud.phase !== "done") {
        this._hud({ phase: "reacting" });
      }
      act(reaction);
    });
    return reaction;
  }

  _outcome(reaction, success, text) {
    this._hud({ phase: "done", outcome: success ? "survived" : "lost", outcomeText: text });
    this._log(text, success ? "ok" : "bad");
    if (reaction.level.key === "conditioned" || reaction.level.key === "unconditioned") {
      if (success) {
        this._log("Alarming stimulus: cognitive module reconnected as control unit to re-plan the route.");
      } else {
        this._log("Reflex inadequate: cognitive module back in the loop, reflexive module re-trained.", "warn");
        this.reflex.reportFailure(reaction.hazard);
      }
    } else if (this.reflex.mode === "adaptive") {
      const next = this.reflex.peek(reaction.hazard);
      this._log(`Monitoring module: ${reaction.hazard} handled ${reaction.activation}x. Next reaction: ${next.label}.`);
    }
  }

  // ------------------------------------------------------------------
  // Scenario control
  // ------------------------------------------------------------------
  /** Stops everything, removes temporary effects, keeps the ravine. */
  stop() {
    this.token += 1;
    this.waits = [];
    this.behaviors.clear();
    this.meteors.clear();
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
    this._hud({ scenario: null, phase: "idle", stimulus: null, level: null, outcome: null, outcomeText: null, latency: null, window: null });
  }

  /** Full reset including the ravine and learned reflexes. */
  resetAll() {
    this.stop();
    this.ravine.restoreNow();
    this.reflex.reset();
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
    if (!SCENARIOS[id]) {
      return;
    }
    this.stop();
    this.scenario = id;
    const token = this.token;
    this._hud({
      scenario: id,
      title: SCENARIOS[id].title,
      summary: SCENARIOS[id].summary,
      phase: "approach",
      nextLevel: this.reflex.peek(SCENARIOS[id].hazard).label,
    });
    this._log(`Scenario: ${SCENARIOS[id].title}`, "title");
    const runner = {
      meteors: () => this._meteorScenario(token),
      storm: () => this._stormScenario(token),
      ravineFall: () => this._ravineFallScenario(token),
      avalanche: () => this._avalancheScenario(token),
    }[id];
    runner().catch((error) => console.error("Hazard scenario failed:", error));
  }

  /** A drivable straight run of grid cells away from the ravine. */
  _openGround(length = 7) {
    const row = this.ravine.active
      ? Math.max(2, Math.min(this.terrain.height - 3, this.ravine.centerRow - 9))
      : Math.floor(this.terrain.height / 2);
    const startX = Math.max(1, Math.floor(this.terrain.width / 2) - Math.floor(length / 2));
    const points = [];
    for (let gx = startX; gx < Math.min(this.terrain.width - 1, startX + length); gx += 1) {
      points.push(this.ground.toWorld(gx, row));
    }
    return points;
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
  // Scenario: meteor shower
  // ------------------------------------------------------------------
  async _meteorScenario(token) {
    const path = this._openGround(8);
    this._spawnRover(path[0]);
    this._drive(path, 0.55);
    const center = path[Math.floor(path.length / 2)];
    this.meteors.startShower(center, { radius: 9, duration: 12, rate: 2.6 });
    this._log("Meteor shower begins; impacts scattered around the rover.");
    await this.wait(3.6);
    if (!this._alive(token)) return;
    this._stop();
    this._log("Rover stops to take a sample.");
    await this.wait(0.6);
    if (!this._alive(token)) return;

    const flight = 1.25;
    const evadeTime = 0.35;
    const target = this.rover.group.position.clone();
    this.meteorTarget = { meteor: this.meteors.launch(target, { flightTime: flight, size: 0.36, tag: "rover" }), reaction: null };
    const reaction = this._react("meteor", flight - evadeTime, "bolide on a collision course, impact in 1.25 s", () => {
      if (this.roverStatus === "destroyed") return;
      const side = new THREE.Vector3(Math.cos(this.rover.group.rotation.y), 0, -Math.sin(this.rover.group.rotation.y));
      this._dash(side, 1.9, evadeTime + 0.15);
      this._log("Evasive dash sideways.");
    });
    this.meteorTarget.reaction = reaction;
    await this.wait(flight + 3.5);
    if (!this._alive(token)) return;
    this._log("Shower over.");
    this._hud({ phase: "done" });
  }

  _onMeteorImpact(meteor, point) {
    if (meteor.tag !== "rover" || !this.rover || !this.meteorTarget) {
      return;
    }
    const { reaction } = this.meteorTarget;
    this.meteorTarget = null;
    const distance = Math.hypot(this.rover.group.position.x - point.x, this.rover.group.position.z - point.z);
    this._fearMark(point);
    if (distance < 1.1) {
      this.roverState.mode = "idle";
      const away = new THREE.Vector3(this.rover.group.position.x - point.x, 0, this.rover.group.position.z - point.z).normalize();
      this._throwRover(new THREE.Vector3(away.x * 1.5, 3.2, away.z * 1.5), new THREE.Vector3(randRange(-5, 5), 0, randRange(-5, 5)));
      this.battery = 0;
      this._telemetry({ status: "destroyed" });
      this._setStress(100);
      this._burn(9);
      this._outcome(reaction, false, "Direct hit: reaction came after the bolide landed. Rover destroyed.");
    } else {
      this._setStress(80);
      this._outcome(reaction, true, `Near miss at ${distance.toFixed(1)} cells. Fear imprint placed on the impact site.`);
    }
  }

  // ------------------------------------------------------------------
  // Scenario: electrified dust storm
  // ------------------------------------------------------------------
  async _stormScenario(token) {
    const path = this._openGround(7);
    this._spawnRover(path[0]);
    this._drive(path, 0.4);
    const center = path[Math.floor(path.length / 2)];
    this.storm.start(center);
    this._log("Dust storm approaching: optical depth rising, solar charging lost.");
    const drain = (dt) => {
      if (!this._alive(token) || !this.rover) return false;
      this.battery = Math.max(0, this.battery - dt * 1.6);
      this._telemetry();
      return true;
    };
    this.every(drain);
    await this.wait(3.5);
    if (!this._alive(token)) return;
    this.storm.startLightning(center, { radius: 10, minDistance: 3 });
    this._setStress(30);
    this._log("Electrostatic discharges in the storm cloud.");
    await this.wait(5);
    if (!this._alive(token)) return;

    this._stop();
    const window = 0.55;
    this._corona(window + 0.2);
    const reaction = this._react("lightning", window, "electric-field spike at the mast, strike in 0.55 s", () => {
      if (this.roverStatus === "destroyed") return;
      this._stop();
      this._lowerMast();
      this._log("Safe mode: power bus isolated, mast lowered.");
    });
    await this.wait(window);
    if (!this._alive(token)) return;
    const strikePoint = this.rover.group.position.clone().add(new THREE.Vector3(0, 0.75, 0));
    this.storm.strike(strikePoint, { power: 1.5 });
    this._sparks(strikePoint, 26);
    this._fearMark(this.rover.group.position);
    if (reaction.success) {
      this.battery = Math.max(0, this.battery - 12);
      this._setStress(85);
      this._telemetry({ status: "active" });
      this._outcome(reaction, true, "Strike on the mast with the bus isolated: electronics intact, antenna scorched.");
    } else {
      this.battery = 0;
      this._telemetry({ status: "destroyed" });
      this._setStress(100);
      this._burn(7);
      this._outcome(reaction, false, "Strike through the live power bus: electronics burned out before the reaction.");
    }
    await this.wait(5);
    if (!this._alive(token)) return;
    this.storm.stop();
    this._log("Storm passing.");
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
  // Scenario: ravine edge collapse and fall
  // ------------------------------------------------------------------
  async _ravineFallScenario(token) {
    try {
      await this._ensureRavine(token);
    } catch {
      return;
    }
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
    await this.until(() => !this._alive(token) || (this.roverState?.distance ?? 0) >= this.roverState.lengths[collapseIndex] - 0.05);
    if (!this._alive(token)) return;
    this._stop();

    const [cgx, cgy] = cells[collapseIndex];
    const [ngx, ngy] = cells[collapseIndex + 1];
    this.every(this.ravine.collapseCell(cgx, cgy, 0.9));
    this.wait(0.15).then(() => this._alive(token) && this.every(this.ravine.collapseCell(ngx, ngy, 0.9)));
    const edge = this.ground.toWorld(cgx, cgy);
    const floor = this.ravine.floorPoint(cgx);
    for (let index = 0; index < 8; index += 1) {
      this.avalanche.drop(edge.clone().add(new THREE.Vector3(randRange(-0.4, 0.4), 0.05, randRange(-0.4, 0.4))), floor, { delay: randRange(0, 0.6), radius: randRange(0.08, 0.18) });
    }
    this.effects.dust(edge, { count: 8, spread: 1.0, size: 0.9, life: 2.4 });
    this.view.shake?.(0.12);

    const window = 0.45;
    const backTo = path[collapseIndex - 1];
    const reaction = this._react("edge", window, "loss of wheel support on the rim, 0.45 s to tipping point", () => {
      if (this.roverState.mode !== "idle") return;
      const back = backTo.clone().sub(this.rover.group.position);
      this._dash(back, back.length(), 0.45);
      this._log("Reflex reverse to the last firm cell.");
    });
    await this.wait(window);
    if (!this._alive(token)) return;
    if (reaction.success) {
      this._fearMark(edge);
      this._setStress(75);
      this._outcome(reaction, true, "Back on firm ground before the edge failed. Fear imprint on the collapsed rim.");
      return;
    }
    // Fall into the gorge.
    this.roverState.mode = "idle";
    const into = floor.clone().sub(this.rover.group.position).setY(0).normalize();
    this._throwRover(new THREE.Vector3(into.x * 1.4, 0.6, into.z * 1.4), new THREE.Vector3(into.z * 6, randRange(-1, 1), -into.x * 6));
    this._setStress(100);
    this._log("Rover slides off the collapsing edge.", "bad");
    await this.until(() => !this._alive(token) || this.roverState?.mode === "wreck");
    if (!this._alive(token)) return;
    this._fearMark(edge);
    const drop = (this.ravine.rimHeight - this.ravine.floorHeight).toFixed(1);
    this._telemetry({ status: "overturned" });
    this._outcome(reaction, false, `Fell ${drop} units into the gorge and overturned. Fear imprint on the rim.`);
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
    const start = Math.max(1, Math.floor(this.terrain.width * 0.22));
    const path = [];
    for (let gx = start; gx < Math.min(this.terrain.width - 1, start + 16); gx += 1) {
      path.push(this.ravine.floorPoint(gx));
    }
    this._spawnRover(path[0]);
    this.view.followSceneObject(this.rover.group, new THREE.Vector3(-3.0, 9.0, 4.5));
    this._drive(path, 0.85);
    this._log("Driving along the gorge floor.");
    const triggerIndex = 5;
    await this.until(() => !this._alive(token) || (this.roverState?.distance ?? 0) >= this.roverState.lengths[triggerIndex]);
    if (!this._alive(token)) return;

    const roverGx = start + triggerIndex;
    const sources = [];
    for (let gx = roverGx; gx <= Math.min(this.terrain.width - 2, roverGx + 4); gx += 1) {
      for (const side of [-1, 1]) {
        sources.push({ rim: this.ravine.rimPoint(gx, side), floor: this.ravine.floorPoint(gx) });
      }
    }
    this.view.shake?.(0.08);
    let rumble = 0;
    this.every((dt) => {
      rumble += dt;
      this.view.shake?.(0.05);
      return this._alive(token) && rumble < 2.5;
    });
    const window = 1.0;
    const roverAtTrigger = this.rover.group.position.clone();
    this.avalanche.release(sources, { count: 46, duration: 2.0 });
    const reaction = this._react("rockfall", window, "seismic rumble and rim fracture, first rocks land in 1.0 s", () => {
      if (this.roverStatus === "destroyed") return;
      const back = path[Math.max(0, triggerIndex - 4)].clone().sub(this.rover.group.position);
      this._dash(back, back.length(), 1.1);
      this._log("Retreat at full reverse.");
    });
    this._stop();
    if (!reaction.success) {
      // Rocks that reach the rover's position before it reacts.
      for (const side of [-1, 1]) {
        const rim = this.ravine.rimPoint(roverGx, side);
        this.avalanche.drop(rim, roverAtTrigger, { delay: 0.05, radius: 0.34 });
      }
      for (let index = 0; index < 3; index += 1) {
        const above = roverAtTrigger.clone().add(new THREE.Vector3(randRange(-0.25, 0.25), 2.6 + index * 0.4, randRange(-0.25, 0.25)));
        this.avalanche.drop(above, roverAtTrigger, { delay: 0.25 + index * 0.12, radius: randRange(0.22, 0.3) });
      }
    }
    await this.wait(window);
    if (!this._alive(token)) return;
    if (!reaction.success) {
      this.roverState.mode = "idle";
      this.battery = 0;
      this._telemetry({ status: "destroyed" });
      this._setStress(100);
      this._fearMark(roverAtTrigger);
      this.effects.dust(roverAtTrigger, { count: 12, spread: 1.2, size: 1.0, life: 3 });
      this.view.shake?.(0.25);
      this._outcome(reaction, false, "Boulders landed on the rover before the retreat began. Rover crushed.");
      return;
    }
    await this.wait(1.4);
    if (!this._alive(token)) return;
    this._fearMark(roverAtTrigger);
    this._setStress(70);
    this._outcome(reaction, true, "Retreated before the slide; rubble now blocks the gorge. Fear imprint on the slide zone.");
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
