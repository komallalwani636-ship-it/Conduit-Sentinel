"""Fetch historical hourly weather surrogate data for JKUAT from Open-Meteo Archive API.

Safety & provenance guarantees:
- Contacts ONLY `archive-api.open-meteo.com` via read-only HTTPS GET.
- Reads NO `.env` files, credentials, or files outside this repository.
- Writes ONLY inside `data/bronze/`.
- Tags every row and sidecar metadata file as `historical_surrogate` (NOT Conduit station data).
"""

from __future__ import annotations

import csv
import json
import sys
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ALLOWED_HOST = "archive-api.open-meteo.com"
REPO_ROOT = Path(__file__).resolve().parent.parent
BRONZE_DIR = REPO_ROOT / "data" / "bronze"
OUT_CSV = BRONZE_DIR / "jkuat_openmeteo_archive.csv"
OUT_META = BRONZE_DIR / "jkuat_openmeteo_archive.meta.json"

LAT = -1.096
LON = 37.014
START_DATE = "2024-12-01"
END_DATE = "2026-11-30"
HOURLY_VARS = [
    "temperature_2m",
    "relative_humidity_2m",
    "precipitation",
    "surface_pressure",
    "shortwave_radiation",
    "wind_speed_10m",
    "wind_gusts_10m",
]


def build_url() -> tuple[str, dict[str, str]]:
    params = {
        "latitude": str(LAT),
        "longitude": str(LON),
        "start_date": START_DATE,
        "end_date": END_DATE,
        "hourly": ",".join(HOURLY_VARS),
        "wind_speed_unit": "ms",
        "timezone": "UTC",
    }
    url = f"https://{ALLOWED_HOST}/v1/archive?{urllib.parse.urlencode(params)}"
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme != "https" or parsed.hostname != ALLOWED_HOST:
        raise ValueError(f"Blocked unexpected host: {parsed.hostname}")
    return url, params


def main() -> int:
    url, params = build_url()
    req = urllib.request.Request(
        url,
        headers={"User-Agent": "ConduitSentinel-Research/1.0"},
        method="GET",
    )
    print(f"Fetching read-only GET from https://{ALLOWED_HOST}/v1/archive ...")
    with urllib.request.urlopen(req, timeout=60) as resp:  # noqa: S310
        raw = json.loads(resp.read().decode("utf-8"))

    hourly = raw.get("hourly") or {}
    times = hourly.get("time") or []
    if not times:
        print("Error: response contained no hourly timestamps", file=sys.stderr)
        return 1

    BRONZE_DIR.mkdir(parents=True, exist_ok=True)
    fieldnames = ["timestamp_utc", "data_source", *HOURLY_VARS]
    with OUT_CSV.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for i, t in enumerate(times):
            row = {"timestamp_utc": f"{t}:00Z", "data_source": "historical_surrogate"}
            for var in HOURLY_VARS:
                vals = hourly.get(var) or []
                row[var] = vals[i] if i < len(vals) else ""
            writer.writerow(row)

    meta = {
        "data_source": "historical_surrogate",
        "not_conduit_station_data": True,
        "provider": "Open-Meteo Historical Weather API (ERA5 reanalysis archive)",
        "endpoint": f"https://{ALLOWED_HOST}/v1/archive",
        "query_parameters": params,
        "downloaded_at_utc": datetime.now(tz=timezone.utc).isoformat(),
        "row_count": len(times),
        "first_timestamp_utc": f"{times[0]}:00Z",
        "last_timestamp_utc": f"{times[-1]}:00Z",
        "returned_latitude": raw.get("latitude"),
        "returned_longitude": raw.get("longitude"),
        "elevation_m": raw.get("elevation"),
        "units": raw.get("hourly_units"),
    }
    OUT_META.write_text(json.dumps(meta, indent=2), encoding="utf-8")
    print(f"Saved {len(times)} hourly historical_surrogate rows to {OUT_CSV}")
    print(f"Saved provenance metadata to {OUT_META}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
