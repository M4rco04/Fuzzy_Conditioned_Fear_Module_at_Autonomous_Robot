/**
 * Electrified dust storm: darkening sky, fog, wind-driven dust streaks,
 * rolling dust clouds and branching lightning bolts with scene flashes.
 */
import * as THREE from "three";
import { glowTexture, randRange, smokeTexture } from "./HazardFx.js";

const STREAK_COUNT = 3500;
const CLOUD_COUNT = 34;
const STORM_BACKGROUND = new THREE.Color(0x3b2617);
const FOG_COLOR = new THREE.Color(0x8a5a3a);
const WIND = new THREE.Vector3(5.5, 0, 2.2);

export class StormEffect {
  /**
   * @param {import("../scene/TerrainScene.js").TerrainScene} terrainScene
   * @param {THREE.Object3D} parent Hazard group.
   * @param {import("./HazardFx.js").EffectPool} effects
   * @param {{shake?: Function}} hooks
   */
  constructor(terrainScene, parent, effects, hooks = {}) {
    this.terrainScene = terrainScene;
    this.scene = terrainScene.scene;
    this.parent = parent;
    this.effects = effects;
    this.hooks = hooks;
    this.intensity = 0;
    this.targetIntensity = 0;
    this.group = null;
    this.bolts = [];
    this.flash = 0;
    this.autoLightning = null;
    this.baseBackground = this.scene.background.clone();
    this.baseHemi = terrainScene.hemiLight?.intensity ?? 2;
    this.baseSun = terrainScene.sunLight?.intensity ?? 3;
    this.size = Math.max(terrainScene.terrain.width, terrainScene.terrain.height) * 0.9;
  }

  get active() {
    return this.group !== null;
  }

  start(center) {
    if (!this.group) {
      this._build();
    }
    this.center = center.clone();
    this.group.position.set(center.x, 0, center.z);
    this.targetIntensity = 1;
    if (!this.scene.fog) {
      this.scene.fog = new THREE.FogExp2(FOG_COLOR.getHex(), 0);
    }
  }

  stop() {
    this.targetIntensity = 0;
    this.autoLightning = null;
  }

  /** Random strikes around the centre every `interval` seconds. */
  startLightning(center, { radius = 9, minDistance = 2.5, interval = [0.7, 2.2] } = {}) {
    this.autoLightning = { center: center.clone(), radius, minDistance, interval, timer: 1.2 };
  }

  _build() {
    this.group = new THREE.Group();
    this.group.name = "storm";
    const half = this.size / 2;
    const positions = new Float32Array(STREAK_COUNT * 3);
    this.speeds = new Float32Array(STREAK_COUNT);
    for (let index = 0; index < STREAK_COUNT; index += 1) {
      positions[index * 3] = randRange(-half, half);
      positions[index * 3 + 1] = randRange(0.1, 6);
      positions[index * 3 + 2] = randRange(-half, half);
      this.speeds[index] = randRange(0.6, 1.5);
    }
    const geometry = new THREE.BufferGeometry();
    geometry.setAttribute("position", new THREE.BufferAttribute(positions, 3));
    this.streaks = new THREE.Points(geometry, new THREE.PointsMaterial({
      map: glowTexture(),
      color: 0xd8a878,
      size: 0.12,
      transparent: true,
      opacity: 0,
      depthWrite: false,
      sizeAttenuation: true,
    }));
    this.streaks.frustumCulled = false;
    this.group.add(this.streaks);

    this.clouds = [];
    for (let index = 0; index < CLOUD_COUNT; index += 1) {
      const sprite = new THREE.Sprite(new THREE.SpriteMaterial({
        map: index % 2 ? smokeTexture() : (this.terrainScene.assets?.dustStorm ?? smokeTexture()),
        color: 0xb88660,
        transparent: true,
        opacity: 0,
        depthWrite: false,
      }));
      sprite.position.set(randRange(-half, half), randRange(0.6, 3.5), randRange(-half, half));
      const scale = randRange(4, 9);
      sprite.scale.set(scale, scale * 0.6, 1);
      sprite.material.rotation = Math.random() * Math.PI;
      sprite.userData.opacity = randRange(0.18, 0.4);
      sprite.userData.speed = randRange(0.5, 1.1);
      this.clouds.push(sprite);
      this.group.add(sprite);
    }
    this.parent.add(this.group);
  }

  /**
   * Strikes lightning from the sky to `target`.
   *
   * @param {THREE.Vector3} target World point.
   * @param {{power?: number}} options
   */
  strike(target, { power = 1 } = {}) {
    const top = target.clone().add(new THREE.Vector3(randRange(-3, 3), 16 + randRange(0, 4), randRange(-3, 3)));
    const points = this._jagged(top, target, 7, 1.3);
    const bolt = new THREE.Group();
    bolt.add(this._tube(points, 0.035 * power, 0xffffff, 1));
    bolt.add(this._tube(points, 0.16 * power, 0x9fc4ff, 0.35));
    for (let branch = 0; branch < 4; branch += 1) {
      const from = points[Math.floor(randRange(0.15, 0.7) * points.length)];
      const to = from.clone().add(new THREE.Vector3(randRange(-3, 3), -randRange(1.5, 4), randRange(-3, 3)));
      const branchPoints = this._jagged(from, to, 4, 0.6);
      bolt.add(this._tube(branchPoints, 0.02 * power, 0xdde8ff, 0.8));
    }
    const glow = new THREE.Sprite(new THREE.SpriteMaterial({
      map: glowTexture(),
      color: 0xbcd4ff,
      transparent: true,
      depthWrite: false,
      blending: THREE.AdditiveBlending,
    }));
    glow.position.copy(target).add(new THREE.Vector3(0, 0.3, 0));
    glow.scale.setScalar(3 * power);
    bolt.add(glow);
    this.effects.add(bolt, 0.42, (object, t) => {
      // Re-strike flicker.
      const flicker = t < 0.15 || (t > 0.3 && t < 0.42) || (t > 0.6 && t < 0.68) ? 1 : 0.15;
      object.traverse((child) => {
        if (child.material) {
          child.material.opacity = (child.userData.baseOpacity ?? 1) * flicker * (1 - t * 0.5);
        }
      });
    });
    this.effects.light(target.clone().add(new THREE.Vector3(0, 1.2, 0)), {
      color: 0xc8dcff,
      intensity: 120 * power,
      distance: 18,
      life: 0.45,
    });
    this.effects.dust(target, { count: 6, color: 0x9a8070, spread: 0.8, size: 0.6, life: 1.6 });
    this.flash = Math.max(this.flash, 0.9 * power);
    this.hooks.shake?.(0.12 * power);
    return bolt;
  }

  _jagged(from, to, depth, displacement) {
    let points = [from.clone(), to.clone()];
    let amount = displacement;
    for (let level = 0; level < depth; level += 1) {
      const next = [points[0]];
      for (let index = 1; index < points.length; index += 1) {
        const a = points[index - 1];
        const b = points[index];
        const mid = a.clone().add(b).multiplyScalar(0.5);
        mid.x += randRange(-amount, amount);
        mid.z += randRange(-amount, amount);
        mid.y += randRange(-amount, amount) * 0.3;
        next.push(mid, b);
      }
      points = next;
      amount *= 0.55;
    }
    return points;
  }

  _tube(points, radius, color, opacity) {
    const path = new THREE.CurvePath();
    for (let index = 1; index < points.length; index += 1) {
      path.add(new THREE.LineCurve3(points[index - 1], points[index]));
    }
    const mesh = new THREE.Mesh(
      new THREE.TubeGeometry(path, points.length * 2, radius, 5, false),
      new THREE.MeshBasicMaterial({
        color,
        transparent: true,
        opacity,
        depthWrite: false,
        blending: THREE.AdditiveBlending,
        fog: false,
      }),
    );
    mesh.userData.baseOpacity = opacity;
    return mesh;
  }

  update(dt) {
    if (!this.group) {
      return;
    }
    const rate = this.targetIntensity > this.intensity ? 0.35 : 0.25;
    this.intensity += Math.sign(this.targetIntensity - this.intensity) * Math.min(Math.abs(this.targetIntensity - this.intensity), dt * rate);
    const k = this.intensity;
    this.flash = Math.max(0, this.flash - dt * 4.5);

    const background = this.baseBackground.clone().lerp(STORM_BACKGROUND, k);
    background.lerp(new THREE.Color(0xcfdcff), this.flash * 0.6);
    this.scene.background.copy(background);
    if (this.scene.fog) {
      this.scene.fog.density = 0.055 * k;
      this.scene.fog.color.copy(FOG_COLOR).lerp(new THREE.Color(0xd8e2ff), this.flash * 0.5);
    }
    if (this.terrainScene.hemiLight) {
      this.terrainScene.hemiLight.intensity = this.baseHemi * (1 - 0.55 * k) + this.flash * 4;
    }
    if (this.terrainScene.sunLight) {
      this.terrainScene.sunLight.intensity = this.baseSun * (1 - 0.8 * k);
    }

    const half = this.size / 2;
    const positions = this.streaks.geometry.attributes.position.array;
    for (let index = 0; index < STREAK_COUNT; index += 1) {
      const speed = this.speeds[index];
      positions[index * 3] += WIND.x * speed * dt;
      positions[index * 3 + 1] += Math.sin(positions[index * 3] * 0.7 + index) * 0.4 * dt;
      positions[index * 3 + 2] += WIND.z * speed * dt;
      if (positions[index * 3] > half) positions[index * 3] -= this.size;
      if (positions[index * 3 + 2] > half) positions[index * 3 + 2] -= this.size;
      if (positions[index * 3 + 1] < 0.05 || positions[index * 3 + 1] > 6.5) positions[index * 3 + 1] = randRange(0.1, 6);
    }
    this.streaks.geometry.attributes.position.needsUpdate = true;
    this.streaks.material.opacity = 0.75 * k;
    for (const cloud of this.clouds) {
      cloud.position.x += WIND.x * cloud.userData.speed * 0.5 * dt;
      cloud.position.z += WIND.z * cloud.userData.speed * 0.5 * dt;
      if (cloud.position.x > half) cloud.position.x -= this.size;
      if (cloud.position.z > half) cloud.position.z -= this.size;
      cloud.material.rotation += dt * 0.05;
      cloud.material.opacity = cloud.userData.opacity * k;
    }

    if (this.autoLightning && k > 0.5) {
      const auto = this.autoLightning;
      auto.timer -= dt;
      if (auto.timer <= 0) {
        auto.timer = randRange(auto.interval[0], auto.interval[1]);
        const angle = Math.random() * Math.PI * 2;
        const distance = randRange(auto.minDistance, auto.radius);
        const point = auto.center.clone().add(new THREE.Vector3(Math.cos(angle) * distance, 0, Math.sin(angle) * distance));
        point.y = this.hooks.groundAt?.(point.x, point.z) ?? 0.2;
        this.strike(point, { power: randRange(0.7, 1.1) });
      }
    }

    if (this.targetIntensity === 0 && this.intensity <= 0.001) {
      this._teardown();
    }
  }

  _teardown() {
    if (!this.group) {
      return;
    }
    this.group.removeFromParent();
    this.streaks.geometry.dispose();
    this.streaks.material.dispose();
    for (const cloud of this.clouds) {
      cloud.material.dispose();
    }
    this.group = null;
    this.scene.fog = null;
    this.scene.background.copy(this.baseBackground);
    if (this.terrainScene.hemiLight) this.terrainScene.hemiLight.intensity = this.baseHemi;
    if (this.terrainScene.sunLight) this.terrainScene.sunLight.intensity = this.baseSun;
  }

  clearNow() {
    this.targetIntensity = 0;
    this.intensity = 0;
    this.autoLightning = null;
    this.flash = 0;
    this._teardown();
  }
}
