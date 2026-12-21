"""Automated Playwright demo recorder for Conduit Sentinel (1920x1080, zero API keys).

Starts the local FastAPI backend and Vite frontend, drives the demo flow from
docs/demo-script.md with deliberate cursor movements and pauses, records a
1920x1080 .webm video in docs/demo/, and logs step timestamps to
docs/demo/timeline.json.
"""

from __future__ import annotations

import importlib.util
import json
import os
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

from playwright.sync_api import Page, sync_playwright

REPO_ROOT = Path(__file__).resolve().parent.parent
OUT_DIR = REPO_ROOT / "docs" / "demo"
API_URL = "http://127.0.0.1:8000"
WEB_URL = "http://127.0.0.1:5173/?demo=1"


def wait_for_http(url: str, timeout_s: float = 45.0) -> None:
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        try:
            with urllib.request.urlopen(url, timeout=2) as resp:  # noqa: S310
                if resp.status < 500:
                    return
        except Exception:
            pass
        time.sleep(0.5)
    raise RuntimeError(f"Timed out waiting for {url}")


def install_visible_cursor(page: Page) -> None:
    page.add_init_script(
        """
        window.addEventListener('DOMContentLoaded', () => {
          const dot = document.createElement('div');
          dot.id = 'demo-cursor-dot';
          Object.assign(dot.style, {
            position: 'fixed',
            width: '18px',
            height: '18px',
            borderRadius: '50%',
            background: 'rgba(0, 113, 227, 0.35)',
            border: '2px solid #0071e3',
            pointerEvents: 'none',
            zIndex: '999999',
            transform: 'translate(-50%, -50%)',
            transition: 'left 0.12s ease-out, top 0.12s ease-out',
            left: '960px',
            top: '540px',
          });
          document.body.appendChild(dot);
          window.addEventListener('mousemove', (e) => {
            dot.style.left = e.clientX + 'px';
            dot.style.top = e.clientY + 'px';
          }, true);
        });
        """
    )


def move_and_click(page: Page, locator, pause_before: float = 0.6, pause_after: float = 1.5) -> None:
    locator.scroll_into_view_if_needed()
    box = locator.bounding_box()
    if box:
        x = box["x"] + box["width"] / 2
        y = box["y"] + box["height"] / 2
        page.mouse.move(x, y, steps=18)
    time.sleep(pause_before)
    locator.click()
    time.sleep(pause_after)


def smooth_scroll(page: Page, delta_y: int, steps: int = 8, delay: float = 0.12) -> None:
    per = delta_y / max(steps, 1)
    for _ in range(steps):
        page.mouse.wheel(0, per)
        time.sleep(delay)


def main() -> int:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    for old in OUT_DIR.glob("*.webm"):
        old.unlink()

    env = os.environ.copy()
    for k in ("GROQ_API_KEY", "GEMINI_API_KEY", "CONDUIT_EMAIL", "CONDUIT_PASSWORD"):
        env[k] = ""

    backend_py = sys.executable if importlib.util.find_spec("uvicorn") else "python"
    api_proc = subprocess.Popen(
        [backend_py, "-m", "uvicorn", "src.api.main:app", "--host", "127.0.0.1", "--port", "8000"],
        cwd=str(REPO_ROOT),
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    npm_cmd = "npm.cmd" if os.name == "nt" else "npm"
    web_proc = subprocess.Popen(
        [npm_cmd, "--prefix", "web", "run", "dev", "--", "--host", "127.0.0.1", "--port", "5173"],
        cwd=str(REPO_ROOT),
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )

    timeline: list[dict] = []
    console_errors: list[str] = []
    t0 = 0.0

    def log_step(name: str, detail: str = "") -> None:
        elapsed = round(time.monotonic() - t0, 2)
        entry = {"step": name, "t_sec": elapsed, "detail": detail}
        timeline.append(entry)
        print(f"[{elapsed:6.2f}s] {name}: {detail}", flush=True)

    try:
        wait_for_http(f"{API_URL}/health", timeout_s=45.0)
        wait_for_http(WEB_URL, timeout_s=45.0)

        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            context = browser.new_context(
                viewport={"width": 1920, "height": 1080},
                record_video_dir=str(OUT_DIR),
                record_video_size={"width": 1920, "height": 1080},
            )
            page = context.new_page()
            install_visible_cursor(page)
            page.on("console", lambda m: console_errors.append(m.text) if m.type == "error" else None)

            t0 = time.monotonic()
            log_step("01_dashboard_load", "Opening /?demo=1 at 1920x1080")
            page.goto(WEB_URL, wait_until="networkidle")
            time.sleep(8.0)

            # Cycle 3D station rig view briefly
            move_and_click(page, page.get_by_role("button", name="Exploded"), pause_after=4.0)
            move_and_click(page, page.get_by_role("button", name="Standard"), pause_after=3.0)

            smooth_scroll(page, 460)
            log_step("02_dashboard_cards", "Showing DEMO DATA & demo mode: persistence baseline")
            time.sleep(9.0)

            smooth_scroll(page, 500)
            move_and_click(page, page.get_by_role("button", name="Temp & RH"), pause_after=4.0)
            move_and_click(page, page.get_by_role("button", name="Rainfall"), pause_after=4.0)
            smooth_scroll(page, -960)
            time.sleep(3.0)

            # Open Simulation Studio -> Storm
            log_step("03_open_simulator", "Opening Simulation Studio")
            move_and_click(page, page.get_by_role("button", name="Open climate simulation studio"), pause_after=3.0)
            move_and_click(page, page.get_by_text("Torrential Downpour"), pause_after=2.5)
            log_step("04_execute_storm", "Executing Storm preset (simulated: true)")
            move_and_click(page, page.get_by_role("button", name="Execute & Apply to Dashboard"), pause_after=9.0)

            # Flash Sensor Fault CROSS_FAIL
            log_step("05_sensor_fault", "Switching to QC Cross-Fail Anomaly")
            move_and_click(page, page.get_by_text("QC Cross-Fail Anomaly"), pause_after=2.5)
            move_and_click(page, page.get_by_role("button", name="Execute & Apply to Dashboard"), pause_after=5.0)
            move_and_click(page, page.get_by_role("button", name="Close simulation studio"), pause_after=2.5)
            smooth_scroll(page, 460)
            log_step("06_cross_fail_badge", "Showing CROSS_FAIL badge on Precipitation card")
            time.sleep(6.0)
            smooth_scroll(page, -460)
            time.sleep(2.0)

            # Re-apply Storm -> Ask Sentinel
            move_and_click(page, page.get_by_role("button", name="Open climate simulation studio"), pause_after=2.0)
            move_and_click(page, page.get_by_text("Torrential Downpour"), pause_after=2.0)
            move_and_click(page, page.get_by_role("button", name="Execute & Apply to Dashboard"), pause_after=4.0)
            log_step("07_go_ask_sentinel", "Navigating to Ask Sentinel from Simulation Studio")
            move_and_click(page, page.get_by_role("button", name="Ask Sentinel to Explain This Scenario →"), pause_after=3.0)

            # Ask Kiswahili question
            q_input = page.get_by_label("Ask Sentinel a farming or weather question")
            move_and_click(page, q_input, pause_after=1.0)
            q_input.type("Je, inafaa kupulizia dawa za mimea leo?", delay=55)
            time.sleep(2.0)
            log_step("08_ask_swahili", "Sending Kiswahili spray safety question")
            move_and_click(page, page.get_by_role("button", name="Send"), pause_after=6.0)

            evidence_summary = page.get_by_text("Why this advice (tool evidence)")
            move_and_click(page, evidence_summary, pause_after=8.0)
            log_step("09_ask_evidence", "Expanded Simulated scenario & tool evidence")
            smooth_scroll(page, 220)
            time.sleep(6.0)

            # Alerts feed
            log_step("10_alerts_feed", "Viewing Alerts feed")
            move_and_click(page, page.get_by_role("link", name="Alerts"), pause_after=8.0)

            # USSD / SMS in Kiswahili
            log_step("11_ussd_dispatch", "Opening USSD / SMS simulator")
            move_and_click(page, page.get_by_role("link", name="USSD / SMS"), pause_after=5.0)
            move_and_click(page, page.get_by_role("button", name="Key 3"), pause_after=9.0)
            log_step("12_ussd_spray_swahili", "Showing SITISHA warning on *384*96# USSD screen")
            time.sleep(6.0)

            # Irrigation Planner
            log_step("13_irrigation_planner", "Opening 7-day FAO-56 Irrigation Planner")
            move_and_click(page, page.get_by_role("link", name="Irrigation"), pause_after=7.0)
            smooth_scroll(page, 350)
            time.sleep(6.0)

            # Map View
            log_step("14_catchment_map", "Opening JKUAT / Juja Catchment Map")
            move_and_click(page, page.get_by_role("link", name="Map"), pause_after=8.0)

            # Architecture / Evaluation overview
            log_step("15_architecture", "Opening Architecture overview")
            move_and_click(page, page.get_by_role("link", name="Architecture"), pause_after=8.0)
            smooth_scroll(page, 350)
            time.sleep(6.0)

            total_sec = round(time.monotonic() - t0, 2)
            log_step("16_complete", f"Finished recording in {total_sec}s")

            video_path = page.video.path() if page.video else None
            context.close()
            browser.close()

        meta = {
            "total_duration_s": total_sec,
            "console_errors": console_errors,
            "video_file": str(video_path) if video_path else None,
            "timeline": timeline,
        }
        (OUT_DIR / "timeline.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
        print(f"Saved timeline to {OUT_DIR / 'timeline.json'}")
        print(f"Saved video to {video_path}")
        print(f"Console errors: {len(console_errors)}")
        return 0
    finally:
        for proc in (web_proc, api_proc):
            if proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    proc.kill()


if __name__ == "__main__":
    raise SystemExit(main())
