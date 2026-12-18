/**
 * Dynamic canvas-rendered digital eye expression & blink system for the curved visor.
 * Supports 10 distinct expressions, natural blinking, and smooth gaze tracking.
 */

import * as THREE from '../vendor/three.module.min.js';

export const EXPRESSIONS = Object.freeze([
  'neutral',
  'happy',
  'excited',
  'curious',
  'thinking',
  'confused',
  'sleepy',
  'sleeping',
  'surprised',
  'blinking',
]);

export class EyeExpressionDisplay {
  constructor(themeMode = 'dark') {
    this.themeMode = themeMode === 'light' ? 'light' : 'dark';
    this.currentExpression = 'neutral';
    this.targetGazeX = 0;
    this.targetGazeY = 0;
    this.gazeX = 0;
    this.gazeY = 0;
    this.blinkPhase = 0; // 0 = open, 1 = closed
    this.isBlinking = false;
    this.nextBlinkTimer = 3.2;
    this.doubleBlinkQueued = false;
    this.blinkElapsed = 0;
    this.pulseClock = 0;
    this._lastDrawSignature = '';

    this.canvas = document.createElement('canvas');
    this.canvas.width = 256;
    this.canvas.height = 128;
    this.ctx = this.canvas.getContext('2d');

    this.texture = new THREE.CanvasTexture(this.canvas);
    this.texture.colorSpace = THREE.SRGBColorSpace;
    this.texture.minFilter = THREE.LinearFilter;
    this.texture.magFilter = THREE.LinearFilter;

    // Cylindrical curved strip hugging the curved black FaceVisor mesh
    const arcGeo = new THREE.CylinderGeometry(
      0.292,
      0.292,
      0.19,
      24,
      1,
      true,
      -0.82,
      1.64
    );
    const mat = new THREE.MeshBasicMaterial({
      map: this.texture,
      transparent: true,
      depthWrite: false,
      opacity: 0.98,
    });

    this.mesh = new THREE.Mesh(arcGeo, mat);
    this.mesh.name = 'VisorEyeDisplay';
    // Visor center in HeadPivot local coordinates is (0, 0.29, 0.095)
    this.mesh.position.set(0, 0.29, 0.098);
    this.draw(true);
  }

  setTheme(themeMode) {
    this.themeMode = themeMode === 'light' ? 'light' : 'dark';
    this.draw(true);
  }

  setExpression(expr) {
    const valid = EXPRESSIONS.includes(expr) ? expr : 'neutral';
    if (this.currentExpression !== valid) {
      this.currentExpression = valid;
      this.draw(true);
    }
  }

  setGaze(gx, gy) {
    this.targetGazeX = Math.max(-1, Math.min(1, gx));
    this.targetGazeY = Math.max(-1, Math.min(1, gy));
  }

  triggerBlink(allowDouble = true) {
    if (this.currentExpression === 'sleeping') return;
    this.isBlinking = true;
    this.blinkElapsed = 0;
    this.doubleBlinkQueued = allowDouble && Math.random() < 0.22;
  }

  update(dt, { isPaused = false, reducedMotion = false } = {}) {
    const safeDt = Math.min(0.05, Math.max(0, dt));
    this.pulseClock += safeDt;

    // Smooth eye gaze interpolation
    const followRate = Math.min(1, safeDt * 12);
    this.gazeX += (this.targetGazeX - this.gazeX) * followRate;
    this.gazeY += (this.targetGazeY - this.gazeY) * followRate;

    if (!isPaused && !reducedMotion && this.currentExpression !== 'sleeping') {
      if (this.isBlinking) {
        this.blinkElapsed += safeDt;
        const duration = 0.16;
        const t = Math.min(1, this.blinkElapsed / duration);
        this.blinkPhase = Math.sin(t * Math.PI);
        if (this.blinkElapsed >= duration) {
          this.isBlinking = false;
          this.blinkPhase = 0;
          if (this.doubleBlinkQueued) {
            this.doubleBlinkQueued = false;
            this.nextBlinkTimer = 0.12;
          } else {
            this.nextBlinkTimer = 3.0 + Math.random() * 4.0;
          }
        }
      } else {
        this.nextBlinkTimer -= safeDt;
        if (this.nextBlinkTimer <= 0) {
          this.triggerBlink(true);
        }
      }
    } else {
      this.blinkPhase = this.currentExpression === 'blinking' ? 1 : 0;
    }

    this.draw(false);
  }

  draw(force = false) {
    const expr = this.isBlinking ? 'blinking' : this.currentExpression;
    const gxRounded = Math.round(this.gazeX * 14);
    const gyRounded = Math.round(this.gazeY * 10);
    const blinkBucket = Math.round(this.blinkPhase * 8);
    const animStep = expr === 'thinking' || expr === 'sleeping' ? Math.floor(this.pulseClock * 5) : 0;
    const sig = `${this.themeMode}:${expr}:${gxRounded}:${gyRounded}:${blinkBucket}:${animStep}`;

    if (!force && sig === this._lastDrawSignature) return;
    this._lastDrawSignature = sig;

    const ctx = this.ctx;
    const w = this.canvas.width;
    const h = this.canvas.height;
    ctx.clearRect(0, 0, w, h);

    // Subtle dark visor inner ambience
    const primaryCyan = expr === 'sleepy' || expr === 'sleeping' ? '#67E8F9' : '#22D3EE';
    const accentIndigo = '#818CF8';
    const glowColor = expr === 'excited' || expr === 'happy' ? '#38BDF8' : primaryCyan;

    const centerY = h * 0.50 + this.gazeY * 7;
    const leftX = w * 0.34 + this.gazeX * 12;
    const rightX = w * 0.66 + this.gazeX * 12;

    ctx.save();
    ctx.shadowColor = glowColor;
    ctx.shadowBlur = expr === 'sleeping' ? 6 : 12;
    ctx.strokeStyle = glowColor;
    ctx.fillStyle = glowColor;
    ctx.lineCap = 'round';
    ctx.lineJoin = 'round';

    if (expr === 'blinking' || this.blinkPhase > 0.72) {
      this._drawClosedLine(ctx, leftX, centerY, 22, accentIndigo);
      this._drawClosedLine(ctx, rightX, centerY, 22, accentIndigo);
    } else if (expr === 'happy' || expr === 'excited') {
      const lift = expr === 'excited' ? 14 : 11;
      ctx.lineWidth = 7.5;
      for (const ex of [leftX, rightX]) {
        ctx.beginPath();
        ctx.arc(ex, centerY + 6, 17, Math.PI * 1.15, Math.PI * 1.85);
        ctx.stroke();
      }
      if (expr === 'excited') {
        // Subtle twin cyan/indigo cheek shimmer dots inside the visor
        ctx.fillStyle = accentIndigo;
        ctx.beginPath();
        ctx.arc(leftX - 24, centerY + lift, 3.2, 0, Math.PI * 2);
        ctx.arc(rightX + 24, centerY + lift, 3.2, 0, Math.PI * 2);
        ctx.fill();
      }
    } else if (expr === 'curious') {
      this._drawCapsuleEye(ctx, leftX, centerY, 22, 30, this.blinkPhase);
      this._drawCapsuleEye(ctx, rightX, centerY - 4, 26, 36, this.blinkPhase);
      // Slight raised eyebrow arc above right eye
      ctx.lineWidth = 4.5;
      ctx.beginPath();
      ctx.arc(rightX, centerY - 12, 16, Math.PI * 1.15, Math.PI * 1.80);
      ctx.stroke();
    } else if (expr === 'thinking') {
      // Focused narrow visor eyes + animated cyan analysis dots in middle/side
      this._drawCapsuleEye(ctx, leftX, centerY - 4, 22, 18, 0.25);
      this._drawCapsuleEye(ctx, rightX, centerY - 4, 22, 18, 0.25);
      const activeIdx = Math.floor(this.pulseClock * 3.5) % 3;
      for (let i = 0; i < 3; i += 1) {
        ctx.fillStyle = i === activeIdx ? '#A5B4FC' : '#38BDF8';
        ctx.globalAlpha = i === activeIdx ? 1.0 : 0.42;
        ctx.beginPath();
        ctx.arc(w * 0.5 + (i - 1) * 14, h * 0.78, i === activeIdx ? 4.4 : 3.2, 0, Math.PI * 2);
        ctx.fill();
      }
      ctx.globalAlpha = 1.0;
    } else if (expr === 'confused') {
      this._drawCapsuleEye(ctx, leftX, centerY + 3, 21, 19, 0.2);
      this._drawCapsuleEye(ctx, rightX, centerY - 3, 23, 30, 0.0);
      ctx.lineWidth = 4.5;
      ctx.strokeStyle = accentIndigo;
      ctx.beginPath();
      ctx.moveTo(leftX - 13, centerY - 15);
      ctx.lineTo(leftX + 13, centerY - 9);
      ctx.stroke();
    } else if (expr === 'sleepy') {
      this._drawHalfLidEye(ctx, leftX, centerY, 24, 26, 0.52);
      this._drawHalfLidEye(ctx, rightX, centerY, 24, 26, 0.52);
    } else if (expr === 'sleeping') {
      ctx.lineWidth = 6.5;
      ctx.strokeStyle = accentIndigo;
      for (const ex of [leftX, rightX]) {
        ctx.beginPath();
        ctx.arc(ex, centerY - 4, 15, Math.PI * 0.15, Math.PI * 0.85);
        ctx.stroke();
      }
      // Gentle pulsing tiny sleep indicator dot inside top-right corner of visor
      const pulse = 0.35 + 0.45 * (0.5 + 0.5 * Math.sin(this.pulseClock * 2.2));
      ctx.fillStyle = `rgba(129, 140, 248, ${pulse.toFixed(2)})`;
      ctx.beginPath();
      ctx.arc(w * 0.84, h * 0.25, 4.0, 0, Math.PI * 2);
      ctx.fill();
    } else if (expr === 'surprised') {
      for (const ex of [leftX, rightX]) {
        ctx.fillStyle = glowColor;
        ctx.beginPath();
        ctx.ellipse(ex, centerY, 15, 19, 0, 0, Math.PI * 2);
        ctx.fill();
        ctx.fillStyle = '#0F172A';
        ctx.beginPath();
        ctx.arc(ex + this.gazeX * 2, centerY + this.gazeY * 2, 5.2, 0, Math.PI * 2);
        ctx.fill();
      }
    } else {
      // 'neutral': sleek modern rounded capsule digital eyes with subtle inner highlight
      this._drawCapsuleEye(ctx, leftX, centerY, 24, 32, this.blinkPhase);
      this._drawCapsuleEye(ctx, rightX, centerY, 24, 32, this.blinkPhase);
    }

    ctx.restore();
    this.texture.needsUpdate = true;
  }

  _drawCapsuleEye(ctx, cx, cy, ew, eh, blinkPhase = 0) {
    const scaleY = Math.max(0.14, 1.0 - blinkPhase * 0.86);
    const h = eh * scaleY;
    const r = Math.min(ew * 0.5, h * 0.5);
    const x = cx - ew * 0.5;
    const y = cy - h * 0.5;

    ctx.beginPath();
    ctx.roundRect(x, y, ew, h, r);
    ctx.fill();

    // Subtle crisp bright catchlight inside upper right of eye
    if (scaleY > 0.55) {
      ctx.fillStyle = 'rgba(248, 250, 252, 0.82)';
      ctx.beginPath();
      ctx.arc(cx + ew * 0.16, cy - h * 0.22, 3.0, 0, Math.PI * 2);
      ctx.fill();
      ctx.fillStyle = '#22D3EE';
    }
  }

  _drawHalfLidEye(ctx, cx, cy, ew, eh, lidRatio) {
    const h = eh * (1 - lidRatio);
    const r = Math.min(ew * 0.5, h * 0.5);
    ctx.beginPath();
    ctx.roundRect(cx - ew * 0.5, cy - h * 0.5 + 4, ew, h, r);
    ctx.fill();
  }

  _drawClosedLine(ctx, cx, cy, width, color) {
    ctx.save();
    ctx.strokeStyle = color;
    ctx.lineWidth = 6;
    ctx.beginPath();
    ctx.moveTo(cx - width * 0.5, cy);
    ctx.lineTo(cx + width * 0.5, cy);
    ctx.stroke();
    ctx.restore();
  }

  dispose() {
    this.mesh.geometry?.dispose();
    this.mesh.material?.dispose();
    this.texture?.dispose();
  }
}
