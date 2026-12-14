/**
 * Owns the Three.js scene, camera, controls, terrain and rover layers.
 */
import * as THREE from "three";
import { OrbitControls } from "three/addons/controls/OrbitControls.js";
import { TerrainAssetLoader } from "../assets/TerrainAssetLoader.js";
import { TerrainGrid } from "../terrain/TerrainGrid.js";
import { TerrainRenderer } from "../terrain/TerrainRenderer.js";
import { TerrainTooltip } from "../ui/TerrainTooltip.js";
import { RoverTooltip } from "../ui/RoverTooltip.js";
import { RoverLayer } from "../rover/RoverLayer.js";
import { HazardDirector } from "../hazards/HazardDirector.js";
import { EnvironmentLayer } from "../simulation/EnvironmentLayer.js";
import {
  depthDarkeningFor,
  lightDebugModeFor,
  sceneLightingPlan,
} from "../terrain/GorgeLighting.js";
import { displayHeightM, reliefBoostForTerrain } from "../terrain/ReliefBoost.js";

export class TerrainScene {
  /**
   * @param {HTMLElement} container Canvas host element.
   * @param {object} terrain Terrain payload.
   */
  constructor(container, terrain) {
    this.container = container;
    this.terrain = terrain;
    this.isGorge = Array.isArray(terrain.gorge_role);
    this.lightDebugMode = lightDebugModeFor(
      this.isGorge,
      window.location.search,
    );
    this.reliefSettings = this.isGorge
      ? reliefBoostForTerrain(terrain, window.location.search)
      : null;
    this.depthDarkening = this.isGorge
      ? depthDarkeningFor(window.location.search)
      : null;
    this.displayHeightMaxM = this.isGorge
      ? Math.max(...terrain.cells.map((cell) => displayHeightM(
        Number(cell.height_m),
        this.reliefSettings.lowestPlateauHeightM,
        this.reliefSettings.boostFactor,
      )))
      : null;
    if (this.isGorge) {
      console.info(
        `[gorge-viewer] plateau relief boost K=${this.reliefSettings.boostFactor.toFixed(3)}`,
      );
    }
    this.scene = new THREE.Scene();
    this.scene.background = new THREE.Color(0x090b10);
    this.camera = new THREE.PerspectiveCamera(
      45,
      container.clientWidth / container.clientHeight,
      0.1,
      1000,
    );
    this.camera.position.set(
      terrain.width * 0.8,
      terrain.height * 0.9,
      terrain.height * 0.8,
    );
    this.renderer = new THREE.WebGLRenderer({ antialias: true });
    const lighting = sceneLightingPlan(this.isGorge, {
      debugMode: this.lightDebugMode,
    });
    this.renderer.shadowMap.enabled = lighting.shadowMapEnabled;
    if (lighting.shadowMapType) {
      this.renderer.shadowMap.type = THREE[lighting.shadowMapType];
    }
    if (this.isGorge) {
      this.scene.fog = null;
      this.renderer.toneMapping = THREE.NoToneMapping;
      this.renderer.outputColorSpace = THREE.SRGBColorSpace;
    }
    this.renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
    this.renderer.setSize(container.clientWidth, container.clientHeight);
    container.appendChild(this.renderer.domElement);
    this.clock = new THREE.Clock();
    this.focusTarget = null;
    this.focusCamera = null;
    this.followRoverId = null;
    this.followOffset = null;
    this.userOrbiting = false;
    this.initialCameraPosition = this.camera.position.clone();
    this.roverLayer = null;
    this.terrainRenderer = null;
    this.hazards = null;
    this.followObject = null;
    this.shakeAmount = 0;
    this._shakeOffset = new THREE.Vector3();
    this.gorgeOverlay = false;
    this.exaggeration = 1;
  }

  /**
   * Loads assets, adds terrain and rovers, and starts rendering.
   *
   * @returns {Promise<void>}
   */
  async start() {
    this.controls = new OrbitControls(this.camera, this.renderer.domElement);
    this.controls.target.set(0, 0, 0);
    this.controls.maxPolarAngle = Math.PI / 2 - 0.05;
    this.controls.minDistance = 3;
    this.controls.maxDistance =
      Math.max(this.terrain.width, this.terrain.height) * 3;
    this._fitGorgeCamera();
    this.controls.update();
    this.controls.addEventListener("start", () => {
      this.userOrbiting = true;
    });
    this.controls.addEventListener("end", () => {
      this.userOrbiting = false;
      if (this.followRoverId !== null) {
        const followed = this.roverLayer?.focusPosition(this.followRoverId);
        if (followed) {
          this.followOffset = this.camera.position.clone().sub(followed);
          if (Array.isArray(this.terrain.gorge_role)) {
            this.followOffset.y = Math.max(1, this.followOffset.y);
          }
        }
      }
    });

    const lighting = sceneLightingPlan(this.isGorge, {
      debugMode: this.lightDebugMode,
    });
    for (const spec of lighting.lights) {
      if (spec.type === "ambient") {
        const light = new THREE.AmbientLight(spec.color, spec.intensity);
        if (Number.isInteger(spec.layer)) {
          light.layers.set(spec.layer);
        }
        this.scene.add(light);
      } else if (spec.type === "hemisphere") {
        const light = new THREE.HemisphereLight(
          spec.skyColor,
          spec.groundColor,
          spec.intensity,
        );
        this.hemiLight ??= light;
        this.scene.add(light);
      } else if (spec.type === "directional") {
        const light = new THREE.DirectionalLight(spec.color, spec.intensity);
        this.sunLight ??= light;
        light.position.set(...spec.position);
        light.castShadow = spec.castShadow;
        if (spec.shadow) {
          const extent = Math.max(this.terrain.width, this.terrain.height);
          light.shadow.mapSize.set(spec.shadow.mapSize, spec.shadow.mapSize);
          light.shadow.camera.left = -extent;
          light.shadow.camera.right = extent;
          light.shadow.camera.top = extent;
          light.shadow.camera.bottom = -extent;
          light.shadow.camera.near = spec.shadow.near;
          light.shadow.camera.far = spec.shadow.far;
          light.shadow.bias = spec.shadow.bias;
          light.shadow.normalBias = spec.shadow.normalBias;
        }
        this.scene.add(light);
      }
    }

    this.assets = await new TerrainAssetLoader().load();
    if (this.isGorge) {
      const textures = new Set([
        ...Object.values(this.assets.cubeTextures),
        this.assets.safeRegolith,
        this.assets.dustStorm,
      ]);
      for (const texture of textures) {
        if (texture) {
          texture.colorSpace = THREE.SRGBColorSpace;
          texture.needsUpdate = true;
        }
      }
    }
    this.terrainRenderer = new TerrainRenderer(this.assets, {
      lightDebugMode: this.lightDebugMode,
      relief: this.reliefSettings,
      depthDarkening: this.depthDarkening,
    });
    this.scene.add(this.terrainRenderer.create(this.terrain));
    this._addGorgeControls();
    this._addLightingDebugLabel();
    this.scene.add(
      new TerrainGrid(this.assets).createHelper(
        this.terrain.width,
        this.terrain.height,
      ),
    );

    this.roverLayer = new RoverLayer({
      scene: this.scene,
      terrain: this.terrain,
      terrainRenderer: this.terrainRenderer,
      assets: this.assets,
    });
    this.hazards = new HazardDirector(this);
    this.environmentLayer = new EnvironmentLayer(this);
    this.terrainTooltip = new TerrainTooltip(this.container);
    this.roverTooltip = new RoverTooltip(this.container);

    const pointer = new THREE.Vector2();
    const raycaster = new THREE.Raycaster();
    this.renderer.domElement.addEventListener("pointermove", (event) => {
      const bounds = this.renderer.domElement.getBoundingClientRect();
      pointer.x = ((event.clientX - bounds.left) / bounds.width) * 2 - 1;
      pointer.y = -((event.clientY - bounds.top) / bounds.height) * 2 + 1;
      raycaster.setFromCamera(pointer, this.camera);

      const roverId = this.roverLayer.pick(raycaster);
      if (roverId !== null) {
        const data = this.roverLayer.getRoverData(roverId);
        this.terrainTooltip.hide();
        this.roverTooltip.show(data, event.clientX, event.clientY);
        return;
      }
      this.roverTooltip.hide();

      const hit = raycaster.intersectObjects(
        this.terrainRenderer.cubes,
        false,
      )[0];
      if (hit?.object.userData.terrain) {
        this.terrainTooltip.show(
          hit.object.userData.terrain.type,
          event.clientX,
          event.clientY,
        );
      } else {
        this.terrainTooltip.hide();
      }
    });
    this.renderer.domElement.addEventListener("pointerleave", () => {
      this.terrainTooltip.hide();
      this.roverTooltip.hide();
    });
    window.addEventListener("resize", () => this.resize());

    this.renderer.setAnimationLoop(() => {
      const delta = Math.min(this.clock.getDelta(), 0.1);
      this.roverLayer.update(delta);
      this.hazards?.update(delta);
      this.environmentLayer?.update(delta);
      if (this.followObject) {
        const followed = this.followObject.getWorldPosition(new THREE.Vector3());
        this.focusTarget = followed.clone();
        if (this.followOffset && !this.userOrbiting) {
          this.focusCamera = followed.clone().add(this.followOffset);
        }
      } else if (this.followRoverId !== null) {
        const followed = this.roverLayer.focusPosition(this.followRoverId);
        if (followed) {
          this.focusTarget = followed.clone();
          if (this.followOffset && !this.userOrbiting) {
            this.focusCamera = followed.clone().add(this.followOffset);
          }
        }
      }
      if (this.focusTarget) {
        this.controls.target.lerp(
          this.focusTarget,
          1 - Math.exp(-delta * 4.0),
        );
        if (
          this.followRoverId === null
          && !this.followObject
          && this.controls.target.distanceTo(this.focusTarget) < 0.02
        ) {
          this.controls.target.copy(this.focusTarget);
          this.focusTarget = null;
        }
      }
      if (this.focusCamera) {
        this.camera.position.lerp(
          this.focusCamera,
          1 - Math.exp(-delta * 3.0),
        );
        if (
          this.followRoverId === null
          && !this.followObject
          && this.camera.position.distanceTo(this.focusCamera) < 0.05
        ) {
          this.camera.position.copy(this.focusCamera);
          this.focusCamera = null;
        }
      }
      this.controls.update();
      this.shakeAmount = Math.max(0, this.shakeAmount - delta * 0.6);
      this._shakeOffset.set(
        (Math.random() - 0.5) * this.shakeAmount,
        (Math.random() - 0.5) * this.shakeAmount,
        (Math.random() - 0.5) * this.shakeAmount,
      );
      this.camera.position.add(this._shakeOffset);
      this.renderer.render(this.scene, this.camera);
      this.camera.position.sub(this._shakeOffset);
    });
  }

  /**
   * Focus the orbit target on a rover without changing user zoom.
   *
   * @param {number} roverId Rover identifier.
   */
  focusRover(roverId) {
    const position = this.roverLayer?.focusPosition(roverId);
    if (!position) {
      return;
    }
    this.followRoverId = roverId;
    this.followObject = null;
    this.userOrbiting = false;
    const offset = this.camera.position
      .clone()
      .sub(this.controls.target)
      .normalize()
      .multiplyScalar(9.0);
    offset.y = Math.max(3.0, offset.y);
    this.followOffset = offset;
    this.focusTarget = position.clone();
    this.focusCamera = position.clone().add(offset);
  }

  /**
   * Return to the overview of the whole terrain.
   */
  resetView() {
    this.followRoverId = null;
    this.followObject = null;
    this.followOffset = null;
    this.focusTarget = new THREE.Vector3(0, 0, 0);
    this.focusCamera = this.initialCameraPosition.clone();
  }

  _addGorgeControls() {
    if (!Array.isArray(this.terrain.gorge_role)) {
      return;
    }
    const panel = document.createElement("div");
    panel.className = "gorge-controls";
    panel.innerHTML = `
      <label><input type="checkbox" id="gorge-overlay"> Gorges</label>
      <label>Vertical exaggeration
        <input type="range" id="gorge-exaggeration" min="1" max="3" step="0.1" value="1">
        <span id="gorge-exaggeration-value">1x</span>
      </label>
    `;
    document.body.appendChild(panel);
    const overlay = panel.querySelector("#gorge-overlay");
    const slider = panel.querySelector("#gorge-exaggeration");
    const value = panel.querySelector("#gorge-exaggeration-value");
    overlay.addEventListener("change", () => {
      this.gorgeOverlay = overlay.checked;
      this.terrainRenderer.setGorgeOverlay(this.gorgeOverlay);
    });
    slider.addEventListener("input", () => {
      this.exaggeration = Number(slider.value);
      value.textContent = `${this.exaggeration.toFixed(1)}x`;
      this.terrainRenderer.setExaggeration(this.exaggeration);
      this.roverLayer?.refreshSurfacePositions();
    });
  }

  _addLightingDebugLabel() {
    if (!this.lightDebugMode) {
      return;
    }
    const label = document.createElement("div");
    label.className = "light-debug-label";
    label.textContent =
      `Lighting debug: ${this.lightDebugMode}; relief K=${this.reliefSettings.boostFactor.toFixed(2)}`;
    this.container.appendChild(label);
  }

  _fitGorgeCamera() {
    if (!Array.isArray(this.terrain.gorge_role)) {
      return;
    }
    const metresPerUnit = Number(this.terrain.view_metres_per_unit) || 20;
    const maxHeight = this.displayHeightMaxM
      / metresPerUnit
      * this.exaggeration;
    const targetY = maxHeight / 2;
    const radius = Math.hypot(
      this.terrain.width / 2,
      this.terrain.height / 2,
      maxHeight / 2,
    );
    const distance = radius / Math.sin(THREE.MathUtils.degToRad(this.camera.fov / 2)) * 1.15;
    const direction = new THREE.Vector3(1, 1, 1).normalize();
    this.camera.position
      .set(0, targetY, 0)
      .addScaledVector(direction, distance);
    this.camera.near = Math.max(0.01, distance / 10000);
    this.camera.far = Math.max(1000, distance * 4 + maxHeight);
    this.camera.updateProjectionMatrix();
    this.controls.target.set(0, targetY, 0);
    this.controls.maxDistance = Math.max(
      Math.max(this.terrain.width, this.terrain.height) * 3,
      distance * 3,
    );
    this.initialCameraPosition = this.camera.position.clone();
  }

  /**
   * Follows an arbitrary scene object (used by hazard scenarios).
   *
   * @param {THREE.Object3D} object Object to follow.
   * @param {THREE.Vector3} [offset] Camera offset from the object.
   */
  followSceneObject(object, offset = new THREE.Vector3(5.5, 4.2, 6.5)) {
    this.followRoverId = null;
    this.followObject = object;
    this.userOrbiting = false;
    this.followOffset = offset.clone();
  }

  /**
   * Moves the camera to look at a fixed point.
   *
   * @param {THREE.Vector3} point Look-at point.
   * @param {THREE.Vector3} [offset] Camera offset from the point.
   */
  lookAtPoint(point, offset = new THREE.Vector3(8, 9, 11)) {
    this.followRoverId = null;
    this.followObject = null;
    this.followOffset = null;
    this.focusTarget = point.clone();
    this.focusCamera = point.clone().add(offset);
  }

  /**
   * Shakes the camera; the shake decays over time.
   *
   * @param {number} amount Shake amplitude in world units.
   */
  shake(amount) {
    this.shakeAmount = Math.min(0.6, Math.max(this.shakeAmount, amount));
  }

  /**
   * Updates camera and renderer dimensions after a window resize.
   */
  resize() {
    this.camera.aspect = this.container.clientWidth / this.container.clientHeight;
    this.camera.updateProjectionMatrix();
    this.renderer.setSize(
      this.container.clientWidth,
      this.container.clientHeight,
    );
  }
}
