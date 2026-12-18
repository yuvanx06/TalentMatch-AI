/**
 * 21-state articulated Animation State Machine for the TalentMatch AI 3D companion.
 * Combines GLTF AnimationMixer playback ('BootGreet') with smooth procedural joint kinematics,
 * bounded wheel rolling locomotion, 3D yaw turns, jumps, dances, sleep poses, and cursor tracking.
 */

import * as THREE from '../vendor/three.module.min.js';
import {
  WHEEL_RADIUS,
  clampX,
  computeWheelSpinDelta,
  shortestAngleDelta,
  stepHorizontalLocomotion,
} from './locomotionMath.js';

export const ANIMATION_STATES = Object.freeze([
  'BOOT',
  'GREETING',
  'IDLE',
  'ROAM_LEFT',
  'ROAM_RIGHT',
  'TURN_LEFT',
  'TURN_RIGHT',
  'LOOK_AROUND',
  'CURIOUS',
  'WAVE',
  'JUMP',
  'DANCE',
  'SPIN',
  'THINKING',
  'CELEBRATE',
  'CONFUSED',
  'SLEEP',
  'WAKE_UP',
  'POINTER_REACTION',
  'CLICK_REACTION',
  'PAUSED',
]);

function damp(current, target, lambda, dt) {
  return THREE.MathUtils.lerp(current, target, 1 - Math.exp(-lambda * Math.min(0.05, dt)));
}

export class RobotAnimationController {
  constructor(modelBundle) {
    this.model = modelBundle;
    this.parts = modelBundle.parts;
    this.eyeDisplay = modelBundle.eyeDisplay;

    this.state = 'BOOT';
    this.stateElapsed = 0;
    this.totalTime = 0;
    this.duration = 0.9;

    // Position & orientation inside viewport bounds
    this.bounds = { visibleHalfWidth: 1.5, safeHalfSpan: 0.9, minX: -0.9, maxX: 0.9 };
    this.posX = 0;
    this.velocityX = 0;
    this.targetX = 0;
    this.bodyYaw = 0; // 0 = facing viewer (+Z), +PI/2 = facing right (+X), -PI/2 = facing left (-X)
    this.targetBodyYaw = 0;
    this.extraSpinYaw = 0;

    // Cursor look target normalized in [-1, 1]
    this.pointerX = 0;
    this.pointerY = 0;
    this.pointerActive = false;

    // AnimationMixer for GLB BootGreet clip
    this.mixer = null;
    this.bootClipAction = null;
    if (modelBundle.animations && modelBundle.animations.length > 0) {
      this.mixer = new THREE.AnimationMixer(modelBundle.root);
      const clip =
        THREE.AnimationClip.findByName(modelBundle.animations, 'BootGreet') ||
        modelBundle.animations[0];
      if (clip) {
        this.bootClipAction = this.mixer.clipAction(clip);
        this.bootClipAction.setLoop(THREE.LoopOnce, 1);
        this.bootClipAction.clampWhenFinished = false;
      }
    }

    // Smooth joint targets
    this.pose = {
      bodyY: 0.25,
      bodyPitch: 0,
      bodyRoll: 0,
      headYaw: 0,
      headPitch: 0,
      headRoll: 0,
      lShoulderX: 0.08,
      lShoulderZ: -0.10,
      lElbowX: -0.20,
      rShoulderX: 0.08,
      rShoulderZ: 0.10,
      rElbowX: -0.20,
      squashY: 1.0,
      squashXZ: 1.0,
    };
  }

  setBounds(bounds) {
    this.bounds = bounds;
    this.posX = clampX(this.posX, bounds);
    this.targetX = clampX(this.targetX, bounds);
  }

  setPointer(nx, ny, active) {
    this.pointerX = Math.max(-1, Math.min(1, nx));
    this.pointerY = Math.max(-1, Math.min(1, ny));
    this.pointerActive = Boolean(active);
  }

  setState(nextState, options = {}) {
    if (!ANIMATION_STATES.includes(nextState)) return false;

    // Stop mixer override cleanly when leaving GREETING
    if (this.state === 'GREETING' && nextState !== 'GREETING' && this.bootClipAction) {
      this.bootClipAction.stop();
    }

    this.state = nextState;
    this.stateElapsed = 0;
    this.duration = options.duration ?? this._defaultDurationFor(nextState);
    this.extraSpinYaw = 0;

    if (typeof options.targetX === 'number') {
      this.targetX = clampX(options.targetX, this.bounds);
    }

    if (nextState === 'ROAM_LEFT') {
      this.targetBodyYaw = -Math.PI * 0.44;
    } else if (nextState === 'ROAM_RIGHT') {
      this.targetBodyYaw = Math.PI * 0.44;
    } else if (nextState === 'TURN_LEFT') {
      this.targetBodyYaw = -Math.PI * 0.46;
    } else if (nextState === 'TURN_RIGHT') {
      this.targetBodyYaw = Math.PI * 0.46;
    } else if (
      nextState === 'GREETING' ||
      nextState === 'WAVE' ||
      nextState === 'CELEBRATE' ||
      nextState === 'CLICK_REACTION' ||
      nextState === 'IDLE' ||
      nextState === 'THINKING' ||
      nextState === 'CONFUSED' ||
      nextState === 'SLEEP' ||
      nextState === 'WAKE_UP'
    ) {
      this.targetBodyYaw = options.keepYaw ? this.targetBodyYaw : 0;
    }

    if (nextState === 'GREETING' && this.bootClipAction) {
      this.bootClipAction.reset();
      this.bootClipAction.play();
    }

    this._syncExpressionForState(nextState);
    return true;
  }

  isFiniteStateDone() {
    if (this.state === 'ROAM_LEFT' || this.state === 'ROAM_RIGHT') {
      return Math.abs(this.targetX - this.posX) <= 0.03 || this.stateElapsed >= this.duration;
    }
    if (this.state === 'IDLE' || this.state === 'SLEEP' || this.state === 'PAUSED' || this.state === 'THINKING') {
      return false;
    }
    return this.stateElapsed >= this.duration;
  }

  _defaultDurationFor(state) {
    const map = {
      BOOT: 0.45,
      GREETING: 1.85,
      IDLE: 999,
      ROAM_LEFT: 4.5,
      ROAM_RIGHT: 4.5,
      TURN_LEFT: 0.9,
      TURN_RIGHT: 0.9,
      LOOK_AROUND: 2.4,
      CURIOUS: 1.8,
      WAVE: 2.1,
      JUMP: 1.05,
      DANCE: 2.8,
      SPIN: 1.35,
      THINKING: 999,
      CELEBRATE: 2.6,
      CONFUSED: 2.0,
      SLEEP: 999,
      WAKE_UP: 1.15,
      POINTER_REACTION: 0.9,
      CLICK_REACTION: 1.8,
      PAUSED: 999,
    };
    return map[state] ?? 1.8;
  }

  _syncExpressionForState(state) {
    const map = {
      BOOT: 'neutral',
      GREETING: 'happy',
      IDLE: 'neutral',
      ROAM_LEFT: 'neutral',
      ROAM_RIGHT: 'neutral',
      TURN_LEFT: 'curious',
      TURN_RIGHT: 'curious',
      LOOK_AROUND: 'curious',
      CURIOUS: 'curious',
      WAVE: 'happy',
      JUMP: 'excited',
      DANCE: 'excited',
      SPIN: 'surprised',
      THINKING: 'thinking',
      CELEBRATE: 'excited',
      CONFUSED: 'confused',
      SLEEP: 'sleeping',
      WAKE_UP: 'surprised',
      POINTER_REACTION: 'curious',
      CLICK_REACTION: 'happy',
      PAUSED: 'sleepy',
    };
    this.eyeDisplay.setExpression(map[state] || 'neutral');
  }

  update(dt, { reducedMotion = false } = {}) {
    const safeDt = Math.min(0.05, Math.max(0.001, dt));

    if (this.state === 'PAUSED' || reducedMotion) {
      this.eyeDisplay.update(safeDt, { isPaused: true, reducedMotion });
      this._applyPoseToScene(safeDt, 0, 0);
      return;
    }

    this.stateElapsed += safeDt;
    this.totalTime += safeDt;

    // 1. Horizontal locomotion & bounds safety
    let deltaX = 0;
    if (this.state === 'ROAM_LEFT' || this.state === 'ROAM_RIGHT') {
      const step = stepHorizontalLocomotion({
        x: this.posX,
        velocityX: this.velocityX,
        targetX: this.targetX,
        bounds: this.bounds,
        dt: safeDt,
        maxSpeed: 1.05,
        accel: 3.8,
      });
      this.posX = step.x;
      this.velocityX = step.velocityX;
      deltaX = step.deltaX;
    } else if (Math.abs(this.velocityX) > 0.01) {
      const step = stepHorizontalLocomotion({
        x: this.posX,
        velocityX: this.velocityX,
        targetX: this.posX,
        bounds: this.bounds,
        dt: safeDt,
        maxSpeed: 0,
        accel: 5.5,
      });
      this.posX = step.x;
      this.velocityX = step.velocityX;
      deltaX = step.deltaX;
    }

    // 2. Smooth 3D body orientation (yaw) + spin state
    const prevYaw = this.bodyYaw;
    const yawDiff = shortestAngleDelta(this.bodyYaw, this.targetBodyYaw);
    this.bodyYaw += yawDiff * Math.min(1, safeDt * 6.5);

    let activeYaw = this.bodyYaw;
    if (this.state === 'SPIN') {
      const p = Math.min(1, this.stateElapsed / this.duration);
      const eased = p < 0.5 ? 2 * p * p : 1 - Math.pow(-2 * p + 2, 2) / 2;
      this.extraSpinYaw = eased * Math.PI * 2;
      activeYaw = this.bodyYaw + this.extraSpinYaw;
    }
    const deltaYaw = this.bodyYaw - prevYaw;

    // 3. Wheel rolling physics proportional to actual horizontal distance & turning
    const { leftDelta, rightDelta } = computeWheelSpinDelta({
      deltaX,
      deltaYaw,
      bodyYaw: this.bodyYaw,
      wheelRadius: WHEEL_RADIUS,
    });

    // 4. Procedural kinematics targets per state
    this._computeStatePoseTargets(safeDt);

    // 5. Step eye expressions & blink timer + pointer gaze
    const gazeTargetX = this.pointerActive && this.state !== 'SLEEP' ? this.pointerX * 0.75 : this.pose.headYaw * 0.75;
    const gazeTargetY = this.pointerActive && this.state !== 'SLEEP' ? -this.pointerY * 0.60 : this.pose.headPitch * 0.55;
    this.eyeDisplay.setGaze(gazeTargetX, gazeTargetY);
    this.eyeDisplay.update(safeDt, { isPaused: false, reducedMotion: false });

    // 6. Apply animation mixer if playing BootGreet, otherwise smooth procedural joints
    if (this.state === 'GREETING' && this.mixer && this.bootClipAction) {
      this.mixer.update(safeDt);
    }
    this._applyPoseToScene(safeDt, leftDelta, rightDelta, activeYaw);
  }

  _computeStatePoseTargets() {
    const t = this.totalTime;
    const st = this.stateElapsed;
    const p = Math.min(1, st / Math.max(0.1, this.duration));
    const speedRatio = Math.min(1, Math.abs(this.velocityX) / 1.05);

    // Baseline neutral standing pose
    let bodyY = 0.25 + Math.sin(t * 2.4) * 0.012;
    let bodyPitch = 0;
    let bodyRoll = 0;
    let headYaw = this.pointerActive ? this.pointerX * 0.24 : 0;
    let headPitch = this.pointerActive ? -this.pointerY * 0.14 : 0;
    let headRoll = 0;
    let lShoulderX = 0.06 + Math.sin(t * 2.4) * 0.04;
    let lShoulderZ = -0.10;
    let lElbowX = -0.22;
    let rShoulderX = 0.06 - Math.sin(t * 2.4) * 0.04;
    let rShoulderZ = 0.10;
    let rElbowX = -0.22;
    let squashY = 1.0;
    let squashXZ = 1.0;

    switch (this.state) {
      case 'BOOT': {
        const rise = Math.min(1, st / 0.40);
        bodyY = 0.25 + (1 - rise) * -0.06;
        squashY = 0.88 + rise * 0.12;
        squashXZ = 1.08 - rise * 0.08;
        break;
      }
      case 'GREETING':
      case 'WAVE':
      case 'CLICK_REACTION': {
        bodyY = 0.25 + Math.abs(Math.sin(st * 5.2)) * 0.028;
        headRoll = 0.10 + Math.sin(st * 4.5) * 0.05;
        headPitch = -0.06;
        rShoulderX = -0.15;
        rShoulderZ = 2.25 + Math.sin(st * 10.5) * 0.34;
        rElbowX = -0.32 + Math.sin(st * 10.5) * 0.18;
        lShoulderZ = -0.16;
        break;
      }
      case 'ROAM_LEFT':
      case 'ROAM_RIGHT': {
        bodyPitch = 0.08 * speedRatio;
        bodyY = 0.25 + Math.abs(Math.sin(t * 7.0)) * 0.014 * speedRatio;
        headYaw = Math.sin(t * 2.5) * 0.12;
        lShoulderX = 0.24 * Math.sin(t * 6.5) * speedRatio;
        rShoulderX = -0.24 * Math.sin(t * 6.5) * speedRatio;
        break;
      }
      case 'TURN_LEFT':
      case 'TURN_RIGHT': {
        headYaw = this.state === 'TURN_LEFT' ? -0.18 : 0.18;
        bodyY = 0.25 + Math.sin(p * Math.PI) * 0.018;
        break;
      }
      case 'LOOK_AROUND': {
        headYaw = Math.sin(st * 2.6) * 0.52;
        headPitch = -0.06 + Math.cos(st * 2.0) * 0.08;
        headRoll = Math.sin(st * 2.6) * 0.09;
        break;
      }
      case 'CURIOUS':
      case 'POINTER_REACTION': {
        headRoll = 0.22;
        headPitch = -0.09;
        headYaw = this.pointerActive ? this.pointerX * 0.35 : 0.14;
        rShoulderZ = 0.28;
        rElbowX = -0.45;
        break;
      }
      case 'JUMP':
      case 'CELEBRATE': {
        const cycles = this.state === 'CELEBRATE' ? 2 : 1;
        const jp = (p * cycles) % 1;
        if (jp < 0.20) {
          // Anticipation squash
          const q = jp / 0.20;
          squashY = 1.0 - 0.10 * q;
          squashXZ = 1.0 + 0.07 * q;
          bodyY = 0.25 - 0.03 * q;
        } else if (jp < 0.78) {
          // Airborne parabola
          const air = (jp - 0.20) / 0.58;
          const arc = Math.sin(air * Math.PI);
          bodyY = 0.25 + arc * 0.24;
          squashY = 1.0 + arc * 0.07;
          squashXZ = 1.0 - arc * 0.04;
          lShoulderZ = -0.30 - arc * 1.95;
          rShoulderZ = 0.30 + arc * 1.95;
        } else {
          // Soft landing cushion
          const land = (jp - 0.78) / 0.22;
          const bounce = Math.sin(land * Math.PI);
          squashY = 1.0 - 0.09 * bounce;
          squashXZ = 1.0 + 0.06 * bounce;
          bodyY = 0.25 - 0.025 * bounce;
          lShoulderZ = -0.35;
          rShoulderZ = 0.35;
        }
        break;
      }
      case 'DANCE': {
        const beat = st * 7.2;
        bodyY = 0.25 + Math.abs(Math.sin(beat)) * 0.045;
        bodyRoll = Math.sin(beat * 0.5) * 0.11;
        headRoll = -Math.sin(beat * 0.5) * 0.14;
        headYaw = Math.sin(beat * 0.5) * 0.18;
        lShoulderZ = -0.95 + Math.sin(beat) * 0.65;
        rShoulderZ = 0.95 + Math.cos(beat) * 0.65;
        lElbowX = -0.65;
        rElbowX = -0.65;
        break;
      }
      case 'SPIN': {
        bodyY = 0.25 + Math.sin(p * Math.PI) * 0.05;
        lShoulderZ = -0.85;
        rShoulderZ = 0.85;
        break;
      }
      case 'THINKING': {
        bodyY = 0.25 + Math.sin(t * 1.8) * 0.008;
        headRoll = 0.16;
        headPitch = -0.08;
        headYaw = Math.sin(st * 1.2) * 0.12;
        // Raised contemplative right forearm toward visor chin
        rShoulderX = -1.42;
        rShoulderZ = 0.20;
        rElbowX = -1.25;
        lShoulderZ = -0.14;
        break;
      }
      case 'CONFUSED': {
        headRoll = Math.sin(st * 5.0) * 0.24;
        headYaw = Math.sin(st * 3.2) * 0.16;
        lShoulderZ = -0.55;
        rShoulderZ = 0.55;
        lElbowX = -0.80;
        rElbowX = -0.80;
        break;
      }
      case 'SLEEP': {
        bodyY = 0.22 + Math.sin(t * 1.4) * 0.008;
        bodyPitch = 0.08;
        headPitch = 0.34;
        headYaw = 0;
        headRoll = 0.08;
        lShoulderZ = -0.06;
        rShoulderZ = 0.06;
        lElbowX = -0.10;
        rElbowX = -0.10;
        break;
      }
      case 'WAKE_UP': {
        const w = Math.min(1, st / 0.55);
        bodyY = 0.22 + w * 0.05;
        headPitch = 0.22 * (1 - w) - 0.06 * w;
        lShoulderZ = -0.45 * Math.sin(p * Math.PI);
        rShoulderZ = 0.45 * Math.sin(p * Math.PI);
        break;
      }
      default:
        break;
    }

    Object.assign(this.pose, {
      bodyY,
      bodyPitch,
      bodyRoll,
      headYaw,
      headPitch,
      headRoll,
      lShoulderX,
      lShoulderZ,
      lElbowX,
      rShoulderX,
      rShoulderZ,
      rElbowX,
      squashY,
      squashXZ,
    });
  }

  _applyPoseToScene(dt, leftWheelDelta, rightWheelDelta, activeYaw = this.bodyYaw) {
    const p = this.parts;
    const target = this.pose;
    const blend = 11;

    if (p.RobotRoot) {
      p.RobotRoot.position.x = this.posX;
      p.RobotRoot.rotation.y = activeYaw;
    }

    if (p.BodyRoot) {
      p.BodyRoot.position.y = damp(p.BodyRoot.position.y, target.bodyY, blend, dt);
      p.BodyRoot.rotation.x = damp(p.BodyRoot.rotation.x, target.bodyPitch, blend, dt);
      p.BodyRoot.rotation.z = damp(p.BodyRoot.rotation.z, target.bodyRoll, blend, dt);
      p.BodyRoot.scale.x = damp(p.BodyRoot.scale.x, target.squashXZ, blend, dt);
      p.BodyRoot.scale.y = damp(p.BodyRoot.scale.y, target.squashY, blend, dt);
      p.BodyRoot.scale.z = damp(p.BodyRoot.scale.z, target.squashXZ, blend, dt);
    }

    // During GREETING GLB animation clip overrides HeadPivot/RightShoulder slightly
    const clipActive = this.state === 'GREETING' && this.bootClipAction && this.bootClipAction.isRunning();

    if (p.HeadPivot && !clipActive) {
      p.HeadPivot.rotation.y = damp(p.HeadPivot.rotation.y, target.headYaw, blend, dt);
      p.HeadPivot.rotation.x = damp(p.HeadPivot.rotation.x, target.headPitch, blend, dt);
      p.HeadPivot.rotation.z = damp(p.HeadPivot.rotation.z, target.headRoll, blend, dt);
    }

    if (p.LeftShoulder) {
      p.LeftShoulder.rotation.x = damp(p.LeftShoulder.rotation.x, target.lShoulderX, blend, dt);
      p.LeftShoulder.rotation.z = damp(p.LeftShoulder.rotation.z, target.lShoulderZ, blend, dt);
    }
    if (p.LeftElbow) {
      p.LeftElbow.rotation.x = damp(p.LeftElbow.rotation.x, target.lElbowX, blend, dt);
    }

    if (p.RightShoulder && !clipActive) {
      p.RightShoulder.rotation.x = damp(p.RightShoulder.rotation.x, target.rShoulderX, blend, dt);
      p.RightShoulder.rotation.z = damp(p.RightShoulder.rotation.z, target.rShoulderZ, blend, dt);
    }
    if (p.RightElbow) {
      p.RightElbow.rotation.x = damp(p.RightElbow.rotation.x, target.rElbowX, blend, dt);
    }

    if (p.LeftWheelPivot) {
      p.LeftWheelPivot.rotation.x += leftWheelDelta;
    }
    if (p.RightWheelPivot) {
      p.RightWheelPivot.rotation.x += rightWheelDelta;
    }
  }

  getSnapshot() {
    return {
      state: this.state,
      expression: this.eyeDisplay.currentExpression,
      posX: Number(this.posX.toFixed(3)),
      bodyYawDeg: Number(((this.bodyYaw * 180) / Math.PI).toFixed(1)),
      bounds: this.bounds,
      wheelRotationLeft: this.parts.LeftWheelPivot ? Number(this.parts.LeftWheelPivot.rotation.x.toFixed(3)) : 0,
      wheelRotationRight: this.parts.RightWheelPivot ? Number(this.parts.RightWheelPivot.rotation.x.toFixed(3)) : 0,
    };
  }
}
