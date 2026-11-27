/**
 * Builds irregular Boulder and Ventifact groups.
 */
import * as THREE from "three";
import { CellRandom } from "../core/CellRandom.js";

const ROCK_COUNT = { Boulders: 1, Ventifacts: 1 };
const EDGE_ROCK_COUNT = { Boulders: 0, Ventifacts: 0 };
const BOULDER_HEIGHT_MULTIPLIER = 1.5;

/**
 * Creates rock clusters from loaded GLB source models.
 */
export class RockCluster {
  /**
   * @param {{models: object}} assets Loaded rock models.
   */
  constructor(assets) {
    this.assets = assets;
  }

  /**
   * @param {{x: number, y: number, type: string}} cell Rock terrain cell.
   * @returns {THREE.Group} Cluster positioned relative to its cell.
   */
  create(cell) {
    const cluster = new THREE.Group();
    const random = new CellRandom(cell);
    for (let index = 0; index < ROCK_COUNT[cell.type]; index += 1) {
      cluster.add(this.createInstance(cell.type, random, false));
    }
    for (let index = 0; index < EDGE_ROCK_COUNT[cell.type]; index += 1) {
      cluster.add(this.createInstance(cell.type, random, true));
    }
    return cluster;
  }

  /**
   * @param {string} type Rock terrain type.
   * @param {CellRandom} random Cell random generator.
   * @param {boolean} edgePosition Whether to use an edge position.
   * @returns {THREE.Object3D} Bounded randomized model instance.
   */
  createInstance(type, random, edgePosition) {
    const model = this.assets.models[type].clone(true);
    let instance = model;
    if (type === "Boulders") {
      model.rotation.set((random.next() - 0.5) * 0.16, random.next() * Math.PI * 2, (random.next() - 0.5) * 0.16);
      const rotatedSize = new THREE.Box3().setFromObject(model).getSize(new THREE.Vector3());
      instance = new THREE.Group();
      instance.add(model);
      const height = (0.8 + random.next() * 0.4) * BOULDER_HEIGHT_MULTIPLIER;
      instance.scale.set(
        1 / Math.max(rotatedSize.x, 0.001),
        height / Math.max(rotatedSize.y, 0.001),
        1 / Math.max(rotatedSize.z, 0.001),
      );
    } else {
      const footprint = new THREE.Box3().setFromObject(model).getSize(new THREE.Vector3());
      instance = new THREE.Group();
      instance.add(model);
      instance.scale.set(
        1 / Math.max(footprint.x, 0.001),
        1,
        1 / Math.max(footprint.z, 0.001),
      );
    }
    instance.position.y -= new THREE.Box3().setFromObject(instance).min.y;
    const edge = random.next() < 0.5;
    const direction = random.next() < 0.5 ? -1 : 1;
    if (edgePosition) {
      instance.position.x = edge ? direction * (0.42 + random.next() * 0.08) : (random.next() - 0.5) * 0.3;
      instance.position.z = edge ? (random.next() - 0.5) * 0.3 : direction * (0.42 + random.next() * 0.08);
    } else {
      instance.position.x = 0;
      instance.position.z = 0;
    }
    return instance;
  }
}
