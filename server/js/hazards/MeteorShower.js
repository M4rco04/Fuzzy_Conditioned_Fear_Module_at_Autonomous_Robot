/**
 * Meteor shower: glowing bolides with fiery trails that strike the terrain,
 * leaving scorched craters, debris, dust and a shock wave.
 */
import * as THREE from "three";
import { EffectPool, craterTexture, glowTexture, randRange, smokeTexture } from "./HazardFx.js";

const ENTRY_DIRECTION = new THREE.Vector3(-0.55, 1, -0.35).normalize();
const SPEED = 17;

const MAX_CRATERS = 120;

function disposeMeteor(meteor) {
  meteor.group.traverse((child) => {
    if (!child.isSprite) {
      child.geometry?.dispose?.();
    }
    child.material?.dispose?.();
    child.dispose?.();
  });
}

export class MeteorShower {
  /**
   * @param {THREE.Object3D} parent Scene group.
   * @param {import("./HazardFx.js").GroundSampler} ground
   * @param {EffectPool} effects Shared effect pool.
   * @param {{onImpact?: Function, shake?: Function}} hooks
   */
  constructor(parent, ground, effects, hooks = {}) {
    this.parent = parent;
    this.ground = ground;
    this.effects = effects;
    this.hooks = hooks;
    this.meteors = [];
    this.craters = new THREE.Group();
    this.craters.name = "meteor-craters";
    parent.add(this.craters);
    this.raining = null;
  }

  /**
   * Launches a single meteor that will hit `target` after `flightTime` s.
   *
   * @returns {object} Meteor record (impact point, eta).
   */
  launch(target, { flightTime = randRange(1.0, 1.8), size = randRange(0.12, 0.26), tag = null } = {}) {
    const impact = target.clone();
    impact.y = this.ground.heightAt(impact.x, impact.z);
    const start = impact.clone().addScaledVector(ENTRY_DIRECTION, SPEED * flightTime);
    const group = new THREE.Group();
    const head = new THREE.Mesh(
      new THREE.IcosahedronGeometry(size, 1),
      new THREE.MeshBasicMaterial({ color: 0xfff1d0 }),
    );
    group.add(head);
    const glow = new THREE.Sprite(new THREE.SpriteMaterial({
      map: glowTexture(),
      color: 0xffa04a,
      transparent: true,
      depthWrite: false,
      blending: THREE.AdditiveBlending,
    }));
    glow.scale.setScalar(size * 9);
    group.add(glow);
    group.position.copy(start);
    this.parent.add(group);
    const meteor = {
      group,
      head,
      start,
      impact,
      size,
      tag,
      flightTime,
      age: 0,
      trailTimer: 0,
    };
    this.meteors.push(meteor);
    return meteor;
  }

  /**
   * Random shower around a centre for `duration` seconds.
   */
  startShower(center, { radius = 8, duration = 9, rate = 2.2 } = {}) {
    this.raining = { center: center.clone(), radius, remaining: duration, rate, timer: 0 };
  }

  stopShower() {
    this.raining = null;
  }

  update(dt) {
    if (this.raining) {
      const rain = this.raining;
      rain.remaining -= dt;
      rain.timer -= dt;
      if (rain.timer <= 0) {
        rain.timer = randRange(0.4, 1.6) / rain.rate;
        const angle = Math.random() * Math.PI * 2;
        const distance = Math.sqrt(Math.random()) * rain.radius;
        const target = rain.center.clone().add(new THREE.Vector3(Math.cos(angle) * distance, 0, Math.sin(angle) * distance));
        if (this.ground.inside(target.x, target.z)) {
          this.launch(target);
        }
      }
      if (rain.remaining <= 0) {
        this.raining = null;
      }
    }

    for (let index = this.meteors.length - 1; index >= 0; index -= 1) {
      const meteor = this.meteors[index];
      meteor.age += dt;
      const t = Math.min(1, meteor.age / meteor.flightTime);
      meteor.group.position.lerpVectors(meteor.start, meteor.impact, t);
      meteor.head.rotation.x += dt * 8;
      meteor.trailTimer += dt;
      if (meteor.trailTimer > 0.016) {
        meteor.trailTimer = 0;
        this._trail(meteor);
      }
      if (t >= 1) {
        this._impact(meteor);
        meteor.group.removeFromParent();
        disposeMeteor(meteor);
        this.meteors.splice(index, 1);
      }
    }
  }

  _trail(meteor) {
    const position = meteor.group.position.clone();
    const fire = new THREE.Sprite(new THREE.SpriteMaterial({
      map: glowTexture(),
      color: 0xff7a2a,
      transparent: true,
      depthWrite: false,
      blending: THREE.AdditiveBlending,
    }));
    fire.position.copy(position);
    const start = meteor.size * 6;
    this.effects.add(fire, 0.45, (object, t) => {
      const scale = start * (1 - t * 0.7);
      object.scale.set(scale, scale, 1);
      object.material.opacity = (1 - t) * 0.85;
      object.material.color.setHSL(0.07 - t * 0.05, 1, 0.55 - t * 0.3);
    });
    const smoke = new THREE.Sprite(new THREE.SpriteMaterial({
      map: smokeTexture(),
      color: 0x5a4a40,
      transparent: true,
      depthWrite: false,
    }));
    smoke.position.copy(position);
    this.effects.add(smoke, 1.6, (object, t) => {
      const scale = meteor.size * (4 + t * 10);
      object.scale.set(scale, scale, 1);
      object.material.opacity = (1 - t) * 0.35;
    });
  }

  _impact(meteor) {
    const point = meteor.impact.clone();
    point.y = this.ground.heightAt(point.x, point.z);
    const power = meteor.size / 0.2;
    this.effects.flash(point.clone().add(new THREE.Vector3(0, 0.3, 0)), { size: 3.5 * power, life: 0.5 });
    this.effects.light(point.clone().add(new THREE.Vector3(0, 0.8, 0)), { intensity: 60 * power, distance: 10 * power });
    this.effects.shockwave(point, { radius: 1.6 * power });
    this.effects.debris(point, this.ground, {
      count: Math.round(14 * power),
      speed: 4.5 * Math.sqrt(power),
      emissive: 0xff5a1a,
      color: 0x4a2f20,
    });
    this.effects.dust(point, { count: Math.round(9 * power), spread: 1.4 * power, rise: 1.2, size: 0.8 * power, life: 2.8 });
    this._crater(point, 0.75 * power);
    this.hooks.shake?.(0.18 * power);
    this.hooks.onImpact?.(meteor, point);
  }

  _crater(point, radius) {
    const crater = new THREE.Mesh(
      new THREE.CircleGeometry(radius, 32),
      new THREE.MeshBasicMaterial({
        map: craterTexture(),
        transparent: true,
        depthWrite: false,
        polygonOffset: true,
        polygonOffsetFactor: -2,
      }),
    );
    crater.rotation.x = -Math.PI / 2;
    crater.rotation.z = Math.random() * Math.PI * 2;
    crater.position.set(point.x, point.y + 0.012, point.z);
    this.craters.add(crater);
    // A long run leaves many craters: keep the newest ones only.
    while (this.craters.children.length > MAX_CRATERS) {
      const oldest = this.craters.children[0];
      oldest.removeFromParent();
      oldest.geometry.dispose();
      oldest.material.dispose();
    }
    // Glowing molten centre that cools down.
    const ember = new THREE.Mesh(
      new THREE.CircleGeometry(radius * 0.35, 24),
      new THREE.MeshBasicMaterial({ color: 0xff6a20, transparent: true, depthWrite: false, blending: THREE.AdditiveBlending }),
    );
    ember.rotation.x = -Math.PI / 2;
    ember.position.set(point.x, point.y + 0.018, point.z);
    this.effects.add(ember, 4, (object, t) => {
      object.material.opacity = (1 - t) * 0.9;
    });
  }

  clear() {
    this.raining = null;
    for (const meteor of this.meteors) {
      meteor.group.removeFromParent();
      disposeMeteor(meteor);
    }
    this.meteors = [];
    for (const crater of [...this.craters.children]) {
      crater.removeFromParent();
      crater.geometry.dispose();
      crater.material.dispose();
    }
  }
}
