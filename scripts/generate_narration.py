"""Generate timestamp-aligned narration audio (edge-tts) and captions.srt from docs/demo/timeline.json.

Uses a clearly synthetic neural TTS voice (en-US-JennyNeural via edge-tts) and
places each narration segment at its matching scaled video timestamp (0.52x PTS -> ~3m14s).
"""

from __future__ import annotations

import asyncio
import json
import subprocess
import sys
from pathlib import Path

import edge_tts

REPO_ROOT = Path(__file__).resolve().parent.parent
DEMO_DIR = REPO_ROOT / "docs" / "demo"
TIMELINE_JSON = DEMO_DIR / "timeline.json"
VOICE = "en-US-JennyNeural"
PTS_SCALE = 0.52

SEGMENTS = [
    (
        0.0,
        "Every morning at dawn, a smallholder farmer in Juja, Kenya faces three expensive decisions: "
        "should I irrigate today, is it safe to spray pesticides, and is it too hot for field workers? "
        "Regional forecasts miss localized storms. Conduit Sentinel turns JKUAT weather station telemetry "
        "into clear, auditable farm decisions, running completely offline with zero API keys.",
    ),
    (
        26.5,
        "Here on the Live Station dashboard, we label our data source honestly: we are in DEMO DATA mode, "
        "serving a deterministic persistence baseline with automated dual rain-gauge quality control across all eight sensors.",
    ),
    (
        53.0,
        "Now let's stress-test a severe weather event in Simulation Studio. "
        "Note that these scenarios are simulated—loaded from documented presets and tagged simulated true, "
        "never live station readings. Selecting Torrential Downpour jumps 3-hour rain risk to 89 percent "
        "and fires a warning advisory to delay spraying and harvest drying.",
    ),
    (
        76.0,
        "Watch what happens when I switch to QC Cross-Fail Anomaly: when the two rain gauges diverge by 12.5 millimeters, "
        "Sentinel flags CROSS_FAIL on the Precipitation card instead of silently dropping bad sensor data.",
    ),
    (
        128.0,
        "Let's re-apply the Storm scenario and ask our bilingual assistant to explain it. "
        "In Kiswahili, I ask: Je, inafaa kupulizia dawa za mimea leo? "
        "Notice the Simulated scenario badge and conservative advice: SITISHA—hold spraying—citing 89 percent rain risk, "
        "9.2 meters per second wind, the product label, and PPE. "
        "Every cloud LLM reply passes a numeric grounding gate with deterministic fallback, and expanding Why this advice shows the exact tool evidence.",
    ),
    (
        152.5,
        "On the Alerts feed, active advisories appear with East Africa Time windows. "
        "Next, in Farmer Dispatch, our clearly labelled in-browser simulator previews a star-384-star-96-hash USSD menu and SMS stream. "
        "Pressing Key 3 shows the exact same storm warning in Kiswahili—SITISHA. Live Africa's Talking integration is on our roadmap.",
    ),
    (
        170.5,
        "The Irrigation Planner computes 7-day FAO-56 Penman-Monteith crop water balance, "
        "and the Catchment Map visualizes JKUAT and surrounding Juja farming sectors.",
    ),
    (
        185.0,
        "Finally, we evaluate honestly: on 17,520 hours of ERA5 historical surrogate data, "
        "our 3-hour LightGBM model beats persistence with 0.41 PR-AUC versus 0.31, while 24-hour does not beat persistence. "
        "Our 36-prompt guardrail suite hits 100 percent grounding and refusal, with 123 passing tests. Thank you.",
    ),
]


def fmt_srt_ts(seconds: float) -> str:
    ms_total = int(round(seconds * 1000))
    hrs, rem = divmod(ms_total, 3_600_000)
    mins, rem = divmod(rem, 60_000)
    secs, ms = divmod(rem, 1000)
    return f"{hrs:02d}:{mins:02d}:{secs:02d},{ms:03d}"


async def synth_all(ffmpeg_exe: str) -> None:
    DEMO_DIR.mkdir(parents=True, exist_ok=True)
    clips: list[tuple[float, Path]] = []

    for idx, (start_s, text) in enumerate(SEGMENTS, start=1):
        mp3_path = DEMO_DIR / f"_seg_{idx:02d}.mp3"
        comm = edge_tts.Communicate(text, VOICE, rate="+2%")
        await comm.save(str(mp3_path))
        clips.append((start_s, mp3_path))
        print(f"Synthesized segment {idx}/{len(SEGMENTS)} -> {mp3_path.name}")

    # Build ffmpeg adelay + amix graph to align each clip to its exact timestamp
    inputs: list[str] = []
    filters: list[str] = []
    labels: list[str] = []
    for i, (start_s, path) in enumerate(clips):
        inputs.extend(["-i", str(path)])
        delay_ms = int(round(start_s * 1000))
        lbl = f"a{i}"
        filters.append(f"[{i}:a]adelay={delay_ms}|{delay_ms}[{lbl}]")
        labels.append(f"[{lbl}]")

    mix_in = "".join(labels)
    filters.append(f"{mix_in}amix=inputs={len(clips)}:normalize=0[out]")
    filter_complex = ";".join(filters)

    out_wav = DEMO_DIR / "narration.wav"
    cmd = [
        ffmpeg_exe,
        "-y",
        *inputs,
        "-filter_complex",
        filter_complex,
        "-map",
        "[out]",
        "-ar",
        "44100",
        "-ac",
        "2",
        str(out_wav),
    ]
    subprocess.run(cmd, check=True)
    print(f"Mixed narration audio -> {out_wav}")

    # Write matched narration.txt and captions.srt
    nar_lines = [
        f"# Conduit Sentinel — Matched Demo Narration (~140 wpm, synthetic {VOICE})\n",
        f"# Aligned to docs/demo/timeline.json (PTS scale {PTS_SCALE}x -> ~194s)\n",
    ]
    srt_lines: list[str] = []
    for i, (start_s, text) in enumerate(SEGMENTS):
        end_s = SEGMENTS[i + 1][0] - 0.3 if i + 1 < len(SEGMENTS) else 194.4
        nar_lines.append(f"\n[{start_s:05.1f}s - {end_s:05.1f}s]\n{text}\n")
        srt_lines.append(f"{i + 1}\n{fmt_srt_ts(start_s)} --> {fmt_srt_ts(end_s)}\n{text}\n")

    (DEMO_DIR / "narration.txt").write_text("".join(nar_lines), encoding="utf-8")
    (DEMO_DIR / "captions.srt").write_text("\n".join(srt_lines), encoding="utf-8")
    (REPO_ROOT / "docs" / "narration.txt").write_text("".join(nar_lines), encoding="utf-8")
    (REPO_ROOT / "docs" / "captions.srt").write_text("\n".join(srt_lines), encoding="utf-8")


def main() -> int:
    if len(sys.argv) < 2:
        print("Usage: generate_narration.py <path-to-ffmpeg.exe>", file=sys.stderr)
        return 1
    if not TIMELINE_JSON.exists():
        print(f"Missing {TIMELINE_JSON}", file=sys.stderr)
        return 1
    _ = json.loads(TIMELINE_JSON.read_text(encoding="utf-8"))
    asyncio.run(synth_all(sys.argv[1]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
