/**
 * Pure locomotion math and safe viewport-bounded roaming calculations
 * for the TalentMatch AI 3D robot companion.
 */

export const WHEEL_RADIUS = 0.20;
export const DEFAULT_ARM_MARGIN_WORLD = 0.60;

/**
 * Compute world-space horizontal visible half-width and safe roaming bounds
 * from perspective camera parameters and measured robot half-width.
 *
 * @param {object} params
 * @param {number} params.fovDeg - Camera vertical field of view in degrees.
 * @param {number} params.aspect - Canvas width / height aspect ratio.
 * @param {number} params.cameraZ - Camera distance along +Z axis.
 * @param {number} [params.robotHalfWidth=0.48] - Measured unrotated half-width of the robot.
 * @param {number} [params.armMargin=0.14] - Extra clearance for outstretched wave/dance arms.
 * @param {number} [params.edgeInset=0.10] - Extra edge inset within the brand-width lane.
 * @returns {{ visibleHalfWidth: number, safeHalfSpan: number, minX: number, maxX: number }}
 */
export function computeSafeRoamBounds({
  fovDeg,
  aspect,
  cameraZ,
  robotHalfWidth = 0.48,
  armMargin = 0.14,
  edgeInset = 0.10,
}) {
  const safeAspect = Math.max(0.5, Number.isFinite(aspect) ? aspect : 1.0);
  const safeZ = Math.max(0.5, Number.isFinite(cameraZ) ? cameraZ : 3.0);
  const halfFovRad = ((Number.isFinite(fovDeg) ? fovDeg : 32) * Math.PI) / 360;
  const visibleHalfHeight = Math.tan(halfFovRad) * safeZ;
  const visibleHalfWidth = visibleHalfHeight * safeAspect;

  const rawSpan = visibleHalfWidth - robotHalfWidth - armMargin - edgeInset;
  const safeHalfSpan = Math.max(0.0, rawSpan);

  return {
    visibleHalfWidth,
    safeHalfSpan,
    minX: -safeHalfSpan,
    maxX: safeHalfSpan,
  };
}

/**
 * Clamp target X coordinate strictly within [minX, maxX].
 */
export function clampX(x, bounds) {
  if (!bounds) return 0;
  return Math.min(bounds.maxX, Math.max(bounds.minX, x));
}

/**
 * Pick an autonomous target X position inside safe bounds, ensuring noticeable travel.
 */
export function pickRoamTargetX(currentX, bounds, preferredSide = 0, rng = Math.random) {
  const span = bounds.maxX - bounds.minX;
  if (span <= 0.15) return 0;

  let dir = preferredSide;
  if (dir === 0) {
    dir = currentX >= 0 ? -1 : 1;
  }

  const edgeReach = 0.42 + rng() * 0.50;
  const target = dir > 0 ? bounds.maxX * edgeReach : bounds.minX * edgeReach;
  return clampX(target, bounds);
}

/**
 * Smooth trapezoidal / critically-damped velocity step toward a target X position.
 */
export function stepHorizontalLocomotion({
  x,
  velocityX,
  targetX,
  bounds,
  dt,
  maxSpeed = 1.15,
  accel = 4.2,
}) {
  const safeDt = Math.min(0.05, Math.max(0, dt));
  const delta = targetX - x;
  const dist = Math.abs(delta);

  let desiredSpeed = 0;
  if (dist > 0.015) {
    const decelRamp = Math.min(1.0, dist / 0.45);
    desiredSpeed = Math.sign(delta) * maxSpeed * Math.max(0.18, decelRamp);
  }

  const maxDv = accel * safeDt;
  const dv = Math.max(-maxDv, Math.min(maxDv, desiredSpeed - velocityX));
  let nextVel = velocityX + dv;

  if (dist <= 0.015 && Math.abs(nextVel) < 0.08) {
    return { x: clampX(targetX, bounds), velocityX: 0, deltaX: 0, arrived: true };
  }

  const unclampedX = x + nextVel * safeDt;
  const nextX = clampX(unclampedX, bounds);
  if (nextX !== unclampedX) {
    nextVel = 0;
  }

  return {
    x: nextX,
    velocityX: nextVel,
    deltaX: nextX - x,
    arrived: Math.abs(targetX - nextX) <= 0.025,
  };
}

/**
 * Shortest signed angular difference in [-PI, PI].
 */
export function shortestAngleDelta(currentRad, targetRad) {
  let diff = (targetRad - currentRad) % (Math.PI * 2);
  if (diff > Math.PI) diff -= Math.PI * 2;
  if (diff < -Math.PI) diff += Math.PI * 2;
  return diff;
}

/**
 * Compute continuous wheel rotation angle increments (forward roll + differential turn spin).
 * Because wheel hubs rotate around their local X axis (axle along X), rolling toward +X
 * when facing +X (yaw = +PI/2) corresponds to positive wheel X spin proportional to distance / R.
 */
export function computeWheelSpinDelta({
  deltaX,
  deltaYaw,
  bodyYaw,
  wheelRadius = WHEEL_RADIUS,
  trackHalfWidth = 0.30,
}) {
  const safeR = Math.max(0.05, wheelRadius);
  const facingDir = Math.sin(bodyYaw);
  // Forward linear travel projected onto the robot's local forward (+Z rotated by bodyYaw)
  const forwardDist = Math.abs(facingDir) > 0.15 ? deltaX * Math.sign(facingDir) : Math.abs(deltaX);
  const rollSpin = forwardDist / safeR;
  const diffSpin = (deltaYaw * trackHalfWidth) / safeR;

  return {
    leftDelta: rollSpin - diffSpin,
    rightDelta: rollSpin + diffSpin,
  };
}
