/**
 * Autonomous Behavior Controller with Priority Queue, event deduplication,
 * click cooldown, sleep inactivity timer, and reduced-motion support.
 *
 * Priority hierarchy (10 highest -> 1 lowest):
 * 10: PAUSED (reduced motion / hidden / context lost)
 *  9: CLICK_REACTION / WAKE_UP (direct user click)
 *  8: App lifecycle reactions (THINKING, CELEBRATE, CONFUSED, GREETING)
 *  7: CURIOUS / POINTER_REACTION (hover tracking)
 *  5: Autonomous PLAYFUL actions (WAVE, JUMP, DANCE, SPIN, LOOK_AROUND)
 *  4: Autonomous TURN_LEFT / TURN_RIGHT
 *  3: Autonomous ROAM_LEFT / ROAM_RIGHT
 *  2: SLEEP (inactivity)
 *  1: IDLE
 */

import { pickRoamTargetX } from './locomotionMath.js';

export const PRIORITIES = Object.freeze({
  PAUSED: 10,
  USER_CLICK: 9,
  APP_EVENT: 8,
  POINTER: 7,
  PLAYFUL: 5,
  TURN: 4,
  ROAM: 3,
  SLEEP: 2,
  IDLE: 1,
});

export class RobotBehaviorController {
  constructor(animController, { rng = Math.random, sleepTimeoutSec = 65 } = {}) {
    this.anim = animController;
    this.rng = rng;
    this.sleepTimeoutSec = sleepTimeoutSec;

    this.currentPriority = PRIORITIES.APP_EVENT;
    this.nextIdleActionTimer = 1.6;
    this.inactivityTimer = 0;
    this.lastClickTimestampMs = -10000;
    this.clickCooldownMs = 2500;
    this.handledEventIds = new Set();
    this.reducedMotion = false;
    this.isHidden = false;
    this.appThinkingLocked = false;
    this.clickCycleIndex = 0;

    // Start with Boot -> Greeting sequence
    this.pendingFollowUp = { state: 'GREETING', priority: PRIORITIES.APP_EVENT };
    this.anim.setState('BOOT');
  }

  setReducedMotion(flag) {
    this.reducedMotion = Boolean(flag);
    if (this.reducedMotion) {
      this.anim.setState('PAUSED');
      this.currentPriority = PRIORITIES.PAUSED;
    } else if (!this.isHidden && this.anim.state === 'PAUSED') {
      this.anim.setState('IDLE');
      this.currentPriority = PRIORITIES.IDLE;
      this.nextIdleActionTimer = 1.8;
    }
  }

  setPageVisible(visible) {
    this.isHidden = !visible;
    if (this.isHidden) {
      this.anim.setState('PAUSED');
      this.currentPriority = PRIORITIES.PAUSED;
    } else if (!this.reducedMotion && this.anim.state === 'PAUSED') {
      this.anim.setState('IDLE');
      this.currentPriority = PRIORITIES.IDLE;
      this.nextIdleActionTimer = 1.5;
    }
  }

  onPointerMove(nx, ny) {
    this.inactivityTimer = 0;
    this.anim.setPointer(nx, ny, true);
    if (this.anim.state === 'SLEEP') {
      this._triggerWakeUp();
    }
  }

  onPointerLeave() {
    this.anim.setPointer(0, 0, false);
  }

  onClick(nowMs = Date.now()) {
    this.inactivityTimer = 0;
    if (this.reducedMotion || this.isHidden) return false;
    if (nowMs - this.lastClickTimestampMs < this.clickCooldownMs) return false;
    this.lastClickTimestampMs = nowMs;

    if (this.anim.state === 'SLEEP') {
      this._triggerWakeUp();
      this.pendingFollowUp = { state: 'WAVE', priority: PRIORITIES.USER_CLICK };
      return true;
    }

    const reactions = ['WAVE', 'JUMP', 'DANCE', 'SPIN'];
    const chosen = reactions[this.clickCycleIndex % reactions.length];
    this.clickCycleIndex += 1;

    this.currentPriority = PRIORITIES.USER_CLICK;
    this.pendingFollowUp = null;
    this.anim.setState(chosen, { duration: chosen === 'SPIN' ? 1.35 : 2.1 });
    return true;
  }

  handleAppEvent(payload) {
    if (!payload || !payload.event_id || !payload.event_type) return false;
    if (this.handledEventIds.has(payload.event_id)) return false;
    this.handledEventIds.add(payload.event_id);

    // Trim event ID cache if session runs extremely long
    if (this.handledEventIds.size > 120) {
      const firstKey = this.handledEventIds.values().next().value;
      this.handledEventIds.delete(firstKey);
    }

    this.inactivityTimer = 0;
    if (this.reducedMotion || this.isHidden) return false;

    switch (payload.event_type) {
      case 'ANALYSIS_STARTED':
      case 'ANALYSIS_RUNNING':
        this.appThinkingLocked = true;
        this.currentPriority = PRIORITIES.APP_EVENT;
        this.pendingFollowUp = null;
        this.anim.setState('THINKING');
        return true;

      case 'ANALYSIS_COMPLETED':
        this.appThinkingLocked = false;
        this.currentPriority = PRIORITIES.APP_EVENT;
        this.pendingFollowUp = { state: 'WAVE', priority: PRIORITIES.PLAYFUL };
        this.anim.setState('CELEBRATE', { duration: 2.6 });
        return true;

      case 'ANALYSIS_PARTIAL':
        this.appThinkingLocked = false;
        this.currentPriority = PRIORITIES.APP_EVENT;
        this.anim.setState('WAVE', { duration: 2.0 });
        return true;

      case 'ANALYSIS_FAILED':
        this.appThinkingLocked = false;
        this.currentPriority = PRIORITIES.APP_EVENT;
        this.anim.setState('CONFUSED', { duration: 2.1 });
        return true;

      case 'DATASET_LOADED':
      case 'SESSION_RESTORED':
        this.appThinkingLocked = false;
        this.currentPriority = PRIORITIES.APP_EVENT;
        this.anim.setState('CURIOUS', { duration: 1.7 });
        return true;

      case 'PAGE_CHANGED':
        this.appThinkingLocked = false;
        if (this.currentPriority <= PRIORITIES.PLAYFUL) {
          this.currentPriority = PRIORITIES.POINTER;
          this.anim.setState('LOOK_AROUND', { duration: 1.6 });
        }
        return true;

      default:
        return false;
    }
  }

  _triggerWakeUp() {
    this.currentPriority = PRIORITIES.USER_CLICK;
    this.anim.setState('WAKE_UP', { duration: 1.1 });
  }

  update(dt) {
    if (this.reducedMotion || this.isHidden) {
      this.anim.update(dt, { reducedMotion: true });
      return;
    }

    this.anim.update(dt, { reducedMotion: false });
    this.inactivityTimer += dt;

    // Handle active running state transitions
    if (this.anim.isFiniteStateDone()) {
      if (this.pendingFollowUp) {
        const next = this.pendingFollowUp;
        this.pendingFollowUp = null;
        this.currentPriority = next.priority;
        this.anim.setState(next.state, next.options || {});
        return;
      }

      if (this.appThinkingLocked) {
        this.currentPriority = PRIORITIES.APP_EVENT;
        this.anim.setState('THINKING');
        return;
      }

      // After TURN_LEFT/RIGHT -> smoothly roam in that direction
      if (this.anim.state === 'TURN_LEFT') {
        const targetX = pickRoamTargetX(this.anim.posX, this.anim.bounds, -1, this.rng);
        this.currentPriority = PRIORITIES.ROAM;
        this.anim.setState('ROAM_LEFT', { targetX, duration: 4.0 });
        return;
      }
      if (this.anim.state === 'TURN_RIGHT') {
        const targetX = pickRoamTargetX(this.anim.posX, this.anim.bounds, 1, this.rng);
        this.currentPriority = PRIORITIES.ROAM;
        this.anim.setState('ROAM_RIGHT', { targetX, duration: 4.0 });
        return;
      }

      // After roaming reaches destination, face viewer curiously or settle to IDLE
      if (this.anim.state === 'ROAM_LEFT' || this.anim.state === 'ROAM_RIGHT') {
        this.currentPriority = PRIORITIES.IDLE;
        this.anim.setState('IDLE');
        this.nextIdleActionTimer = 1.6 + this.rng() * 2.2;
        return;
      }

      // Default transition back to IDLE
      this.currentPriority = PRIORITIES.IDLE;
      this.anim.setState('IDLE');
      this.nextIdleActionTimer = 1.8 + this.rng() * 2.4;
      return;
    }

    // Sleep check during extended inactivity while not analyzing
    if (
      !this.appThinkingLocked &&
      this.anim.state === 'IDLE' &&
      this.inactivityTimer >= this.sleepTimeoutSec
    ) {
      this.currentPriority = PRIORITIES.SLEEP;
      this.anim.setState('SLEEP');
      return;
    }

    // Weighted autonomous companion scheduling while in IDLE:
    // ~55% Roam/Turn, ~25% Look/Wave/Curious, ~12% Jump, ~8% Dance/Spin
    if (this.anim.state === 'IDLE') {
      this.nextIdleActionTimer -= dt;
      if (this.nextIdleActionTimer <= 0) {
        this._scheduleAutonomousBehavior();
      }
    }
  }

  _scheduleAutonomousBehavior() {
    const roll = this.rng();
    if (roll < 0.55) {
      // Roam across visible lane — turn first then roll smoothly
      const canMove = this.anim.bounds.safeHalfSpan > 0.20;
      if (canMove) {
        const goRight = this.anim.posX <= 0 ? (this.rng() < 0.78) : (this.rng() < 0.22);
        this.currentPriority = PRIORITIES.TURN;
        this.anim.setState(goRight ? 'TURN_RIGHT' : 'TURN_LEFT', { duration: 0.55 });
        return;
      }
    }

    if (roll < 0.80) {
      const choices = ['LOOK_AROUND', 'WAVE', 'CURIOUS'];
      const chosen = choices[Math.floor(this.rng() * choices.length)];
      this.currentPriority = PRIORITIES.PLAYFUL;
      this.anim.setState(chosen);
      return;
    }

    if (roll < 0.92) {
      this.currentPriority = PRIORITIES.PLAYFUL;
      this.anim.setState('JUMP');
      return;
    }

    this.currentPriority = PRIORITIES.PLAYFUL;
    this.anim.setState(this.rng() < 0.65 ? 'DANCE' : 'SPIN');
  }
}
