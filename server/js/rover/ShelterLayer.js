/**
 * Shelters from meteors and lightning, and the rovers' reactions to the
 * hazards.
 *
 * - every shelter cell of the map (safe regolith next to large boulders,
 *   sent with the terrain, and again in the snapshot when a boulder left by
 *   rocks made new ones) gets a thin blue hexagon outline;
 * - a rover driving to a shelter gets a dashed line to the chosen cell and a
 *   pulsing marker on it;
 * - a rover waiting in its shelter gets a bright filled hexagon, a rover with
 *   no shelter known within reach (it drives on with its mission and looks
 *   for one) an orange one;
 * - a rover getting away from a steep wall (rocks, a breaking edge, or the
 *   learnt tremor or tilt) gets the same line and marker in green, and a
 *   green hexagon once it holds clear of the walls.
 */
import * as THREE from "three";

const SHELTER_COLOR = 0x9fb8ff;
const NO_SHELTER_COLOR = 0xffa040;
const AWAY_COLOR = 0x8fe3a0;
const OUTLINE_LIFT = 0.03;
const MARKER_LIFT = 0.045;

export class ShelterLayer {
  /**
   * @param {{group: THREE.Group, terrain: object, worldPosition: (x: number, y: number) => THREE.Vector3}} options
   */
  constructor({ group, terrain, worldPosition }) {
    this.terrain = terrain;
    this.worldPosition = worldPosition;
    this.group = new THREE.Group();
    this.group.name = "shelter-layer";
    group.add(this.group);
    this.outlines = null;
    // Terrain version the outlines were drawn for (rocks change it).
    this.version = 0;
    this.visible = true;
    this.enabled = false;
    this.rovers = new Map();
    this.elapsed = 0;
  }

  /** Shows or hides the outlines of all shelter cells (panel toggle). */
  setVisible(visible) {
    this.visible = Boolean(visible);
    if (this.outlines) {
      this.outlines.visible = this.visible;
    }
  }

  apply(snapshot) {
    const env = snapshot.environment ?? {};
    // Shelters cover from the sky: shown while meteors or storms are on.
    this.enabled = Boolean(env.sky_enabled ?? env.enabled);
    const version = Number(env.terrain_version ?? 0);
    if (version !== this.version) {
      // A boulder left by rocks made new shelters (a reset removes them).
      this._removeOutlines();
      this.version = version;
    }
    if (this.enabled && !this.outlines) {
      const cells = version > 0 && Array.isArray(env.shelters) ? env.shelters : this.terrain?.shelters ?? [];
      this._buildOutlines(cells);
    }
    if (this.outlines) {
      this.outlines.visible = this.enabled && this.visible;
    }
    const seen = new Set();
    for (const rover of snapshot.rovers ?? []) {
      seen.add(rover.rover_id);
      this._applyRover(rover);
    }
    for (const id of [...this.rovers.keys()]) {
      if (!seen.has(id)) {
        this._removeRover(id);
      }
    }
  }

  update(dt) {
    this.elapsed += dt;
    const pulse = 0.5 + 0.5 * Math.sin(this.elapsed * 4);
    for (const entry of this.rovers.values()) {
      if (entry.target.visible) {
        entry.target.scale.setScalar(0.85 + 0.25 * pulse);
        entry.target.material.opacity = 0.45 + 0.4 * pulse;
      }
      if (entry.line.visible) {
        entry.line.material.dashOffset = -this.elapsed * 0.8;
      }
    }
  }

  dispose() {
    for (const id of [...this.rovers.keys()]) {
      this._removeRover(id);
    }
    this._removeOutlines();
    this.group.removeFromParent();
  }

  _removeOutlines() {
    if (this.outlines) {
      this.outlines.removeFromParent();
      this.outlines.geometry.dispose();
      this.outlines.material.dispose();
      this.outlines = null;
    }
  }

  _buildOutlines(cells) {
    if (!cells.length) {
      return;
    }
    // One instanced hexagon ring for all shelter cells.
    const geometry = new THREE.RingGeometry(0.36, 0.42, 6);
    geometry.rotateX(-Math.PI / 2);
    const material = new THREE.MeshBasicMaterial({
      color: SHELTER_COLOR,
      transparent: true,
      opacity: 0.55,
      side: THREE.DoubleSide,
      depthWrite: false,
    });
    const mesh = new THREE.InstancedMesh(geometry, material, cells.length);
    mesh.name = "shelter-outlines";
    const matrix = new THREE.Matrix4();
    cells.forEach(([x, y], index) => {
      const world = this.worldPosition(x, y);
      matrix.makeTranslation(world.x, world.y + OUTLINE_LIFT, world.z);
      mesh.setMatrixAt(index, matrix);
    });
    mesh.instanceMatrix.needsUpdate = true;
    mesh.renderOrder = 2;
    this.outlines = mesh;
    this.group.add(mesh);
  }

  _ensureRover(id) {
    let entry = this.rovers.get(id);
    if (entry) {
      return entry;
    }
    const target = new THREE.Mesh(
      new THREE.RingGeometry(0.2, 0.42, 6).rotateX(-Math.PI / 2),
      new THREE.MeshBasicMaterial({
        color: SHELTER_COLOR,
        transparent: true,
        opacity: 0.8,
        side: THREE.DoubleSide,
        depthWrite: false,
      }),
    );
    target.visible = false;
    const here = new THREE.Mesh(
      new THREE.CircleGeometry(0.42, 6).rotateX(-Math.PI / 2),
      new THREE.MeshBasicMaterial({
        color: SHELTER_COLOR,
        transparent: true,
        opacity: 0.45,
        side: THREE.DoubleSide,
        depthWrite: false,
      }),
    );
    here.visible = false;
    const line = new THREE.Line(
      new THREE.BufferGeometry().setFromPoints([new THREE.Vector3(), new THREE.Vector3()]),
      new THREE.LineDashedMaterial({
        color: SHELTER_COLOR,
        dashSize: 0.18,
        gapSize: 0.12,
        transparent: true,
        opacity: 0.9,
        depthWrite: false,
      }),
    );
    line.visible = false;
    this.group.add(target, here, line);
    entry = { target, here, line };
    this.rovers.set(id, entry);
    return entry;
  }

  _applyRover(rover) {
    // Away from a wall comes first, as in the strategies.
    const away = rover.away_state ?? null;
    const state = away ? (away === "away" ? "in_shelter" : "seeking") : rover.shelter_state ?? null;
    if (!state && !this.rovers.has(rover.rover_id)) {
      return;
    }
    const entry = this._ensureRover(rover.rover_id);
    const [px, py] = rover.position;
    const position = this.worldPosition(px, py);
    const target = away ? rover.away_target : rover.shelter_target;
    const color = away ? AWAY_COLOR : SHELTER_COLOR;
    entry.target.material.color.setHex(color);
    entry.line.material.color.setHex(color);
    entry.target.visible = false;
    entry.here.visible = false;
    entry.line.visible = false;
    if (state === "seeking" && target) {
      const goal = this.worldPosition(target[0], target[1]);
      entry.target.position.set(goal.x, goal.y + MARKER_LIFT, goal.z);
      entry.target.visible = true;
      const attribute = entry.line.geometry.getAttribute("position");
      attribute.setXYZ(0, position.x, position.y + 0.12, position.z);
      attribute.setXYZ(1, goal.x, goal.y + 0.12, goal.z);
      attribute.needsUpdate = true;
      entry.line.geometry.computeBoundingSphere();
      entry.line.computeLineDistances();
      entry.line.visible = true;
    } else if (state === "in_shelter" || state === "no_shelter") {
      entry.here.material.color.setHex(state === "in_shelter" ? color : NO_SHELTER_COLOR);
      entry.here.position.set(position.x, position.y + MARKER_LIFT, position.z);
      entry.here.visible = true;
    }
  }

  _removeRover(id) {
    const entry = this.rovers.get(id);
    if (!entry) {
      return;
    }
    for (const object of [entry.target, entry.here, entry.line]) {
      object.removeFromParent();
      object.geometry.dispose();
      object.material.dispose();
    }
    this.rovers.delete(id);
  }
}
