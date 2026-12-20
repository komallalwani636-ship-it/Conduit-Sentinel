# 3-Minute Demo Video Script & Screenshot Shot-List

> **Setup before recording:** Run `docker compose up --build` (or `./scripts/start_demo.ps1`) with zero API keys. Open `http://localhost:5173/?demo=1` in a clean browser window at `1920x1080` (zoom 100%).

---

## 3-Minute Video Script

### 0:00–0:30 — The Problem & Live Station Snapshot
- **Visual:** Start on `/` (**Live Station** dashboard). Point at the data-source badge (`DEMO DATA`), EAT timestamp, 3D station rig, and dual tipping-bucket rain gauges.
- **Voiceover:**
  > "Smallholder farmers near JKUAT in Juja, Kenya lose money and water when regional forecasts miss local storms, windy spray windows, and heat stress. Conduit Sentinel turns weather station telemetry into clear, bilingual farm decisions—and it works offline with zero API keys."
  > "Notice we label our data source transparently: here we're running in `DEMO DATA` mode with full QC verification across all 8 primary station sensors."

### 0:30–1:15 — Hero Flow: Simulation Studio → Storm → Advisories
- **Visual:** Click **SIMULATE** in the top bar → select **Torrential Downpour** → click **Execute & Apply to Dashboard**. Highlight `FAO-56 ET₀`, `89%` 3h rain probability, and the `rain_risk` warning advisory triggered.
- **Voiceover:**
  > "Let's stress-test the system with a Severe Storm scenario. Everything runs through the backend's documented `/simulate` presets (`simulated: true`). Immediately, 3-hour rain risk jumps to 89%, wind hits 9.2 m/s, and the Decision Engine fires a warning advisory to delay spraying and harvest drying."
- **Optional quick beat (10s):** Click **QC Cross-Fail Anomaly** to show dual rain gauges diverging (`12.5 mm` vs `0.0 mm`) flipping the live card badge to `CROSS_FAIL`—proving faulty sensors are flagged, never silently dropped. Switch back to **Storm** and click **Ask Sentinel to Explain This Scenario →**.

### 1:15–2:00 — Grounded Bilingual AI ("Ask Sentinel") + Evidence Panel
- **Visual:** On `/ask`, ask `"Je, inafaa kupulizia dawa za mimea leo?"` (Kiswahili: *Is it safe to spray pesticides today?*). Show the **Sentinel Agro-Engine · Telemetry Grounded** badge, the conservative `SITISHA` + label/PPE guidance, then expand **"Why this advice (tool evidence)"** showing `[simulation]` and exact numeric values.
- **Voiceover:**
  > "Now Ask Sentinel explains the active storm scenario in Kiswahili. It tells the farmer to hold spraying (`SITISHA`), cites the exact wind and 89% rain risk, and includes conservative safety wording—always check the product label and wear PPE."
  > "If a cloud LLM is enabled and ever hallucinates a number not present in the tool output, our numeric grounding check catches it and falls back automatically. Clicking 'Why this advice' shows every endpoint and value used."

### 2:00–2:30 — Last-Mile USSD / SMS Simulator (Kiswahili)
- **Visual:** Click **USSD / SMS** (`/dispatch`). Dial `3` (*Usalama wa Kupulizia Dawa*) on the `*384*96#` preview to show the same storm warning in Kiswahili. Click **Sikiliza Sauti (Listen)** briefly if audio capture is enabled.
- **Voiceover:**
  > "Not every farmer has a smartphone. This is our clearly labelled in-browser simulator of a `*384*96#` USSD menu and SMS preview—showing the exact same storm warning in Kiswahili with browser voice readout. Live Africa's Talking and Safaricom integration is on our roadmap."

### 2:30–3:00 — Honest AI Evaluation, Impact & What's Next
- **Visual:** Quickly pan over `docs/validation_report.md`, `docs/responsible_ai.md`, and `docs/architecture.svg` (or `/irrigation` 7-day FAO-56 planner).
- **Voiceover:**
  > "We evaluated honestly with LightGBM 4.3.0: on 17,520 hours of Open-Meteo ERA5 `historical_surrogate` data for JKUAT, our 3-hour model beats rolling persistence (`PR-AUC 0.413 vs 0.315`, `Brier 0.054 vs 0.064`), while persistence still leads at 24 hours—pointing clearly to adding NWP probabilities next. All 121 tests pass, and our 36-prompt EN/Kiswahili eval hits 100% grounding and out-of-scope refusal. Next steps: live Conduit history ingestion, native-speaker Kiswahili review, and Africa's Talking pilot deployment."

---

## Shot-by-Shot Recording Checklist (3:00–3:30)

Use [`docs/narration.txt`](narration.txt) as your voiceover script (~140 wpm) and [`docs/captions.srt`](captions.srt) for subtitles.

- [ ] **0:00–0:30 (`/`):** Show `DEMO DATA` badge, `Model: demo mode: persistence baseline`, dual rain gauges, and 3D station rig. State the 3 farmer decisions (irrigate, spray, heat).
- [ ] **0:30–1:15 (Simulation Studio):** Click **SIMULATE** → **Torrential Downpour** → **Execute & Apply to Dashboard**. Say out loud that scenarios are simulated (`simulated: true`). Show `89%` 3h rain risk and warning advisory. Optionally flash **QC Cross-Fail Anomaly** (`CROSS_FAIL`), then switch back to **Torrential Downpour** and click **Ask Sentinel to Explain This Scenario →**.
- [ ] **1:15–2:00 (`/ask`):** Ask `"Je, inafaa kupulizia dawa za mimea leo?"`. Point to the **`Simulated scenario`** badge, `SITISHA` + label/PPE wording, and expand **"Why this advice (tool evidence)"**.
- [ ] **2:00–2:35 (`/dispatch`):** Click **Key 3** on the `*384*96#` USSD simulator to show `SITISHA` in Kiswahili alongside the SMS preview (and note Africa's Talking is roadmap).
- [ ] **2:35–3:15 (`docs/validation_report.md` & `docs/responsible_ai.md`):** Show `3h PR-AUC 0.41 vs 0.31` on ERA5 surrogate, note `24h` does not beat persistence, and highlight `100%` grounding/refusal (36 prompts) and `123` passing tests.

---

## Screenshot Shot-List (Save 1920x1080 PNGs to `docs/screenshots/`)

1. `01-dashboard-live-station.png` — `/` showing data-source badge, 3D station rig, sensor cards, and QC indicators.
2. `02-simulation-storm.png` — **Simulation Studio** modal after executing **Torrential Downpour** with advisories and next-step CTAs visible.
3. `03-simulation-sensor-fault.png` — `/` during **QC Cross-Fail Anomaly** showing `CROSS_FAIL` badge and `Δ 12.5 mm`.
4. `04-ask-sentinel-swahili-evidence.png` — `/ask` showing Kiswahili storm answer with **"Why this advice (tool evidence)"** expanded.
5. `05-ussd-simulator-swahili.png` — `/dispatch` showing clearly labelled simulated `*384*96#` menu on Screen 3 (`SITISHA`) + SMS preview.
6. `06-irrigation-planner.png` — `/irrigation` showing crop/stage selector and 7-day FAO-56 bar chart.
7. `07-catchment-map.png` — `/map` showing the Leaflet JKUAT/Juja catchment view.
