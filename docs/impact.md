# Impact Framing & Transparent Assumptions

> **Honesty note:** Conduit Sentinel is currently a research/hackathon platform without a live farmer deployment or field RCT. We do **not** claim verified farmer counts, adoption numbers, or measured yield/water savings. Instead, this document states **who it is built for**, **what decisions it supports**, and an **illustrative, assumption-explicit per-hectare estimate** of avoided input loss.

---

## Target Users
- Smallholder farmers cultivating maize, beans, vegetables, or coffee near JKUAT (Juja / Kiambu County, Kenya)
- Campus farm managers and agricultural extension officers
- Water-resource officers and students studying applied agro-meteorology

---

## Decisions Enabled by Sentinel
1. **Skip unnecessary irrigation before rain** — FAO-56 ET₀ water balance flags when root-zone deficit stays above the `−20 mm` threshold or upcoming rainfall offsets demand.
2. **Avoid washed-off or drifting pesticide sprays** — Conservative spray-window warnings hold application when wind exceeds `4.0 m/s` or 3-hour rain risk exceeds `0.25` (and always direct operators to the product label and certified PPE).
3. **Protect worker safety during peak heat** — WBGT heat-stress advisories trigger shade/hydration guidance in EAT (`Africa/Nairobi`).

---

## Illustrative Per-Event Unit Economics (Hypothetical Example)

These figures are **back-of-the-envelope illustrations** to show the scale of one avoided mistake on a single smallholder plot—not measured program outcomes:

| Scenario (1 plot / event) | Mechanism | Key Explicit Assumptions |
|---|---|---|
| **1 avoided rain-washed spray** | Delay spraying until dry, low-wind window (`p_rain_3h <= 0.25`, `wind <= 4.0 m/s`) | Avoids repeating one chemical application + labor; exact cost depends heavily on crop, chemical, and plot size (must be verified locally with Kiambu extension officers). |
| **1 avoided 10 mm irrigation on 1 ha** | Hold pumping when soil balance is above `−20 mm` | `10 mm × 10,000 m² = 100 m³` (100,000 L) of water *not* pumped on that cycle, plus corresponding diesel/electric pumping energy saved. |
| **Earlier heat-stress rest break** | WBGT `High`/`Extreme` alert triggers hydration/shade | Supports occupational safety during peak daytime hours (10:00–15:00 EAT); health benefits are qualitative and require local heat-health validation. |

---

## Scaling Conditions & Reality Checks
Before claiming real-world impact at scale, four milestones are required:
1. **Live local validation:** Measure forecast precision/recall and false-alarm rates on multi-season **Conduit@Empathy** station telemetry (not only ERA5 reanalysis).
2. **Spatial coverage:** One station covers a point microclimate; Juja/Kiambu hills and river basins need multiple low-cost nodes or gridded radar/satellite fusion.
3. **Accessible telecom delivery:** Replace the in-browser USSD/SMS simulator with a pilot **Africa's Talking** integration and verify Kiswahili wording with native-speaking farmers and extension officers.
4. **Field measurement:** Run a controlled pilot season comparing farmers with vs. without Sentinel advisories to measure actual water pumped, spray repeats, and usability.
