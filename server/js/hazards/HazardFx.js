/**
 * Shared building blocks for the hazard scenarios: procedural textures,
 * a tiny rigid-body integrator on the cube terrain, particle bursts,
 * shock-wave rings and short-lived lights.
 *
 * Everything here is display-only; nothing feeds back into the Python
 * simulation.
 */
import * as THREE from "three";

export const GRAVITY = 9.0;
export const clamp01 = (value) => Math.max(0, Math.min(1, value));
export const ease = (t) => t * t * (3 - 2 * t);
export const randRange = (min, max) => min + Math.random() * (max - min);

const textureCache = new Map();

function canvasTexture(key, size, paint) {
  if (textureCache.has(key)) {
    return textureCache.get(key);
  }
  const canvas = document.createElement("canvas");
  canvas.width = size;
  canvas.height = size;
  paint(canvas.getContext("2d"), size);
  const texture = new THREE.CanvasTexture(canvas);
  texture.colorSpace = THREE.SRGBColorSpace;
  textureCache.set(key, texture);
  return texture;
}

/** Soft radial glow (white centre, transparent edge). */
export function glowTexture() {
  return canvasTexture("glow", 128, (ctx, size) => {
    const gradient = ctx.createRadialGradient(size / 2, size / 2, 0, size / 2, size / 2, size / 2);
    gradient.addColorStop(0, "rgba(255,255,255,1)");
    gradient.addColorStop(0.22, "rgba(255,240,210,0.85)");
    gradient.addColorStop(0.55, "rgba(255,170,90,0.25)");
    gradient.addColorStop(1, "rgba(255,120,40,0)");
    ctx.fillStyle = gradient;
    ctx.fillRect(0, 0, size, size);
  });
}

/** Scorched impact crater decal: dark centre, raised bright ejecta rim. */
export function craterTexture() {
  return canvasTexture("crater", 256, (ctx, size) => {
    const c = size / 2;
    const gradient = ctx.createRadialGradient(c, c, 0, c, c, c);
    gradient.addColorStop(0, "rgba(18,10,6,0.95)");
    gradient.addColorStop(0.42, "rgba(40,22,12,0.9)");
    gradient.addColorStop(0.58, "rgba(150,96,60,0.85)");
    gradient.addColorStop(0.7, "rgba(90,52,30,0.55)");
    gradient.addColorStop(1, "rgba(60,35,20,0)");
    ctx.fillStyle = gradient;
    ctx.fillRect(0, 0, size, size);
    for (let index = 0; index < 26; index += 1) {
      const angle = (index / 26) * Math.PI * 2 + Math.random() * 0.2;
      const length = c * (0.65 + Math.random() * 0.35);
      ctx.strokeStyle = `rgba(30,18,10,${0.25 + Math.random() * 0.3})`;
      ctx.lineWidth = 2 + Math.random() * 4;
      ctx.beginPath();
      ctx.moveTo(c + Math.cos(angle) * c * 0.5, c + Math.sin(angle) * c * 0.5);
      ctx.lineTo(c + Math.cos(angle) * length, c + Math.sin(angle) * length);
      ctx.stroke();
    }
  });
}

/** Puffy smoke / dust sprite. */
export function smokeTexture() {
  return canvasTexture("smoke", 128, (ctx, size) => {
    for (let index = 0; index < 14; index += 1) {
      const x = size * (0.3 + Math.random() * 0.4);
      const y = size * (0.3 + Math.random() * 0.4);
      const r = size * (0.15 + Math.random() * 0.2);
      const gradient = ctx.createRadialGradient(x, y, 0, x, y, r);
      gradient.addColorStop(0, "rgba(255,255,255,0.35)");
      gradient.addColorStop(1, "rgba(255,255,255,0)");
      ctx.fillStyle = gradient;
      ctx.fillRect(0, 0, size, size);
    }
  });
}

/**
 * Maps world coordinates to the cube terrain heights.
 */
export class GroundSampler {
  constructor(terrain, terrainRenderer) {
    this.terrain = terrain;
    this.renderer = terrainRenderer;
  }

  toGrid(x, z) {
    const gx = Math.round(x + (this.terrain.width - 1) / 2);
    const gy = Math.round(z + (this.terrain.height - 1) / 2);
    return [
      Math.max(0, Math.min(this.terrain.width - 1, gx)),
      Math.max(0, Math.min(this.terrain.height - 1, gy)),
    ];
  }

  toWorld(gx, gy) {
    return new THREE.Vector3(
      gx - (this.terrain.width - 1) / 2,
      this.renderer.heightAt(gx, gy),
      gy - (this.terrain.height - 1) / 2,
    );
  }

  heightAt(x, z) {
    const [gx, gy] = this.toGrid(x, z);
    return this.renderer.heightAt(gx, gy);
  }

  inside(x, z) {
    const gx = x + (this.terrain.width - 1) / 2;
    const gy = z + (this.terrain.height - 1) / 2;
    return gx > -0.5 && gy > -0.5 && gx < this.terrain.width - 0.5 && gy < this.terrain.height - 0.5;
  }
}

/**
 * Point-mass with spin that bounces on the stepped terrain. Steps that are
 * higher than the body act as walls and reflect it.
 */
export class TerrainBody {
  constructor(object, { velocity, spin, radius = 0.15, bounce = 0.35, friction = 2.2 } = {}) {
    this.object = object;
    this.velocity = velocity?.clone() ?? new THREE.Vector3();
    this.spin = spin?.clone() ?? new THREE.Vector3();
    this.radius = radius;
    this.bounce = bounce;
    this.friction = friction;
    this.restTime = 0;
    this.settled = false;
    this.onImpact = null;
  }

  step(dt, ground) {
    if (this.settled) {
      return;
    }
    const position = this.object.position;
    this.velocity.y -= GRAVITY * dt;
    const nextX = position.x + this.velocity.x * dt;
    const nextZ = position.z + this.velocity.z * dt;
    const bottom = position.y - this.radius;
    const nextGround = ground.heightAt(nextX, nextZ);
    if (nextGround > bottom + 0.12 && ground.inside(nextX, nextZ)) {
      this.velocity.x *= -0.3;
      this.velocity.z *= -0.3;
    } else {
      position.x = nextX;
      position.z = nextZ;
    }
    position.y += this.velocity.y * dt;
    const floor = ground.heightAt(position.x, position.z) + this.radius;
    if (position.y < floor) {
      const impactSpeed = -this.velocity.y;
      position.y = floor;
      if (impactSpeed > 0.9) {
        this.velocity.y = impactSpeed * this.bounce;
        this.onImpact?.(impactSpeed, position);
      } else {
        this.velocity.y = 0;
      }
      const damping = Math.exp(-this.friction * dt * 4);
      this.velocity.x *= damping;
      this.velocity.z *= damping;
      this.spin.multiplyScalar(damping);
    }
    this.object.rotation.x += this.spin.x * dt;
    this.object.rotation.y += this.spin.y * dt;
    this.object.rotation.z += this.spin.z * dt;
    const speed = this.velocity.length();
    const resting = position.y <= floor + 0.001 && speed < 0.15;
    this.restTime = resting ? this.restTime + dt : 0;
    if (this.restTime > 0.35) {
      this.settled = true;
    }
  }
}

/**
 * Pool of short-lived visual effects updated every frame.
 */
export class EffectPool {
  constructor(parent, lightCount = 4) {
    this.parent = parent;
    this.items = [];
    // A fixed pool of lights: changing the number of lights in a three.js
    // scene recompiles every shader, which would stutter on each impact.
    this.lights = [];
    for (let index = 0; index < lightCount; index += 1) {
      const light = new THREE.PointLight(0xffffff, 0, 10, 1.6);
      light.userData.busyUntil = 0;
      parent.add(light);
      this.lights.push({ light, age: 0, life: 0, intensity: 0 });
    }
  }

  /**
   * @param {THREE.Object3D} object Object to add.
   * @param {number} life Seconds.
   * @param {(object: THREE.Object3D, t: number, dt: number) => void} update Per-frame update.
   */
  add(object, life, update) {
    this.parent.add(object);
    this.items.push({ object, life, age: 0, update });
    return object;
  }

  update(dt) {
    for (const slot of this.lights) {
      if (slot.life <= 0) {
        continue;
      }
      slot.age += dt;
      const t = clamp01(slot.age / slot.life);
      slot.light.intensity = slot.intensity * (1 - t) * (1 - t);
      if (t >= 1) {
        slot.life = 0;
        slot.light.intensity = 0;
      }
    }
    for (let index = this.items.length - 1; index >= 0; index -= 1) {
      const item = this.items[index];
      item.age += dt;
      const t = clamp01(item.age / item.life);
      item.update?.(item.object, t, dt);
      if (t >= 1) {
        disposeObject(item.object);
        this.items.splice(index, 1);
      }
    }
  }

  clear() {
    for (const item of this.items) {
      disposeObject(item.object);
    }
    this.items = [];
    for (const slot of this.lights) {
      slot.life = 0;
      slot.light.intensity = 0;
    }
  }

  /** Expanding ground ring (shock wave). */
  shockwave(position, { color = 0xffc58a, radius = 2.5, life = 0.8 } = {}) {
    const ring = new THREE.Mesh(
      new THREE.RingGeometry(0.3, 0.42, 48),
      new THREE.MeshBasicMaterial({
        color,
        transparent: true,
        opacity: 0.9,
        side: THREE.DoubleSide,
        depthWrite: false,
        blending: THREE.AdditiveBlending,
      }),
    );
    ring.rotation.x = -Math.PI / 2;
    ring.position.copy(position).add(new THREE.Vector3(0, 0.05, 0));
    return this.add(ring, life, (object, t) => {
      object.scale.setScalar(1 + ease(t) * radius * 2.5);
      object.material.opacity = (1 - t) * 0.9;
    });
  }

  /** Billowing dust/smoke puffs. */
  dust(position, { count = 10, color = 0xc8a07a, spread = 0.6, rise = 0.6, size = 0.9, life = 2.2, opacity = 0.55 } = {}) {
    for (let index = 0; index < count; index += 1) {
      const sprite = new THREE.Sprite(new THREE.SpriteMaterial({
        map: smokeTexture(),
        color,
        transparent: true,
        opacity,
        depthWrite: false,
      }));
      sprite.position.copy(position).add(new THREE.Vector3(
        randRange(-spread, spread) * 0.5,
        randRange(0, 0.2),
        randRange(-spread, spread) * 0.5,
      ));
      const drift = new THREE.Vector3(randRange(-spread, spread), randRange(0.3, 1) * rise, randRange(-spread, spread));
      const start = size * randRange(0.5, 1);
      const itemLife = life * randRange(0.7, 1.2);
      sprite.material.rotation = Math.random() * Math.PI * 2;
      this.add(sprite, itemLife, (object, t, dt) => {
        object.position.addScaledVector(drift, dt * (1 - t * 0.7));
        const scale = start * (1 + t * 2.2);
        object.scale.set(scale, scale, 1);
        object.material.opacity = opacity * (1 - t) * Math.min(1, t * 8 + 0.2);
      });
    }
  }

  /** Glowing flash sprite. */
  flash(position, { color = 0xffd9a0, size = 3, life = 0.45 } = {}) {
    const sprite = new THREE.Sprite(new THREE.SpriteMaterial({
      map: glowTexture(),
      color,
      transparent: true,
      depthWrite: false,
      blending: THREE.AdditiveBlending,
    }));
    sprite.position.copy(position);
    return this.add(sprite, life, (object, t) => {
      const scale = size * (0.6 + t * 0.8);
      object.scale.set(scale, scale, 1);
      object.material.opacity = 1 - t;
    });
  }

  /** Point light (from the fixed pool) that decays over its life. */
  light(position, { color = 0xffa860, intensity = 40, distance = 12, life = 0.6 } = {}) {
    const slot = this.lights.reduce((best, item) => {
      const remaining = item.life - item.age;
      const bestRemaining = best.life - best.age;
      return remaining < bestRemaining ? item : best;
    });
    slot.light.position.copy(position);
    slot.light.color.set(color);
    slot.light.distance = distance;
    slot.intensity = intensity;
    slot.light.intensity = intensity;
    slot.age = 0;
    slot.life = life;
    return slot.light;
  }

  /** Ballistic debris fragments bouncing on the terrain. */
  debris(position, ground, { count = 14, color = 0x6b4a33, speed = 4, size = 0.07, life = 2.6, emissive = 0x000000 } = {}) {
    const material = new THREE.MeshStandardMaterial({ color, roughness: 0.9, emissive, emissiveIntensity: 1.2, transparent: true });
    for (let index = 0; index < count; index += 1) {
      const rock = new THREE.Mesh(new THREE.DodecahedronGeometry(size * randRange(0.5, 1.4), 0), material.clone());
      rock.position.copy(position).add(new THREE.Vector3(0, 0.12, 0));
      const angle = Math.random() * Math.PI * 2;
      const horizontal = speed * randRange(0.25, 1);
      const body = new TerrainBody(rock, {
        velocity: new THREE.Vector3(Math.cos(angle) * horizontal, speed * randRange(0.6, 1.3), Math.sin(angle) * horizontal),
        spin: new THREE.Vector3(randRange(-9, 9), randRange(-9, 9), randRange(-9, 9)),
        radius: size * 0.6,
        bounce: 0.3,
      });
      this.add(rock, life * randRange(0.8, 1.2), (object, t, dt) => {
        body.step(dt, ground);
        if (emissive !== 0x000000) {
          object.material.emissiveIntensity = Math.max(0, 1.2 - t * 3);
        }
        object.material.opacity = t > 0.8 ? (1 - t) * 5 : 1;
      });
    }
  }
}

/** Dispose geometry/material/texture-less resources of an object tree. */
export function disposeObject(object) {
  object.removeFromParent();
  object.traverse?.((child) => {
    if (!child.isSprite) {
      child.geometry?.dispose?.();
    }
    if (Array.isArray(child.material)) {
      child.material.forEach((material) => material.dispose());
    } else {
      child.material?.dispose?.();
    }
    child.dispose?.();
  });
}
