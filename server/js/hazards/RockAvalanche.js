/**
 * Rock avalanche: boulders break off the ravine rims, tumble down the
 * walls, bounce and pile up on the floor, raising dust.
 */
import * as THREE from "three";
import { TerrainBody, randRange } from "./HazardFx.js";

export class RockAvalanche {
  /**
   * @param {THREE.Object3D} parent Hazard group.
   * @param {object} assets Terrain assets (Boulder.glb model).
   * @param {import("./HazardFx.js").GroundSampler} ground
   * @param {import("./HazardFx.js").EffectPool} effects
   * @param {{shake?: Function}} hooks
   */
  constructor(parent, assets, ground, effects, hooks = {}) {
    this.parent = parent;
    this.assets = assets;
    this.ground = ground;
    this.effects = effects;
    this.hooks = hooks;
    this.group = new THREE.Group();
    this.group.name = "rock-avalanche";
    parent.add(this.group);
    this.bodies = [];
    this.pending = [];
    this.fallbackMaterial = new THREE.MeshStandardMaterial({ color: 0x6d4a35, roughness: 0.95, flatShading: true });
  }

  _rockMesh(radius) {
    const source = this.assets?.models?.Boulders;
    if (source) {
      const model = source.clone(true);
      const size = new THREE.Box3().setFromObject(model).getSize(new THREE.Vector3());
      const wrapper = new THREE.Group();
      const center = new THREE.Box3().setFromObject(model).getCenter(new THREE.Vector3());
      model.position.sub(center);
      wrapper.add(model);
      const scale = (radius * 2) / Math.max(size.x, size.y, size.z, 0.001);
      model.scale.multiplyScalar(scale);
      model.position.multiplyScalar(scale);
      wrapper.userData.sharedMaterials = true;
      return wrapper;
    }
    return new THREE.Mesh(new THREE.DodecahedronGeometry(radius, 0), this.fallbackMaterial);
  }

  /**
   * Schedules a rock that breaks off `from` and is thrown towards `towards`.
   */
  drop(from, towards, { delay = 0, radius = randRange(0.12, 0.32) } = {}) {
    this.pending.push({ from: from.clone(), towards: towards.clone(), delay, radius });
  }

  /**
   * Releases a whole slide from two rim lines.
   *
   * @param {Array<{rim: THREE.Vector3, floor: THREE.Vector3}>} sources Rim/floor pairs.
   * @param {{count?: number, duration?: number}} options
   */
  release(sources, { count = 40, duration = 1.8 } = {}) {
    for (let index = 0; index < count; index += 1) {
      const source = sources[index % sources.length];
      const jitter = new THREE.Vector3(randRange(-0.4, 0.4), randRange(0.1, 0.5), randRange(-0.4, 0.4));
      const target = source.floor.clone().add(new THREE.Vector3(randRange(-0.6, 0.6), 0, randRange(-0.6, 0.6)));
      this.drop(source.rim.clone().add(jitter), target, { delay: randRange(0, duration) });
    }
    for (const source of sources) {
      this.effects.dust(source.rim, { count: 3, spread: 1.0, size: 1.2, life: 2.6, opacity: 0.45 });
    }
  }

  _spawn(item) {
    const rock = this._rockMesh(item.radius);
    rock.position.copy(item.from);
    rock.position.y += item.radius;
    this.group.add(rock);
    const horizontal = item.towards.clone().sub(item.from);
    horizontal.y = 0;
    const distance = horizontal.length();
    horizontal.normalize();
    const drop = Math.max(0.5, item.from.y - item.towards.y);
    const fallTime = Math.sqrt((2 * drop) / 9);
    const speed = distance / Math.max(0.3, fallTime + 0.15);
    const body = new TerrainBody(rock, {
      velocity: new THREE.Vector3(horizontal.x * speed, randRange(0.5, 1.6), horizontal.z * speed),
      spin: new THREE.Vector3(randRange(-6, 6), randRange(-3, 3), randRange(-6, 6)),
      radius: item.radius * 0.8,
      bounce: 0.28,
      friction: 1.6,
    });
    body.onImpact = (impactSpeed, position) => {
      if (impactSpeed > 2.5) {
        this.effects.dust(position, { count: 2, spread: 0.6, size: 0.5 + item.radius, life: 1.8, opacity: 0.5 });
        this.effects.debris(position, this.ground, { count: 3, speed: 1.8, size: 0.04, life: 1.4 });
        this.hooks.shake?.(Math.min(0.06, impactSpeed * 0.006));
      }
      this.hooks.onRockImpact?.(position, item.radius, impactSpeed);
    };
    this.bodies.push(body);
  }

  update(dt) {
    for (let index = this.pending.length - 1; index >= 0; index -= 1) {
      const item = this.pending[index];
      item.delay -= dt;
      if (item.delay <= 0) {
        this._spawn(item);
        this.pending.splice(index, 1);
      }
    }
    for (const body of this.bodies) {
      body.step(Math.min(dt, 1 / 60), this.ground);
    }
  }

  get rocks() {
    return this.bodies.map((body) => body.object);
  }

  clear() {
    this.pending = [];
    for (const body of this.bodies) {
      body.object.removeFromParent();
      if (!body.object.userData.sharedMaterials) {
        body.object.geometry?.dispose();
      }
    }
    this.bodies = [];
  }
}
