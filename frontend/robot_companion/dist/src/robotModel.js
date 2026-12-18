/**
 * Loads the original TalentMatch AI GLB robot hierarchy, attaches dynamic curved visor eyes,
 * computes accurate bounding dimensions, and provides a faithful Three.js procedural fallback
 * if asset loading fails offline or in restricted environments.
 */

import * as THREE from '../vendor/three.module.min.js';
import { GLTFLoader } from '../vendor/GLTFLoader.js';
import { EyeExpressionDisplay } from './expressions.js';

const REQUIRED_PARTS = [
  'RobotRoot',
  'BodyRoot',
  'Torso',
  'HeadPivot',
  'HeadShell',
  'FaceVisor',
  'LeftShoulder',
  'LeftElbow',
  'LeftHand',
  'RightShoulder',
  'RightElbow',
  'RightHand',
  'LeftWheelPivot',
  'LeftWheel',
  'RightWheelPivot',
  'RightWheel',
];

function extractJointMap(root) {
  const parts = {};
  root.traverse((obj) => {
    if (obj.name) {
      parts[obj.name] = obj;
    }
  });
  return parts;
}

function buildProceduralFallbackHierarchy() {
  const robotRoot = new THREE.Group();
  robotRoot.name = 'RobotRoot';

  const bodyRoot = new THREE.Group();
  bodyRoot.name = 'BodyRoot';
  bodyRoot.position.set(0, 0.25, 0);
  robotRoot.add(bodyRoot);

  const whiteCeramic = new THREE.MeshStandardMaterial({
    color: 0xf8fafc,
    roughness: 0.22,
    metalness: 0.08,
  });
  const blackGlass = new THREE.MeshStandardMaterial({
    color: 0x0b1120,
    roughness: 0.08,
    metalness: 0.22,
  });
  const rubberMat = new THREE.MeshStandardMaterial({
    color: 0x1a1f2c,
    roughness: 0.86,
    metalness: 0.04,
  });
  const metalHub = new THREE.MeshStandardMaterial({
    color: 0xcbd5e1,
    roughness: 0.25,
    metalness: 0.82,
  });
  const cyanMat = new THREE.MeshStandardMaterial({
    color: 0x06b6d4,
    emissive: 0x06b6d4,
    emissiveIntensity: 0.45,
    roughness: 0.25,
  });

  const torso = new THREE.Mesh(new THREE.SphereGeometry(0.28, 24, 18), whiteCeramic);
  torso.name = 'Torso';
  torso.scale.set(1.0, 0.96, 0.86);
  torso.position.set(0, 0.15, 0);
  bodyRoot.add(torso);

  const chestCore = new THREE.Mesh(new THREE.CylinderGeometry(0.065, 0.065, 0.03, 18), cyanMat);
  chestCore.name = 'ChestCore';
  chestCore.rotation.x = Math.PI * 0.5;
  chestCore.position.set(0, 0.17, 0.23);
  bodyRoot.add(chestCore);

  const headPivot = new THREE.Group();
  headPivot.name = 'HeadPivot';
  headPivot.position.set(0, 0.43, 0);
  bodyRoot.add(headPivot);

  const headShell = new THREE.Mesh(new THREE.SphereGeometry(0.39, 28, 22), whiteCeramic);
  headShell.name = 'HeadShell';
  headShell.scale.set(1.06, 0.80, 0.88);
  headShell.position.set(0, 0.29, 0);
  headPivot.add(headShell);

  const faceVisor = new THREE.Mesh(new THREE.SphereGeometry(0.30, 24, 18), blackGlass);
  faceVisor.name = 'FaceVisor';
  faceVisor.scale.set(1.08, 0.68, 0.92);
  faceVisor.position.set(0, 0.29, 0.095);
  headPivot.add(faceVisor);

  for (const [side, sign] of [['Left', -1], ['Right', 1]]) {
    const shoulder = new THREE.Group();
    shoulder.name = `${side}Shoulder`;
    shoulder.position.set(sign * 0.34, 0.26, 0);
    bodyRoot.add(shoulder);

    const upper = new THREE.Mesh(new THREE.CapsuleGeometry(0.065, 0.10, 8, 14), whiteCeramic);
    upper.name = `${side}UpperArm`;
    upper.position.set(0, -0.07, 0);
    shoulder.add(upper);

    const elbow = new THREE.Group();
    elbow.name = `${side}Elbow`;
    elbow.position.set(0, -0.16, 0);
    shoulder.add(elbow);

    const hand = new THREE.Mesh(new THREE.SphereGeometry(0.065, 14, 12), whiteCeramic);
    hand.name = `${side}Hand`;
    hand.position.set(0, -0.07, 0);
    elbow.add(hand);

    const wheelPivot = new THREE.Group();
    wheelPivot.name = `${side}WheelPivot`;
    wheelPivot.position.set(sign * 0.30, -0.05, 0);
    bodyRoot.add(wheelPivot);

    const tire = new THREE.Mesh(new THREE.CylinderGeometry(0.20, 0.20, 0.135, 28), rubberMat);
    tire.name = `${side}Wheel`;
    tire.rotation.z = Math.PI * 0.5;
    wheelPivot.add(tire);

    const hub = new THREE.Mesh(new THREE.CylinderGeometry(0.115, 0.115, 0.145, 20), metalHub);
    hub.name = `${side}WheelHub`;
    hub.rotation.z = Math.PI * 0.5;
    wheelPivot.add(hub);
  }

  return { scene: robotRoot, animations: [], source: 'procedural-fallback' };
}

export async function loadRobotModel(glbUrl, themeMode = 'dark') {
  let gltfData = null;
  let source = 'glb';

  try {
    const loader = new GLTFLoader();
    gltfData = await loader.loadAsync(glbUrl);
    source = 'glb';
  } catch (err) {
    console.warn('[TalentMatch Robot] GLB fetch failed, using procedural Three.js hierarchy:', err);
    gltfData = buildProceduralFallbackHierarchy();
    source = 'procedural-fallback';
  }

  const root = gltfData.scene.getObjectByName('RobotRoot') || gltfData.scene;
  const parts = extractJointMap(root);

  // Compute unrotated base bounds before attaching animations
  root.updateMatrixWorld(true);
  const bbox = new THREE.Box3().setFromObject(root);
  const size = new THREE.Vector3();
  bbox.getSize(size);

  // Attach dynamic digital eye expression plane to HeadPivot
  const eyeDisplay = new EyeExpressionDisplay(themeMode);
  if (parts.HeadPivot) {
    parts.HeadPivot.add(eyeDisplay.mesh);
  } else {
    root.add(eyeDisplay.mesh);
  }
  parts.VisorEyeDisplay = eyeDisplay.mesh;

  // Enable clean material shadows / sheen consistency
  root.traverse((node) => {
    if (node.isMesh && node.material) {
      node.castShadow = false;
      node.receiveShadow = false;
    }
  });

  return {
    root,
    parts,
    animations: gltfData.animations || [],
    eyeDisplay,
    source,
    hasAllRequiredJoints: REQUIRED_PARTS.every((k) => Boolean(parts[k])),
    bounds: {
      width: size.x || 0.96,
      height: size.y || 1.05,
      depth: size.z || 0.72,
      halfWidth: (size.x || 0.96) * 0.5,
    },
    dispose() {
      eyeDisplay.dispose();
      root.traverse((obj) => {
        if (obj.isMesh) {
          obj.geometry?.dispose();
          if (Array.isArray(obj.material)) {
            obj.material.forEach((m) => m?.dispose());
          } else {
            obj.material?.dispose();
          }
        }
      });
    },
  };
}
