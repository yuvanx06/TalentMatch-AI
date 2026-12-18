/**
 * Transparent WebGL Three.js renderer with studio lighting tailored for Dark/Light contrast,
 * capped DPR (<=1.75), 30 FPS render limiter, visibility/IntersectionObserver auto-pause,
 * WebGL fallback handling, and complete GPU resource disposal.
 */

import * as THREE from '../vendor/three.module.min.js';
import { loadRobotModel } from './robotModel.js';
import { computeSafeRoamBounds } from './locomotionMath.js';
import { RobotAnimationController } from './animationController.js';
import { RobotBehaviorController } from './behaviorController.js';

export function isWebGLAvailable() {
  try {
    const canvas = document.createElement('canvas');
    return Boolean(
      window.WebGLRenderingContext &&
        (canvas.getContext('webgl2', { alpha: true }) ||
          canvas.getContext('webgl', { alpha: true }) ||
          canvas.getContext('experimental-webgl', { alpha: true }))
    );
  } catch {
    return false;
  }
}

export class RobotCompanionStage {
  constructor(container, { glbUrl, themeMode = 'dark', reducedMotion = false, onFallback } = {}) {
    this.container = container;
    this.glbUrl = glbUrl;
    this.themeMode = themeMode === 'light' ? 'light' : 'dark';
    this.reducedMotion = Boolean(reducedMotion);
    this.onFallback = onFallback;

    this.disposed = false;
    this.rafId = null;
    this.lastFrameMs = 0;
    this.minFrameIntervalMs = 1000 / 30; // 30 FPS cap for low CPU/GPU overhead
    this.isIntersecting = true;
    this.isTabVisible = document.visibilityState !== 'hidden';
    this.contextLost = false;

    this.scene = new THREE.Scene();
    this.camera = new THREE.PerspectiveCamera(28, 3.6, 0.1, 30);
    this.camera.position.set(0, 0.76, 3.42);
    this.camera.lookAt(0, 0.75, 0);

    this.renderer = null;
    this.lights = {};
    this.modelBundle = null;
    this.animController = null;
    this.behavior = null;
    this.resizeObserver = null;
    this.intersectionObserver = null;
  }

  async init() {
    if (!isWebGLAvailable()) {
      this._triggerFallback('webgl-unavailable');
      return false;
    }

    try {
      this.renderer = new THREE.WebGLRenderer({
        alpha: true,
        antialias: true,
        powerPreference: 'low-power',
      });
    } catch (err) {
      this._triggerFallback(`webgl-init-error: ${err?.message || err}`);
      return false;
    }

    this.renderer.setClearColor(0x000000, 0);
    this.renderer.outputColorSpace = THREE.SRGBColorSpace;
    this.renderer.toneMapping = THREE.ACESFilmicToneMapping;
    this.renderer.toneMappingExposure = 1.08;
    this.renderer.setPixelRatio(Math.min(1.75, window.devicePixelRatio || 1));

    const canvas = this.renderer.domElement;
    canvas.className = 'tm-robot-canvas';
    canvas.setAttribute('aria-hidden', 'true');
    this.container.appendChild(canvas);

    this._setupLighting();
    this._bindEvents(canvas);

    this.modelBundle = await loadRobotModel(this.glbUrl, this.themeMode);
    if (this.disposed) {
      this.modelBundle.dispose();
      return false;
    }

    this.scene.add(this.modelBundle.root);
    this.animController = new RobotAnimationController(this.modelBundle);
    this.behavior = new RobotBehaviorController(this.animController);

    this.handleResize();
    this.applyTheme(this.themeMode);
    this.setReducedMotion(this.reducedMotion);

    // Paint one crisp frame immediately (vital for reduced motion & fast paint)
    this.behavior.update(0.016);
    this.renderer.render(this.scene, this.camera);

    this._startLoop();
    return true;
  }

  _setupLighting() {
    const hemi = new THREE.HemisphereLight(0xf8fafc, 0x334155, 1.35);
    const key = new THREE.DirectionalLight(0xffffff, 1.85);
    key.position.set(2.4, 4.2, 3.6);
    const fill = new THREE.DirectionalLight(0xc7d2fe, 0.78);
    fill.position.set(-2.8, 1.8, 2.2);
    const rim = new THREE.DirectionalLight(0x38bdf8, 0.65);
    rim.position.set(0.2, 2.4, -3.2);

    this.scene.add(hemi, key, fill, rim);
    this.lights = { hemi, key, fill, rim };
  }

  applyTheme(themeMode) {
    this.themeMode = themeMode === 'light' ? 'light' : 'dark';
    const isLight = this.themeMode === 'light';

    // Subtle crisp edge separation on white ceramic shell across both dark (#0F172A) and light (#FFFFFF/#F1F5F9) sidebars
    if (this.lights.hemi) {
      this.lights.hemi.intensity = isLight ? 0.92 : 1.40;
      this.lights.hemi.groundColor.setHex(isLight ? 0x334155 : 0x1e293b);
    }
    if (this.lights.key) {
      this.lights.key.intensity = isLight ? 1.55 : 1.90;
    }
    if (this.lights.fill) {
      this.lights.fill.intensity = isLight ? 0.58 : 0.85;
    }
    if (this.lights.rim) {
      // Soft indigo/cyan rim light crisply silhouettes white edges against light theme
      this.lights.rim.color.setHex(isLight ? 0x4338ca : 0x22d3ee);
      this.lights.rim.intensity = isLight ? 1.25 : 0.65;
    }

    if (this.modelBundle?.eyeDisplay) {
      this.modelBundle.eyeDisplay.setTheme(this.themeMode);
    }
    if (this.renderer && this.scene && this.camera) {
      this.renderer.render(this.scene, this.camera);
    }
  }

  setReducedMotion(flag) {
    this.reducedMotion = Boolean(flag);
    this.behavior?.setReducedMotion(this.reducedMotion);
    if (this.reducedMotion && this.renderer) {
      this.behavior?.update(0.016);
      this.renderer.render(this.scene, this.camera);
    }
  }

  handleAppEvent(payload) {
    this.behavior?.handleAppEvent(payload);
  }

  handleResize() {
    if (!this.renderer || !this.container) return;
    const width = Math.max(120, this.container.clientWidth || 256);
    const height = Math.max(40, this.container.clientHeight || 68);
    this.camera.aspect = width / height;
    this.camera.updateProjectionMatrix();
    this.renderer.setSize(width, height, false);

    if (this.animController && this.modelBundle) {
      const bounds = computeSafeRoamBounds({
        fovDeg: this.camera.fov,
        aspect: this.camera.aspect,
        cameraZ: this.camera.position.z,
        robotHalfWidth: this.modelBundle.bounds.halfWidth,
      });
      this.animController.setBounds(bounds);
    }
  }

  _bindEvents(canvas) {
    this._onVisibility = () => {
      this.isTabVisible = document.visibilityState !== 'hidden';
      this.behavior?.setPageVisible(this.isTabVisible && this.isIntersecting && !this.contextLost);
    };
    document.addEventListener('visibilitychange', this._onVisibility);

    this._onPointerMove = (evt) => {
      const rect = canvas.getBoundingClientRect();
      if (!rect.width || !rect.height) return;
      const nx = ((evt.clientX - rect.left) / rect.width) * 2 - 1;
      const ny = ((evt.clientY - rect.top) / rect.height) * 2 - 1;
      this.behavior?.onPointerMove(nx, ny);
    };
    this._onPointerLeave = () => {
      this.behavior?.onPointerLeave();
    };
    this._onClick = () => {
      this.behavior?.onClick(Date.now());
    };
    this._onKeyDown = (evt) => {
      if (evt.key === 'Enter' || evt.key === ' ') {
        evt.preventDefault();
        this.behavior?.onClick(Date.now());
      }
    };

    this.container.addEventListener('pointermove', this._onPointerMove, { passive: true });
    this.container.addEventListener('pointerleave', this._onPointerLeave, { passive: true });
    this.container.addEventListener('click', this._onClick);
    this.container.addEventListener('keydown', this._onKeyDown);

    this._onContextLost = (evt) => {
      evt.preventDefault();
      this.contextLost = true;
      this.behavior?.setPageVisible(false);
    };
    this._onContextRestored = () => {
      this.contextLost = false;
      this.behavior?.setPageVisible(this.isTabVisible && this.isIntersecting);
    };
    canvas.addEventListener('webglcontextlost', this._onContextLost);
    canvas.addEventListener('webglcontextrestored', this._onContextRestored);

    if (typeof ResizeObserver !== 'undefined') {
      this.resizeObserver = new ResizeObserver(() => this.handleResize());
      this.resizeObserver.observe(this.container);
    }
    if (typeof IntersectionObserver !== 'undefined') {
      this.intersectionObserver = new IntersectionObserver(
        (entries) => {
          this.isIntersecting = entries.some((e) => e.isIntersecting);
          this.behavior?.setPageVisible(this.isTabVisible && this.isIntersecting && !this.contextLost);
        },
        { threshold: 0.05 }
      );
      this.intersectionObserver.observe(this.container);
    }
  }

  _startLoop() {
    this.lastFrameMs = performance.now();
    const tick = (nowMs) => {
      if (this.disposed) return;
      this.rafId = window.requestAnimationFrame(tick);

      if (!this.isTabVisible || !this.isIntersecting || this.contextLost) return;
      const elapsed = nowMs - this.lastFrameMs;
      if (elapsed < this.minFrameIntervalMs) return;

      this.lastFrameMs = nowMs - (elapsed % this.minFrameIntervalMs);
      const dt = Math.min(0.05, elapsed / 1000);

      if (!this.reducedMotion) {
        this.behavior.update(dt);
      }
      this.renderer.render(this.scene, this.camera);
    };
    this.rafId = window.requestAnimationFrame(tick);
  }

  _triggerFallback(reason) {
    if (typeof this.onFallback === 'function') {
      this.onFallback(reason);
    }
  }

  getTelemetry() {
    return {
      source: this.modelBundle?.source || 'none',
      hasAllRequiredJoints: Boolean(this.modelBundle?.hasAllRequiredJoints),
      themeMode: this.themeMode,
      reducedMotion: this.reducedMotion,
      paused: Boolean(this.reducedMotion || !this.isTabVisible || !this.isIntersecting || this.contextLost),
      drawCalls: this.renderer?.info?.render?.calls ?? 0,
      triangles: this.renderer?.info?.render?.triangles ?? 0,
      ...(this.animController ? this.animController.getSnapshot() : {}),
    };
  }

  dispose() {
    this.disposed = true;
    if (this.rafId !== null) {
      window.cancelAnimationFrame(this.rafId);
      this.rafId = null;
    }
    document.removeEventListener('visibilitychange', this._onVisibility);
    this.container?.removeEventListener('pointermove', this._onPointerMove);
    this.container?.removeEventListener('pointerleave', this._onPointerLeave);
    this.container?.removeEventListener('click', this._onClick);
    this.container?.removeEventListener('keydown', this._onKeyDown);

    const canvas = this.renderer?.domElement;
    if (canvas) {
      canvas.removeEventListener('webglcontextlost', this._onContextLost);
      canvas.removeEventListener('webglcontextrestored', this._onContextRestored);
    }

    this.resizeObserver?.disconnect();
    this.intersectionObserver?.disconnect();
    this.modelBundle?.dispose();
    this.renderer?.dispose();
    if (canvas && canvas.parentNode) {
      canvas.parentNode.removeChild(canvas);
    }
  }
}
