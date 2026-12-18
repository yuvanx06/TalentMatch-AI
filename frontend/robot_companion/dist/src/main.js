/**
 * Streamlit Component v1 lifecycle bridge & responsive mount for the TalentMatch AI
 * 3D AI robot companion. Strictly non-rerunning on pointer hover/click.
 */

import { RobotCompanionStage } from './renderer.js';

const stageEl = document.getElementById('robot-stage');
const fallbackEl = document.getElementById('robot-fallback');

let stageInstance = null;
let initialized = false;
let currentFrameHeight = 60;

function postToStreamlit(type, data = {}) {
  window.parent.postMessage(
    {
      isStreamlitMessage: true,
      type,
      ...data,
    },
    '*'
  );
}

function computeFrameHeight() {
  const w = window.innerWidth || 256;
  if (w < 200) return 46;
  if (w < 215) return 52;
  return 60;
}

function syncFrameHeight(force = false) {
  const nextHeight = computeFrameHeight();
  if (force || nextHeight !== currentFrameHeight) {
    currentFrameHeight = nextHeight;
    if (stageEl) {
      stageEl.style.height = `${nextHeight}px`;
    }
    postToStreamlit('streamlit:setFrameHeight', { height: nextHeight });
    stageInstance?.handleResize();
  }
}

function activateFallback(reason) {
  console.warn('[TalentMatch Robot] Showing static vector fallback:', reason);
  if (fallbackEl) {
    fallbackEl.hidden = false;
  }
}

async function bootStage(args = {}) {
  if (initialized) return;
  initialized = true;

  const themeMode = args.theme_mode === 'light' ? 'light' : 'dark';
  const reducedMotion = Boolean(args.reduced_motion);

  stageInstance = new RobotCompanionStage(stageEl, {
    glbUrl: './models/talentmatch_robot.glb',
    themeMode,
    reducedMotion,
    onFallback: activateFallback,
  });

  const ok = await stageInstance.init();
  if (!ok) {
    activateFallback('renderer-init-failed');
  } else if (args.event_payload) {
    stageInstance.handleAppEvent(args.event_payload);
  }

  // Expose strictly read-only telemetry & deterministic QA preview handle on the component window
  window.__TALENTMATCH_ROBOT__ = {
    getTelemetry: () => stageInstance?.getTelemetry() || { source: 'fallback' },
    setPreviewState: (stateName, options = {}) => {
      if (!stageInstance?.animController) return false;
      if (typeof options.posX === 'number') {
        stageInstance.animController.posX = options.posX;
        stageInstance.animController.velocityX = 0;
      }
      const okSet = stageInstance.animController.setState(stateName, options);
      stageInstance.animController.update(0.28, { reducedMotion: false });
      stageInstance.renderer?.render(stageInstance.scene, stageInstance.camera);
      return okSet;
    },
    stepFrames: (count = 15, dt = 0.033) => {
      if (!stageInstance?.behavior || !stageInstance?.renderer) return;
      for (let i = 0; i < count; i += 1) {
        stageInstance.behavior.update(dt);
      }
      stageInstance.renderer.render(stageInstance.scene, stageInstance.camera);
    },
    dispose: () => stageInstance?.dispose(),
  };

  syncFrameHeight(true);
}

window.addEventListener('message', (event) => {
  const data = event.data;
  if (!data || data.type !== 'streamlit:render') return;

  const args = data.args || {};
  if (!initialized) {
    bootStage(args);
    return;
  }

  if (stageInstance) {
    if (args.theme_mode) {
      stageInstance.applyTheme(args.theme_mode);
    }
    if (typeof args.reduced_motion === 'boolean') {
      stageInstance.setReducedMotion(args.reduced_motion);
    }
    if (args.event_payload) {
      stageInstance.handleAppEvent(args.event_payload);
    }
  }
  syncFrameHeight(false);
});

window.addEventListener('resize', () => syncFrameHeight(false));
window.addEventListener('beforeunload', () => stageInstance?.dispose());

// Inform Streamlit immediately that this custom component iframe is ready
postToStreamlit('streamlit:componentReady', { apiVersion: 1 });
syncFrameHeight(true);

// Standalone preview mode when opened outside Streamlit during Chrome verification
if (window.parent === window) {
  const urlParams = new URLSearchParams(window.location.search);
  bootStage({
    theme_mode: urlParams.get('theme') === 'light' ? 'light' : 'dark',
    reduced_motion: urlParams.get('reduced_motion') === '1',
  });
}
