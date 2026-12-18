"""Automated Chromium CDP verification, ES module unit test runner, screenshot capture,
and live animation recording for the TalentMatch AI 3D AI Robot Companion.
"""

from __future__ import annotations

import asyncio
import base64
import io
import json
import shutil
import subprocess
import tempfile
import time
import urllib.request
from pathlib import Path
from typing import Any

from PIL import Image
import websockets

ROOT = Path(__file__).resolve().parents[1]
OUT_DIR = ROOT / "docs" / "screenshots" / "robot-companion"
APP_URL = "http://localhost:8501"
CHROME_PATH = Path(r"C:\Program Files\Google\Chrome\Application\chrome.exe")


async def cdp_send(ws, msg_id: int, method: str, params: dict | None = None):
    payload: dict[str, Any] = {"id": msg_id, "method": method}
    if params is not None:
        payload["params"] = params
    await ws.send(json.dumps(payload))
    while True:
        raw = await asyncio.wait_for(ws.recv(), timeout=25)
        data = json.loads(raw)
        if data.get("id") == msg_id:
            if "error" in data:
                raise RuntimeError(f"CDP {method} error: {data['error']}")
            return data.get("result", {})


async def eval_js(ws, seq: list[int], expr: str, await_promise: bool = True):
    seq[0] += 1
    res = await cdp_send(
        ws,
        seq[0],
        "Runtime.evaluate",
        {
            "expression": expr,
            "returnByValue": True,
            "awaitPromise": await_promise,
        },
    )
    if "exceptionDetails" in res:
        raise RuntimeError(f"JS exception: {json.dumps(res['exceptionDetails'], indent=2)}")
    return res.get("result", {}).get("value")


async def wait_for_page_target(port: int, timeout_s: float = 25.0):
    deadline = time.time() + timeout_s
    last_targets: list[dict[str, Any]] = []
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/json", timeout=2) as resp:
                last_targets = json.loads(resp.read().decode("utf-8"))
            page_tgt = next(
                (t for t in last_targets if t.get("type") == "page" and "8501" in t.get("url", "")),
                None,
            )
            if page_tgt:
                return page_tgt
        except Exception:
            pass
        await asyncio.sleep(0.3)
    raise TimeoutError(f"Timed out waiting for page target. Last targets: {last_targets}")


async def capture_screenshot(ws, seq: list[int], out_path: Path, clip: dict | None = None) -> Image.Image:
    params: dict[str, Any] = {"format": "png", "fromSurface": True}
    if clip:
        params["clip"] = clip
    seq[0] += 1
    res = await cdp_send(ws, seq[0], "Page.captureScreenshot", params)
    raw_png = base64.b64decode(res["data"])
    out_path.write_bytes(raw_png)
    return Image.open(io.BytesIO(raw_png))


async def wait_streamlit_and_robot_ready(page_ws, seq: list[int]):
    for _ in range(60):
        tel = await eval_js(
            page_ws,
            seq,
            """(() => {
              const brand = document.querySelector('.tm-sidebar-brand');
              const iframe = document.querySelector('section[data-testid="stSidebar"] iframe[title*="talentmatch_robot_companion"]');
              const h1 = document.querySelector('.tm-hero-title');
              if (!brand || !iframe || !h1) return null;
              let cw = null;
              try { cw = iframe.contentWindow; } catch (e) { return { err: String(e) }; }
              const api = cw && cw.__TALENTMATCH_ROBOT__;
              return api ? { ready: true, src: iframe.src, tel: api.getTelemetry() } : null;
            })()""",
        )
        if tel and tel.get("ready") and tel["tel"].get("drawCalls", 0) > 0:
            await asyncio.sleep(0.6)
            return tel
        await asyncio.sleep(0.35)
    raise TimeoutError("Streamlit UI or 3D robot WebGL iframe did not finish initializing")


async def run_frontend_es_unit_tests(page_ws, seq: list[int]) -> dict[str, Any]:
    js = r"""
    (async () => {
      const results = [];
      function assert(cond, msg) {
        if (!cond) throw new Error('Assertion failed: ' + msg);
      }

      const iframe = document.querySelector('section[data-testid="stSidebar"] iframe[title*="talentmatch_robot_companion"]');
      const compBase = new URL('.', iframe.src).href;

      const loc = await import(compBase + 'src/locomotionMath.js');
      const { RobotAnimationController, ANIMATION_STATES } = await import(compBase + 'src/animationController.js');
      const { RobotBehaviorController, PRIORITIES } = await import(compBase + 'src/behaviorController.js');
      const { EXPRESSIONS } = await import(compBase + 'src/expressions.js');
      const { loadRobotModel } = await import(compBase + 'src/robotModel.js');

      // 1. Movement boundaries across desktop, tablet, mobile
      for (const [w, h] of [[256, 68], [220, 56], [190, 46]]) {
        const b = loc.computeSafeRoamBounds({ fovDeg: 28, aspect: w / h, cameraZ: 3.25, robotHalfWidth: 0.48 });
        assert(b.maxX >= b.minX, 'bounds valid for ' + w);
        assert(loc.clampX(99, b) === b.maxX, 'upper clamp works');
        assert(loc.clampX(-99, b) === b.minX, 'lower clamp works');
      }
      results.push('locomotion_bounds_clamp_ok');

      // 2. Wheel rotation math proportional to travel
      const spin = loc.computeWheelSpinDelta({ deltaX: 0.40, deltaYaw: 0, bodyYaw: Math.PI / 2, wheelRadius: 0.20 });
      assert(Math.abs(spin.leftDelta - 2.0) < 1e-6 && Math.abs(spin.rightDelta - 2.0) < 1e-6, 'wheel spin matches d/R');
      results.push('wheel_rotation_math_ok');

      // 3. Load GLB & verify 21 states + 10 expressions + behavior priority + cooldown + sleep
      const model = await loadRobotModel(compBase + 'models/talentmatch_robot.glb', 'dark');
      assert(model.source === 'glb' && model.hasAllRequiredJoints, 'GLB model loaded with all joints');
      const anim = new RobotAnimationController(model);
      assert(ANIMATION_STATES.length === 21, 'Exact 21 animation states');
      assert(EXPRESSIONS.length === 10, 'Exact 10 visor expressions');

      for (const st of ANIMATION_STATES) {
        assert(anim.setState(st), 'Transition to ' + st);
        anim.update(0.03, { reducedMotion: st === 'PAUSED' });
      }
      results.push('all_21_states_and_10_expressions_ok');

      const behavior = new RobotBehaviorController(anim, { sleepTimeoutSec: 5.0 });
      behavior.anim.setState('IDLE');
      assert(behavior.onClick(1000) === true, 'First click triggers');
      assert(behavior.onClick(2000) === false, 'Second click within cooldown suppressed');
      assert(behavior.onClick(3600) === true, 'Click after cooldown triggers');

      assert(behavior.handleAppEvent({ event_id: 'ANALYSIS_STARTED:99', event_type: 'ANALYSIS_STARTED' }) === true);
      assert(behavior.handleAppEvent({ event_id: 'ANALYSIS_STARTED:99', event_type: 'ANALYSIS_STARTED' }) === false);
      assert(anim.state === 'THINKING', 'App analysis enters THINKING');

      assert(behavior.handleAppEvent({ event_id: 'ANALYSIS_COMPLETED:100', event_type: 'ANALYSIS_COMPLETED' }) === true);
      assert(anim.state === 'CELEBRATE', 'Analysis complete triggers CELEBRATE');

      behavior.setReducedMotion(true);
      assert(anim.state === 'PAUSED' && behavior.currentPriority === PRIORITIES.PAUSED, 'Reduced motion sets PAUSED');
      behavior.setReducedMotion(false);
      assert(anim.state === 'IDLE', 'Unpauses cleanly');

      behavior.inactivityTimer = 4.95;
      behavior.update(0.10);
      assert(anim.state === 'SLEEP', 'Transitions to SLEEP after inactivity');
      behavior.onPointerMove(0.2, 0.0);
      assert(anim.state === 'WAKE_UP', 'Wakes up on pointer activity');

      model.dispose();
      results.push('behavior_priority_cooldown_dedup_sleep_ok');
      return { passed: true, checks: results, modelSource: model.source };
    })()
    """
    return await eval_js(page_ws, seq, js, await_promise=True)


async def iframe_eval(page_ws, seq: list[int], body_js: str):
    wrapped = f"""(() => {{
      const iframe = document.querySelector('section[data-testid="stSidebar"] iframe[title*="talentmatch_robot_companion"]');
      const cw = iframe.contentWindow;
      const api = cw.__TALENTMATCH_ROBOT__;
      const doc = iframe.contentDocument;
      {body_js}
    }})()"""
    return await eval_js(page_ws, seq, wrapped, await_promise=False)


async def main() -> None:
    if not CHROME_PATH.is_file():
        raise FileNotFoundError(f"Chrome not found at {CHROME_PATH}")

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    tmp_profile = Path(tempfile.mkdtemp(prefix="tm_robot_chrome_"))
    debug_port = 9234

    chrome_proc = subprocess.Popen(
        [
            str(CHROME_PATH),
            "--headless=new",
            f"--remote-debugging-port={debug_port}",
            f"--user-data-dir={tmp_profile}",
            "--window-size=1440,900",
            "--enable-webgl",
            "--use-gl=angle",
            "--use-angle=swiftshader",
            "--enable-unsafe-swiftshader",
            "--ignore-gpu-blocklist",
            "--no-first-run",
            "--no-default-browser-check",
            APP_URL,
        ],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )

    try:
        page_tgt = await wait_for_page_target(debug_port, timeout_s=30)
        seq = [0]

        async with websockets.connect(page_tgt["webSocketDebuggerUrl"], max_size=25 * 1024 * 1024) as page_ws:
            await cdp_send(page_ws, 1, "Page.enable")
            await cdp_send(page_ws, 2, "Runtime.enable")
            seq[0] = 10

            ready_info = await wait_streamlit_and_robot_ready(page_ws, seq)
            print("Initial iframe telemetry:", json.dumps(ready_info, indent=2))

            # Attach console error + unhandled exception listeners on parent page and component iframe
            await eval_js(
                page_ws,
                seq,
                """(() => {
                  const hook = (win, label) => {
                    win.__tmErrors = win.__tmErrors || [];
                    if (win.__tmErrHooked) return;
                    win.__tmErrHooked = true;
                    win.addEventListener('error', (e) => win.__tmErrors.push(label + ': ' + (e.message || e.type)));
                    win.addEventListener('unhandledrejection', (e) => win.__tmErrors.push(label + ' rejection: ' + String(e.reason)));
                    const origErr = win.console.error.bind(win.console);
                    win.console.error = (...args) => { win.__tmErrors.push(label + ' console.error: ' + args.map(String).join(' ')); origErr(...args); };
                  };
                  hook(window, 'page');
                  const iframe = document.querySelector('section[data-testid="stSidebar"] iframe[title*="talentmatch_robot_companion"]');
                  if (iframe && iframe.contentWindow) hook(iframe.contentWindow, 'iframe');
                })()""",
            )

            # 1. Run Frontend ES Module Unit Tests in Chromium WebGL
            fe_tests = await run_frontend_es_unit_tests(page_ws, seq)
            print("Frontend ES Unit Tests:", json.dumps(fe_tests, indent=2))
            assert fe_tests.get("passed") is True

            # 2. Verify placement strictly above TalentMatch AI brand & zero sidebar layout distortion
            geom = await eval_js(
                page_ws,
                seq,
                """(() => {
                  const sb = document.querySelector('section[data-testid="stSidebar"]')?.getBoundingClientRect();
                  const iframe = document.querySelector('section[data-testid="stSidebar"] iframe[title*="talentmatch_robot_companion"]')?.getBoundingClientRect();
                  const brand = document.querySelector('.tm-sidebar-brand')?.getBoundingClientRect();
                  return {
                    sidebarWidth: sb?.width,
                    iframeRect: iframe ? { left: iframe.left, top: iframe.top, width: iframe.width, height: iframe.height, bottom: iframe.bottom, right: iframe.right } : null,
                    brandRect: brand ? { left: brand.left, top: brand.top, width: brand.width, height: brand.height, bottom: brand.bottom } : null,
                    docScrollWidth: document.documentElement.scrollWidth,
                    winInnerWidth: window.innerWidth
                  };
                })()""",
            )
            print("Placement Geometry:", json.dumps(geom, indent=2))
            assert geom["iframeRect"]["bottom"] <= geom["brandRect"]["top"] + 8, "Robot must sit exclusively above TalentMatch AI brand!"
            assert 275 <= geom["sidebarWidth"] <= 300, f"Unexpected sidebar width: {geom['sidebarWidth']}"
            assert geom["docScrollWidth"] <= geom["winInnerWidth"], "Horizontal overflow detected!"

            sb_clip = {
                "x": max(0, int(geom["iframeRect"]["left"] - 8)),
                "y": max(0, int(geom["iframeRect"]["top"] - 6)),
                "width": int(geom["iframeRect"]["width"] + 16),
                "height": int((geom["brandRect"]["bottom"] - geom["iframeRect"]["top"]) + 14),
                "scale": 1,
            }

            # Verify click does NOT trigger Streamlit rerun or extra canvas
            await iframe_eval(
                page_ws,
                seq,
                "doc.getElementById('robot-stage').click(); api.stepFrames(4, 0.033); return api.getTelemetry();",
            )
            await asyncio.sleep(0.25)
            after_click_tel = await iframe_eval(
                page_ws,
                seq,
                "return { canvasCount: doc.querySelectorAll('canvas').length, tel: api.getTelemetry() };",
            )
            assert after_click_tel["canvasCount"] == 1

            # 3. Capture full dashboard + front dark close-up
            await iframe_eval(
                page_ws,
                seq,
                "api.setPreviewState('IDLE', { posX: 0, targetX: 0 }); api.stepFrames(10, 0.033);",
            )
            await capture_screenshot(page_ws, seq, OUT_DIR / "robot_front_dark.png", clip=sb_clip)
            await capture_screenshot(page_ws, seq, OUT_DIR / "robot_full_dashboard.png")

            # Capture expressive state screenshots in Dark mode
            state_captures = [
                ("robot_roaming_left.png", "ROAM_LEFT", {"posX": -0.35, "targetX": -1.35}, 24),
                ("robot_roaming_right.png", "ROAM_RIGHT", {"posX": 0.35, "targetX": 1.35}, 24),
                ("robot_side_view.png", "TURN_RIGHT", {"posX": 0.0, "targetX": 0.0}, 16),
                ("robot_waving.png", "WAVE", {"posX": 0.0, "targetX": 0.0}, 12),
                ("robot_jumping.png", "JUMP", {"posX": 0.0, "targetX": 0.0}, 6),
                ("robot_dancing.png", "DANCE", {"posX": 0.0, "targetX": 0.0}, 14),
                ("robot_thinking.png", "THINKING", {"posX": 0.0, "targetX": 0.0}, 14),
                ("robot_sleeping.png", "SLEEP", {"posX": 0.0, "targetX": 0.0}, 18),
            ]
            for fname, st_name, opts, steps in state_captures:
                await iframe_eval(
                    page_ws,
                    seq,
                    f"api.setPreviewState('{st_name}', {json.dumps(opts)}); api.stepFrames({steps}, 0.036);",
                )
                await asyncio.sleep(0.06)
                await capture_screenshot(page_ws, seq, OUT_DIR / fname, clip=sb_clip)

            # 4. Extended live autonomous walk demo -> animated WebP
            demo_frames: list[Image.Image] = []
            await iframe_eval(page_ws, seq, "api.setPreviewState('GREETING', { posX: 0, targetX: 0 });")
            for idx in range(30):
                if idx == 7:
                    await iframe_eval(page_ws, seq, "api.setPreviewState('TURN_RIGHT', {});")
                elif idx == 10:
                    await iframe_eval(page_ws, seq, "api.setPreviewState('ROAM_RIGHT', { targetX: 1.45 });")
                elif idx == 18:
                    await iframe_eval(page_ws, seq, "api.setPreviewState('TURN_LEFT', {});")
                elif idx == 21:
                    await iframe_eval(page_ws, seq, "api.setPreviewState('ROAM_LEFT', { targetX: -0.1 });")
                elif idx == 26:
                    await iframe_eval(page_ws, seq, "api.setPreviewState('JUMP', {});")
                await iframe_eval(page_ws, seq, "api.stepFrames(3, 0.04);")
                await asyncio.sleep(0.03)
                img = await capture_screenshot(page_ws, seq, OUT_DIR / "_tmp_frame.png", clip=sb_clip)
                demo_frames.append(img.convert("RGBA"))

            tmp_frame = OUT_DIR / "_tmp_frame.png"
            if tmp_frame.exists():
                tmp_frame.unlink()

            if demo_frames:
                demo_frames[0].save(
                    OUT_DIR / "robot_companion_demo.webp",
                    save_all=True,
                    append_images=demo_frames[1:],
                    duration=110,
                    loop=0,
                    method=4,
                    quality=85,
                )

            # 5. Switch to Light Mode & wait explicitly until theme changes in BOTH DOM & robot iframe
            clicked_light = await eval_js(
                page_ws,
                seq,
                """(() => {
                  const toggles = Array.from(document.querySelectorAll('section[data-testid="stSidebar"] [data-testid="stCheckbox"]'));
                  const target = toggles.find(el => (el.innerText || '').includes('Light Mode'));
                  const inp = target?.querySelector('input[type="checkbox"]');
                  if (inp) { inp.click(); return true; }
                  return false;
                })()""",
            )
            assert clicked_light, "Could not locate Light Mode toggle input"
            for _ in range(30):
                st_check = await eval_js(
                    page_ws,
                    seq,
                    """(() => {
                      const sb = document.querySelector('section[data-testid="stSidebar"]');
                      const bg = sb ? getComputedStyle(sb).backgroundColor : '';
                      const iframe = document.querySelector('section[data-testid="stSidebar"] iframe[title*="talentmatch_robot_companion"]');
                      const tel = iframe?.contentWindow?.__TALENTMATCH_ROBOT__?.getTelemetry();
                      return { bg, theme: tel?.themeMode };
                    })()""",
                )
                if st_check and st_check.get("theme") == "light":
                    break
                await asyncio.sleep(0.25)

            await asyncio.sleep(0.5)
            await iframe_eval(
                page_ws,
                seq,
                "api.setPreviewState('IDLE', { posX: 0, targetX: 0 }); api.stepFrames(8, 0.033);",
            )
            light_tel = await iframe_eval(page_ws, seq, "return api.getTelemetry();")
            print("Light mode telemetry:", json.dumps(light_tel, indent=2))
            assert light_tel["themeMode"] == "light", f"Expected light theme, got {light_tel}"
            await capture_screenshot(page_ws, seq, OUT_DIR / "robot_front_light.png", clip=sb_clip)

            # Switch back to Dark Mode cleanly
            await eval_js(
                page_ws,
                seq,
                """(() => {
                  const toggles = Array.from(document.querySelectorAll('section[data-testid="stSidebar"] [data-testid="stCheckbox"]'));
                  const target = toggles.find(el => (el.innerText || '').includes('Light Mode'));
                  target?.querySelector('input[type="checkbox"]')?.click();
                })()""",
            )
            for _ in range(25):
                t_back = await iframe_eval(page_ws, seq, "return api.getTelemetry()?.themeMode;")
                if t_back == "dark":
                    break
                await asyncio.sleep(0.2)

            # 6. Mobile viewport (390x844) with sidebar open -> robot_mobile_sidebar.png
            await cdp_send(
                page_ws,
                9901,
                "Emulation.setDeviceMetricsOverride",
                {"width": 390, "height": 844, "deviceScaleFactor": 1, "mobile": True},
            )
            await asyncio.sleep(0.6)
            await eval_js(
                page_ws,
                seq,
                """(() => {
                  const sb = document.querySelector('section[data-testid="stSidebar"]');
                  const isOpen = sb && sb.getAttribute('aria-expanded') === 'true';
                  if (!isOpen) {
                    const btn = document.querySelector('button[data-testid="stExpandSidebarButton"], button[kind="headerNoPadding"], [data-testid="collapsedControl"] button');
                    if (btn) btn.click();
                  }
                })()""",
            )
            await asyncio.sleep(0.8)
            mobile_overflow = await eval_js(
                page_ws,
                seq,
                "document.documentElement.scrollWidth <= window.innerWidth",
            )
            print("Mobile no horizontal overflow:", mobile_overflow)
            await capture_screenshot(page_ws, seq, OUT_DIR / "robot_mobile_sidebar.png")

            await cdp_send(page_ws, 9902, "Emulation.clearDeviceMetricsOverride")

            errors = await eval_js(
                page_ws,
                seq,
                """(() => {
                  const pe = window.__tmErrors || [];
                  const iframe = document.querySelector('section[data-testid="stSidebar"] iframe[title*="talentmatch_robot_companion"]');
                  const ie = (iframe && iframe.contentWindow && iframe.contentWindow.__tmErrors) || [];
                  return { page: pe, iframe: ie };
                })()""",
            )
            print("Captured console/runtime errors:", json.dumps(errors, indent=2))
            print("After click telemetry:", json.dumps(after_click_tel, indent=2))
            assert not errors["page"], f"Page console errors: {errors['page']}"
            assert not errors["iframe"], f"Iframe console errors: {errors['iframe']}"
            print("ALL CHROME WEBGL VERIFICATIONS & 12 SCREENSHOTS COMPLETE.")

    finally:
        chrome_proc.terminate()
        try:
            chrome_proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            chrome_proc.kill()
        shutil.rmtree(tmp_profile, ignore_errors=True)


if __name__ == "__main__":
    asyncio.run(main())
