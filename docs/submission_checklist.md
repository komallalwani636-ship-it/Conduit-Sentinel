# SLAY HACKS 2026 — Submission Checklist & Evidence Map

> **Important event note:** SLAY HACKS 2026 on Devpost ran Nov 7 – Dec 7, 2026 (judging Dec 8 – 14, winners Dec 16). This checklist maps all 7 Devpost fields and 5 judging criteria to exact repository files so the submission package is complete and ready for any reuse or late/next-cycle submission.

---

## A. Required Devpost Fields (1–7)

| # | Slay Hacks Requirement | Where Satisfied in Repo | Status |
|---|---|---|---|
| **1** | **Project name & overview** | `docs/devpost.md` (§1, Tagline, 150-Word Summary), `README.md` (first screen & §1) | Ready |
| **2** | **Problem & solution** | `docs/devpost.md` (§2), `docs/impact.md`, `README.md` (§2) | Ready |
| **3** | **AI implementation** | `src/models/rain_risk.py`, `src/models/et0.py`, `src/models/heat.py`, `src/models/anomaly.py`, `src/llm/explainer.py`, `docs/validation_report.md`, `docs/responsible_ai.md`, `docs/architecture.svg` | Ready |
| **4** | **Working demo link OR demo video** | Zero-key local demo: `scripts/start_demo.sh` / `scripts/start_demo.ps1` / `docker-compose.yml` (`http://localhost:5173/?demo=1`) | **Action needed:** Add hosted URL or video link in `docs/devpost.md` & `README.md` |
| **5** | **Screenshots** | Shot list in `docs/demo-script.md` (`01`–`07`). Built-in webview verified all 7 routes render cleanly with 0 console errors & 0 failed API calls (`?demo=1`), at ~647px pane width | **Action needed:** Save 7 full `1920x1080` PNGs to `docs/screenshots/` from your desktop browser |
| **6** | **Source code link with docs & setup** | `README.md` ("Run It in 3 Commands"), `LICENSE` (MIT), `requirements.txt`, `web/package.json` | **Action needed:** Add GitHub repo URL in `docs/devpost.md` & `README.md` after pushing |
| **7** | **2–4 minute demo video** | `docs/demo-script.md` (shot checklist), `docs/narration.txt` (~140 wpm, 3:15), `docs/captions.srt` | **Action needed:** Record 3:00–3:30 video with voiceover and add URL |

---

## B. Judging Criteria Mapping (100%)

| Criterion (Weight) | How Conduit Sentinel Satisfies It | Exact Evidence Files |
|---|---|---|
| **Innovation & Originality (25%)** | Physics-first FAO-56 ET₀ + dual rain-gauge QC (`CROSS_FAIL` > 2.0 mm) upstream of ML & LLM; numeric grounding gate with deterministic offline fallback; Kiswahili USSD/SMS simulator | `src/processing/qc.py`, `src/models/et0.py`, `src/llm/explainer.py`, `web/src/pages/FarmerDispatch.tsx`, `docs/architecture.svg` |
| **Technical Implementation (25%)** | FastAPI + React/Vite + TypeScript; strict `FRONTEND_ORIGIN` CORS, server-side env keys only, rate limiting, externalized `config/scenarios.json`; **123 pytest tests**, `tsc --noEmit` (0 errors), `vite build` clean | `src/api/main.py`, `config/scenarios.json`, `tests/` (123 passed), `docs/validation_report.md` |
| **Real-World Impact (20%)** | Focused on 3 smallholder decisions (irrigation, spray drift/wash-off, WBGT heat safety) with transparent unit assumptions and zero fabricated farmer counts | `docs/impact.md`, `src/decision/rules.py`, `web/src/pages/IrrigationPlanner.tsx`, `web/src/pages/FarmerDispatch.tsx` |
| **AI & Responsible Use (15%)** | Walk-forward ERA5 `historical_surrogate` eval (`3h PR-AUC 0.41 vs 0.31`, honest `24h` miss); 36-prompt EN/Kiswahili guardrail suite (`100%` grounding & refusal); conservative pesticide wording; explicit `demo mode: persistence baseline` & `Simulated scenario` labels | `docs/validation_report.md`, `docs/responsible_ai.md`, `models/m1_rain_risk/model_card.md`, `scripts/evaluate_rain_risk.py`, `scripts/evaluate_assistant.py`, `web/src/pages/AskSentinel.tsx` |
| **UX & Presentation (15%)** | Judge-ready first screen in `README.md`, 3-command zero-key start, `?demo=1` fallback, Simulation Studio → Ask Sentinel → Kiswahili USSD hero flow, accessible labels & keyboard focus | `README.md`, `web/src/components/ClimateSimulatorModal.tsx`, `web/src/components/NavigationBar.tsx`, `web/src/pages/LiveStation.tsx`, `web/src/index.css` |

---

## C. Remaining Manual Items Before Submitting

1. **Push branch to GitHub** (after reviewing `git log` / `git diff`) and replace `<your-repo-url>` in `README.md` and `docs/devpost.md`.
2. **Capture 7 `1920x1080` PNG screenshots** into `docs/screenshots/` following `docs/demo-script.md` (`01-dashboard-live-station.png` through `07-catchment-map.png`).
3. **Record the 3:00–3:30 demo video** using `docs/narration.txt` + `docs/demo-script.md` (attach `docs/captions.srt`), upload to YouTube/Vimeo/Loom, and paste the link into `README.md` and `docs/devpost.md`.
4. **Add team member names & roles** on the Devpost form (and optionally in `README.md`).
