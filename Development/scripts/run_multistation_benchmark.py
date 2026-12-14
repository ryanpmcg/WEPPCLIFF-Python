"""Fetch stratified US ASOS stations and benchmark MICE vs PHIGI."""

from __future__ import annotations

import argparse
import contextlib
import csv
import io
import json
import math
import statistics
import sys
import time
import warnings
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor, as_completed
from datetime import datetime
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from scipy.stats import wilcoxon  # noqa: E402

from Source.args import assign_empty_args  # noqa: E402
from Source.config import WeppcliffConfig, set_config  # noqa: E402
from Source.phigi.fair_compare import (  # noqa: E402
    CompareScenario,
    _group_precip_by_day,
    apply_holdout_plan,
    build_holdout_plan,
    build_pre_gapfill_data,
    capture_truth_snapshot,
    deep_copy_data,
    run_gapfill_engine,
    score_engine,
)
from Source.phigi.l1_priors import load_default_priors  # noqa: E402
from Source.weppcliff_impute.ei_validate import i30_proxy  # noqa: E402

UA = "WEPPCLIFF-MultiStationBench/2.1"
US_NETWORKS = (
    "AL", "AK", "AZ", "AR", "CA", "CO", "CT", "DE", "FL", "GA", "HI", "ID", "IL",
    "IN", "IA", "KS", "KY", "LA", "ME", "MD", "MA", "MI", "MN", "MS", "MO", "MT",
    "NE", "NV", "NH", "NJ", "NM", "NY", "NC", "ND", "OH", "OK", "OR", "PA", "RI",
    "SC", "SD", "TN", "TX", "UT", "VT", "VA", "WA", "WV", "WI", "WY", "PR",
)
DIVERSE_STATES = frozenset(
    {"AK", "CA", "TX", "HI", "FL", "AZ", "CO", "MT", "NM", "WA", "NY", "IA", "PR"}
)
KOPPEN_GROUPS = ("A", "B", "C", "D", "E")
DATE_START = "2019-01-01"
DATE_END = "2023-12-31"
PER_STATE_CAP = 6
ENGINES = (("mice", "legacy"), ("phigi", "phigi"))
SHORT_SCENARIO = {"holdout_random": "rand", "seasonal_gap": "seasonal"}
LOWER_METRICS = (
    "rmse_min", "rmse_max", "rmse_sorad", "rmse_wvel", "rmse_wdir", "rmse_dp", "elapsed_s",
)
ABS_METRICS = ("dep_rel_bias", "i30_rel_bias", "p90_i30_rel_bias")
ABS1_METRICS = ("mass_ratio",)
HIGHER_METRICS = ("event_acc",)
INFO_METRICS = (
    "wet_true", "wet_pred", "mean_i30_true", "mean_i30_pred",
    "p90_i30_true", "p90_i30_pred", "temp_order_violations",
)
ALL_METRICS = LOWER_METRICS + ABS1_METRICS + ABS_METRICS + HIGHER_METRICS + INFO_METRICS
WIN_MODE = {
    **{name: "lower" for name in LOWER_METRICS},
    **{name: "abs1" for name in ABS1_METRICS},
    **{name: "abs" for name in ABS_METRICS},
    **{name: "higher" for name in HIGHER_METRICS},
}
CSV_HEADER = (
    "DT_1", "PRECIP", "DT_3", "MAX_TEMP", "MIN_TEMP", "SO_RAD", "W_VEL", "W_DIR",
    "DP_TEMP", "STATION", "LAT", "LON", "ELEV",
)


def _http_bytes(url: str, timeout: float, retries: int, retry_http: set[int] | None) -> bytes:
    last: Exception | None = None
    for attempt in range(retries + 1):
        try:
            request = Request(url, headers={"User-Agent": UA, "Accept": "application/json,text/csv,*/*"})
            with urlopen(request, timeout=timeout) as response:
                return response.read()
        except HTTPError as exc:
            last = exc
            if retry_http is not None and exc.code not in retry_http:
                raise
            if attempt >= retries:
                raise
            time.sleep(2.0 * (2**attempt) if exc.code in (429, 503) else 0.7 * (attempt + 1))
            continue
        except (URLError, TimeoutError, OSError) as exc:
            last = exc
            if attempt >= retries:
                raise
        time.sleep(0.7 * (attempt + 1))
    raise RuntimeError(f"request failed: {last}")


def _fmt_ts(raw: str) -> str:
    text = raw.strip()
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M"):
        try:
            return datetime.strptime(text, fmt).strftime("%Y-%m-%d %H:%M:%S")
        except ValueError:
            continue
    raise ValueError(f"unrecognized timestamp {raw!r}")


def _finite(value: object) -> float | None:
    if value is None or value == "":
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(number):
        return None
    return number


def _fnum(value: float, digits: int = 4) -> str:
    return f"{value:.{digits}f}"


def _dist2(lat_a: float, lon_a: float, lat_b: float, lon_b: float) -> float:
    return (lat_a - lat_b) ** 2 + (lon_a - lon_b) ** 2


def _load_state_stations(state: str) -> list[dict[str, object]]:
    url = f"https://mesonet.agron.iastate.edu/geojson/network/{state}_ASOS.geojson"
    payload = json.loads(_http_bytes(url, timeout=25.0, retries=2, retry_http=None))
    stations: list[dict[str, object]] = []
    for feature in payload.get("features", []):
        props = feature.get("properties") or {}
        geom = feature.get("geometry") or {}
        coords = geom.get("coordinates") or []
        sid = str(props.get("sid") or "").strip()
        if len(coords) < 2 or not sid or not (sid.isalpha() and len(sid) in (3, 4)):
            continue
        lon = _finite(coords[0])
        lat = _finite(coords[1])
        elev = _finite(props.get("elevation", 0.0) or 0.0)
        if lat is None or lon is None or elev is None:
            continue
        if not (-90.0 <= lat <= 90.0 and -180.0 <= lon <= 180.0 and elev > -100.0):
            continue
        stations.append(
            {
                "stid": str(props["sid"]),
                "state": state,
                "lat": lat,
                "lon": lon,
                "elev_m": elev,
            }
        )
    return stations


def _farthest_point(stations: list[dict[str, object]], k: int) -> list[dict[str, object]]:
    if len(stations) <= k:
        return list(stations)
    clat = statistics.fmean(float(s["lat"]) for s in stations)
    clon = statistics.fmean(float(s["lon"]) for s in stations)
    remaining = list(stations)
    first = min(
        remaining,
        key=lambda s: _dist2(float(s["lat"]), float(s["lon"]), clat, clon),
    )
    chosen = [first]
    remaining.remove(first)
    while remaining and len(chosen) < k:
        nxt = max(
            remaining,
            key=lambda s: min(
                _dist2(float(s["lat"]), float(s["lon"]), float(c["lat"]), float(c["lon"]))
                for c in chosen
            ),
        )
        chosen.append(nxt)
        remaining.remove(nxt)
    return chosen


def _allocate_quotas(
    pools: dict[str, list[dict[str, object]]], target: int
) -> list[dict[str, object]]:
    states = [st for st in US_NETWORKS if pools.get(st)]
    total = sum(len(pools[st]) for st in states)
    if total <= target:
        return [stn for st in states for stn in pools[st]]
    weights = {st: (3.0 if st in DIVERSE_STATES else 1.0) for st in states}
    weight_sum = sum(weights.values())
    exact = {st: target * weights[st] / weight_sum for st in states}
    quota = {st: min(len(pools[st]), int(math.floor(exact[st]))) for st in states}
    left = target - sum(quota.values())
    order = sorted(states, key=lambda st: (exact[st] - math.floor(exact[st]), weights[st]), reverse=True)
    while left > 0:
        progressed = False
        for st in order:
            if quota[st] < len(pools[st]):
                quota[st] += 1
                left -= 1
                progressed = True
                if left <= 0:
                    break
        if not progressed:
            break
    return [stn for st in states for stn in pools[st][: quota[st]]]


def _breakpoint_rows(raw: list[tuple[str, float]]) -> list[tuple[str, float]]:
    ordered = sorted(raw, key=lambda item: item[0])
    kept: list[tuple[str, float]] = []
    for index, (ts, amount) in enumerate(ordered):
        if amount <= 0.0:
            continue
        if index > 0 and ordered[index - 1][1] == 0.0:
            starter = ordered[index - 1]
            if not kept or kept[-1][0] != starter[0]:
                kept.append((starter[0], 0.0))
        kept.append((ts, amount))
    return kept


def _download_precip_batch(batch: list[dict[str, object]]) -> list[dict[str, object]]:
    by_stid = {str(s["stid"]): s for s in batch}
    q = "&".join(f"station={stid}" for stid in by_stid)
    url = (
        "https://mesonet.agron.iastate.edu/cgi-bin/request/asos.py"
        f"?{q}&data=p01m&year1=2019&month1=1&day1=1"
        "&year2=2023&month2=12&day2=31&tz=Etc%2FUTC&format=onlycomma"
        "&latlon=no&elev=no&missing=M&trace=0.0001&direct=no"
        "&report_type=3&report_type=4"
    )
    try:
        text = _http_bytes(url, timeout=120.0, retries=3, retry_http={429, 500, 502, 503, 504}).decode("utf-8", "replace")
    except (HTTPError, URLError, TimeoutError, OSError) as exc:
        print(f"precip batch fail ({len(batch)} stns): {exc}", flush=True)
        return []
    grouped: dict[str, list[tuple[str, float]]] = {stid: [] for stid in by_stid}
    for row in csv.DictReader(io.StringIO(text)):
        stid = (row.get("station") or "").strip()
        if stid not in grouped:
            continue
        amount = _finite(row.get("p01m"))
        valid = (row.get("valid") or "").strip()
        if amount is None or amount < 0.0 or not valid:
            continue
        try:
            ts = _fmt_ts(valid)
        except ValueError:
            continue
        grouped[stid].append((ts, amount))
    accepted: list[dict[str, object]] = []
    for stid, station in by_stid.items():
        raw = grouped.get(stid, [])
        wet_years = {ts[:4] for ts, amount in raw if amount > 0.0}
        wet_days = {ts[:10] for ts, amount in raw if amount > 0.0}
        if not {"2019", "2023"} <= wet_years or len(wet_days) < 30:
            continue
        rows = _breakpoint_rows(raw)
        wet_total = sum(amount for _, amount in rows if amount > 0.0)
        enriched = dict(station)
        enriched["precip_rows"] = rows
        enriched["n_wet_rows"] = sum(1 for _, amount in rows if amount > 0.0)
        enriched["annual_precip_mm"] = wet_total / 5.0
        enriched["monthly_precip"] = _monthly_from_precip(rows)
        accepted.append(enriched)
    return accepted


def _download_precip(station: dict[str, object]) -> dict[str, object] | None:
    stid = str(station["stid"])
    url = (
        "https://mesonet.agron.iastate.edu/cgi-bin/request/asos.py"
        f"?station={stid}&data=p01m&year1=2019&month1=1&day1=1"
        "&year2=2023&month2=12&day2=31&tz=Etc%2FUTC&format=onlycomma"
        "&latlon=no&elev=no&missing=M&trace=0.0001&direct=no"
        "&report_type=3&report_type=4"
    )
    try:
        text = _http_bytes(url, timeout=90.0, retries=2, retry_http=None).decode("utf-8", "replace")
    except (HTTPError, URLError, TimeoutError, OSError) as exc:
        print(f"precip fail {stid}: {exc}", flush=True)
        return None
    raw: list[tuple[str, float]] = []
    reader = csv.DictReader(io.StringIO(text))
    for row in reader:
        amount = _finite(row.get("p01m"))
        valid = (row.get("valid") or "").strip()
        if amount is None or amount < 0.0 or not valid:
            continue
        try:
            ts = _fmt_ts(valid)
        except ValueError:
            continue
        raw.append((ts, amount))
    wet_years = {ts[:4] for ts, amount in raw if amount > 0.0}
    wet_days = {ts[:10] for ts, amount in raw if amount > 0.0}
    if not {"2019", "2023"} <= wet_years or len(wet_days) < 40:
        print(f"precip reject {stid}: years={sorted(wet_years)} wet_days={len(wet_days)}", flush=True)
        return None
    rows = _breakpoint_rows(raw)
    wet_total = sum(amount for _, amount in rows if amount > 0.0)
    enriched = dict(station)
    enriched["precip_rows"] = rows
    enriched["n_wet_rows"] = sum(1 for _, amount in rows if amount > 0.0)
    enriched["annual_precip_mm"] = wet_total / 5.0
    enriched["monthly_precip"] = _monthly_from_precip(rows)
    return enriched


def _monthly_from_precip(rows: list[tuple[str, float]]) -> list[float]:
    totals = [0.0] * 12
    for ts, amount in rows:
        if amount > 0.0:
            totals[int(ts[5:7]) - 1] += amount
    return [value / 5.0 for value in totals]


def _open_meteo_url(stations: list[dict[str, object]]) -> str:
    lats = ",".join(f"{float(s['lat']):.6f}" for s in stations)
    lons = ",".join(f"{float(s['lon']):.6f}" for s in stations)
    return (
        "https://archive-api.open-meteo.com/v1/archive"
        f"?latitude={lats}&longitude={lons}&start_date={DATE_START}&end_date={DATE_END}"
        "&daily=temperature_2m_max,temperature_2m_min,shortwave_radiation_sum,"
        "wind_speed_10m_mean,wind_direction_10m_dominant,dew_point_2m_mean"
        "&wind_speed_unit=ms&timezone=UTC"
    )


def _climate_blocks(payload: object, expected: int) -> list[dict[str, object]]:
    if isinstance(payload, dict) and "daily" in payload:
        return [payload]
    if isinstance(payload, list):
        return [block for block in payload if isinstance(block, dict)]
    if isinstance(payload, dict):
        raise RuntimeError(str(payload.get("reason") or payload))
    raise RuntimeError(f"unexpected Open-Meteo payload for n={expected}")


def _daily_rows(block: dict[str, object]) -> tuple[list[tuple[str, float, float, float, float, float, float]], list[float]]:
    daily = block.get("daily")
    if not isinstance(daily, dict):
        raise RuntimeError("Open-Meteo block missing daily")
    times = daily.get("time") or []
    tmax = daily.get("temperature_2m_max") or []
    tmin = daily.get("temperature_2m_min") or []
    sw = daily.get("shortwave_radiation_sum") or []
    wvel = daily.get("wind_speed_10m_mean") or []
    wdir = daily.get("wind_direction_10m_dominant") or []
    dew = daily.get("dew_point_2m_mean") or []
    rows: list[tuple[str, float, float, float, float, float, float]] = []
    month_temp: dict[int, list[float]] = {month: [] for month in range(1, 13)}
    for ts, tx, tn, rad, wv, wd, dp in zip(times, tmax, tmin, sw, wvel, wdir, dew, strict=True):
        vals = [_finite(tx), _finite(tn), _finite(rad), _finite(wv), _finite(wd), _finite(dp)]
        if any(v is None for v in vals):
            continue
        tx_f, tn_f, rad_f, wv_f, wd_f, dp_f = (float(v) for v in vals)
        wm2 = rad_f * 1e6 / 86400.0
        day = str(ts)[:10]
        rows.append((f"{day} 00:00:00", tx_f, tn_f, wm2, wv_f, wd_f, dp_f))
        month_temp[int(day[5:7])].append(0.5 * (tx_f + tn_f))
    monthly = [
        statistics.fmean(month_temp[month]) if month_temp[month] else float("nan")
        for month in range(1, 13)
    ]
    return rows, monthly


def _fetch_nasa_power_one(station: dict[str, object]) -> tuple[str, list, list[float]] | None:
    stid = str(station["stid"])
    lat = float(station["lat"])
    lon = float(station["lon"])
    url = (
        "https://power.larc.nasa.gov/api/temporal/daily/point"
        "?parameters=T2M_MAX,T2M_MIN,ALLSKY_SFC_SW_DWN,WS10M,WD10M,T2MDEW"
        f"&community=AG&longitude={lon:.4f}&latitude={lat:.4f}"
        "&start=20190101&end=20231231&format=JSON"
    )
    try:
        raw = _http_bytes(url, timeout=45.0, retries=3, retry_http={429, 500, 502, 503, 504})
        params = json.loads(raw.decode("utf-8"))["properties"]["parameter"]
    except Exception as exc:
        print(f"nasa-power fail {stid}: {exc}", flush=True)
        return None
    tmax_m = params.get("T2M_MAX", {})
    tmin_m = params.get("T2M_MIN", {})
    rad_m = params.get("ALLSKY_SFC_SW_DWN", {})
    wvel_m = params.get("WS10M", {})
    wdir_m = params.get("WD10M", {})
    dew_m = params.get("T2MDEW", {})
    rows: list[tuple[str, float, float, float, float, float, float]] = []
    month_temp: dict[int, list[float]] = {month: [] for month in range(1, 13)}
    for ymd in sorted(tmax_m.keys()):
        vals = [
            _finite(tmax_m.get(ymd)), _finite(tmin_m.get(ymd)), _finite(rad_m.get(ymd)),
            _finite(wvel_m.get(ymd)), _finite(wdir_m.get(ymd)), _finite(dew_m.get(ymd)),
        ]
        if any(v is None or float(v) <= -900.0 for v in vals):
            continue
        tx_f, tn_f, rad_f, wv_f, wd_f, dp_f = (float(v) for v in vals)
        wm2 = max(0.0, rad_f) * 1e6 / 86400.0
        dt3 = f"{ymd[:4]}-{ymd[4:6]}-{ymd[6:8]} 00:00:00"
        rows.append((dt3, tx_f, tn_f, wm2, max(0.0, wv_f), wd_f % 360.0, dp_f))
        month_temp[int(ymd[4:6])].append(0.5 * (tx_f + tn_f))
    monthly = [
        statistics.fmean(month_temp[month]) if month_temp[month] else float("nan")
        for month in range(1, 13)
    ]
    return stid, rows, monthly


def _fetch_climate(stations: list[dict[str, object]]) -> dict[str, tuple[list, list[float]]]:
    if not stations:
        return {}
    out: dict[str, tuple[list, list[float]]] = {}
    with ThreadPoolExecutor(max_workers=5) as pool:
        for res in pool.map(_fetch_nasa_power_one, stations):
            if res is not None:
                stid, rows, monthly = res
                out[stid] = (rows, monthly)
    return out


def _koppen(monthly_t: list[float], monthly_p: list[float]) -> tuple[str, str]:
    temps = [t for t in monthly_t if math.isfinite(t)]
    if len(temps) < 12 or len(monthly_p) != 12:
        return "NA", "?"
    ann_t = statistics.fmean(monthly_t)
    ann_p = sum(monthly_p)
    t_cold = min(monthly_t)
    t_hot = max(monthly_t)
    summer = sum(monthly_p[3:9])
    winter = ann_p - summer
    if ann_p > 0.0 and summer >= 0.7 * ann_p:
        thresh = 20.0 * ann_t + 280.0
    elif ann_p > 0.0 and winter >= 0.7 * ann_p:
        thresh = 20.0 * ann_t
    else:
        thresh = 20.0 * ann_t + 140.0
    if ann_p < thresh:
        zone = "BW" if ann_p < thresh / 2.0 else "BS"
        zone += "h" if ann_t >= 18.0 else "k"
        return zone, "B"
    if t_hot < 10.0:
        return ("EF" if t_hot < 0.0 else "ET"), "E"
    if t_cold >= 18.0:
        dry = min(monthly_p)
        if dry >= 60.0:
            return "Af", "A"
        if dry >= 100.0 - ann_p / 25.0:
            return "Am", "A"
        return "Aw", "A"
    prefix = "C" if t_cold >= 0.0 else "D"
    p_s_min = min(monthly_p[3:9])
    p_w_min = min(monthly_p[:3] + monthly_p[9:])
    p_s_max = max(monthly_p[3:9])
    p_w_max = max(monthly_p[:3] + monthly_p[9:])
    if p_s_min < 30.0 and p_s_min < p_w_max / 3.0:
        second = "s"
    elif p_s_max > 0.0 and p_w_min < p_s_max / 10.0:
        second = "w"
    else:
        second = "f"
    warm_months = sum(1 for temp in monthly_t if temp >= 10.0)
    if t_hot >= 22.0:
        third = "a"
    elif warm_months >= 4:
        third = "b"
    elif t_cold > -38.0:
        third = "c"
    else:
        third = "d"
    return f"{prefix}{second}{third}", prefix


def _write_station_csv(
    path: Path,
    precip: list[tuple[str, float]],
    climate: list[tuple[str, float, float, float, float, float, float]],
    stid: str,
    lat: float,
    lon: float,
    elev: float,
) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    width = max(len(precip), len(climate))
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle, lineterminator="\n")
        writer.writerow(CSV_HEADER)
        for index in range(width):
            if index < len(precip):
                dt1, amount = precip[index]
                precip_cells = [dt1, _fnum(amount, 4)]
            else:
                precip_cells = ["", ""]
            if index < len(climate):
                dt3, tmax, tmin, srad, wvel, wdir, dew = climate[index]
                climate_cells = [
                    dt3, _fnum(tmax, 2), _fnum(tmin, 2), _fnum(srad, 3),
                    _fnum(wvel, 3), _fnum(wdir, 2), _fnum(dew, 2),
                ]
            else:
                climate_cells = ["", "", "", "", "", "", ""]
            if index == 0:
                meta = [stid, _fnum(lat, 6), _fnum(lon, 6), _fnum(elev, 2)]
            else:
                meta = ["", "", "", ""]
            writer.writerow([*precip_cells, *climate_cells, *meta])


def _read_cached_station(path: Path, state: str) -> dict[str, object] | None:
    with path.open(newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        precip: list[tuple[str, float]] = []
        climate: list[tuple[str, float, float, float, float, float, float]] = []
        stid = lat = lon = elev = None
        for row in reader:
            if stid is None and (row.get("STATION") or "").strip():
                stid = row["STATION"].strip()
                lat = _finite(row.get("LAT"))
                lon = _finite(row.get("LON"))
                elev = _finite(row.get("ELEV"))
            if (row.get("DT_1") or "").strip() and _finite(row.get("PRECIP")) is not None:
                precip.append((_fmt_ts(row["DT_1"]), float(row["PRECIP"])))
            clim_vals = [
                _finite(row.get("MAX_TEMP")), _finite(row.get("MIN_TEMP")),
                _finite(row.get("SO_RAD")), _finite(row.get("W_VEL")),
                _finite(row.get("W_DIR")), _finite(row.get("DP_TEMP")),
            ]
            if (row.get("DT_3") or "").strip() and all(v is not None for v in clim_vals):
                tx, tn, rad, wv, wd, dp = (float(v) for v in clim_vals)
                climate.append((row["DT_3"].strip(), tx, tn, rad, wv, wd, dp))
    if not stid or lat is None or lon is None or elev is None or not precip or not climate:
        return None
    month_temp: dict[int, list[float]] = {month: [] for month in range(1, 13)}
    for dt3, tmax, tmin, *_rest in climate:
        month_temp[int(dt3[5:7])].append(0.5 * (tmax + tmin))
    monthly_t = [
        statistics.fmean(month_temp[month]) if month_temp[month] else float("nan")
        for month in range(1, 13)
    ]
    monthly_p = _monthly_from_precip(precip)
    zone, group = _koppen(monthly_t, monthly_p)
    wet_total = sum(amount for _, amount in precip if amount > 0.0)
    return {
        "station_key": f"{state}_{stid}",
        "stid": stid,
        "state": state,
        "lat": lat,
        "lon": lon,
        "elev_m": elev,
        "koppen_zone": zone,
        "koppen_group": group,
        "csv_path": str(path),
        "n_wet_rows": sum(1 for _, amount in precip if amount > 0.0),
        "annual_precip_mm": wet_total / 5.0,
    }


def _entry_from_download(
    station: dict[str, object],
    climate_rows: list[tuple[str, float, float, float, float, float, float]],
    monthly_t: list[float],
    csv_path: Path,
) -> dict[str, object]:
    zone, group = _koppen(monthly_t, list(station["monthly_precip"]))
    return {
        "station_key": f"{station['state']}_{station['stid']}",
        "stid": station["stid"],
        "state": station["state"],
        "lat": station["lat"],
        "lon": station["lon"],
        "elev_m": station["elev_m"],
        "koppen_zone": zone,
        "koppen_group": group,
        "csv_path": str(csv_path),
        "n_wet_rows": station["n_wet_rows"],
        "annual_precip_mm": station["annual_precip_mm"],
        "precip_rows": station["precip_rows"],
        "climate_rows": climate_rows,
    }


def fetch_stations(args: argparse.Namespace) -> None:
    data_dir = Path(args.data_dir)
    if not data_dir.is_absolute():
        data_dir = REPO_ROOT / data_dir
    data_dir.mkdir(parents=True, exist_ok=True)
    print(f"discovering ASOS networks ({len(US_NETWORKS)} states)", flush=True)
    by_state: dict[str, list[dict[str, object]]] = {}
    with ThreadPoolExecutor(max_workers=10) as pool:
        futures = {pool.submit(_load_state_stations, state): state for state in US_NETWORKS}
        for future in as_completed(futures):
            state = futures[future]
            try:
                found = future.result()
            except Exception as exc:
                print(f"network fail {state}: {exc}", flush=True)
                continue
            by_state[state] = found
            print(f"  {state}: {len(found)} stations", flush=True)
    pools = {state: _farthest_point(rows, PER_STATE_CAP) for state, rows in by_state.items() if rows}
    selected = _allocate_quotas(pools, args.target_stations)
    print(f"selected {len(selected)} stations", flush=True)

    pending = []
    cached_entries: list[dict[str, object]] = []
    for station in selected:
        csv_path = data_dir / f"{station['state']}_{station['stid']}.csv"
        if csv_path.exists():
            cached = _read_cached_station(csv_path, str(station["state"]))
            if cached is not None:
                cached_entries.append(cached)
                continue
        pending.append(station)
    print(f"cached {len(cached_entries)}; downloading {len(pending)}", flush=True)

    climate_ok: list[dict[str, object]] = []
    for start in range(0, len(pending), 10):
        batch = pending[start : start + 10]
        if start:
            time.sleep(1.0)
        got = _download_precip_batch(batch)
        climates = _fetch_climate(got)
        written_here = 0
        for station in got:
            packed = climates.get(str(station["stid"]))
            if not packed:
                continue
            rows, monthly_t = packed
            if len(rows) < 1500 or not all(math.isfinite(t) for t in monthly_t):
                print(f"climate reject {station['stid']}: days={len(rows)}", flush=True)
                continue
            csv_path = data_dir / f"{station['state']}_{station['stid']}.csv"
            _write_station_csv(
                csv_path,
                list(station["precip_rows"]),
                rows,
                str(station["stid"]),
                float(station["lat"]),
                float(station["lon"]),
                float(station["elev_m"]),
            )
            entry = _entry_from_download(station, rows, monthly_t, csv_path)
            entry.pop("precip_rows", None)
            entry.pop("climate_rows", None)
            climate_ok.append(entry)
            written_here += 1
        print(
            f"  batch {start // 10 + 1}/{(len(pending) + 9) // 10}: "
            f"precip={len(got)}/{len(batch)} wrote={written_here} (total_cached={len(cached_entries) + len(climate_ok)})",
            flush=True,
        )
    manifest = cached_entries + climate_ok
    manifest.sort(key=lambda item: str(item["station_key"]))
    (data_dir / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    groups: dict[str, int] = {group: 0 for group in KOPPEN_GROUPS}
    for entry in manifest:
        groups[str(entry.get("koppen_group"))] = groups.get(str(entry.get("koppen_group")), 0) + 1
    print(f"manifest {len(manifest)} stations groups={groups}", flush=True)


def _make_cfg(csv_path: Path, gf: str) -> WeppcliffConfig:
    cfg = WeppcliffConfig(
        f=csv_path.name,
        id="t",
        qc="t",
        pd="f",
        verb="f",
        la="y",
        qi="f",
        io=20,
        pm="t",
        ed="0",
        gf=gf,
        st="t",
        d=str(csv_path.parent),
    )
    cfg.home_dir = str(REPO_ROOT)
    assign_empty_args(cfg)
    set_config(cfg)
    return cfg


def _coerce_mapping(value: object) -> dict[str, object]:
    if isinstance(value, dict):
        return value
    if hasattr(value, "__dict__"):
        return dict(vars(value))
    return {}


def _groups(value: object) -> dict[str, object]:
    if isinstance(value, dict):
        return {str(key): item for key, item in value.items()}
    out: dict[str, object] = {}
    if value is None:
        return out
    for item in value:
        if isinstance(item, tuple) and len(item) == 2:
            out[str(item[0])] = item[1]
    return out


def _p90(values: list[float]) -> float:
    if not values:
        return float("nan")
    ordered = sorted(values)
    index = min(len(ordered) - 1, max(0, math.ceil(0.9 * len(ordered)) - 1))
    return ordered[index]


def _rel(pred: float, truth: float) -> float:
    if not math.isfinite(pred) or not math.isfinite(truth) or truth == 0.0:
        return float("nan")
    return (pred - truth) / abs(truth)


def _i30_metrics(truth: object, filled: object) -> dict[str, float]:
    true_groups = _groups(_group_precip_by_day(truth))
    pred_groups = _groups(_group_precip_by_day(filled))
    days = sorted(set(true_groups) & set(pred_groups))
    true_vals = [float(i30_proxy(true_groups[day])) for day in days]
    pred_vals = [float(i30_proxy(pred_groups[day])) for day in days]
    mean_true = statistics.fmean(true_vals) if true_vals else float("nan")
    mean_pred = statistics.fmean(pred_vals) if pred_vals else float("nan")
    p90_true = _p90(true_vals)
    p90_pred = _p90(pred_vals)
    return {
        "mean_i30_true": mean_true,
        "mean_i30_pred": mean_pred,
        "i30_rel_bias": _rel(mean_pred, mean_true),
        "p90_i30_true": p90_true,
        "p90_i30_pred": p90_pred,
        "p90_i30_rel_bias": _rel(p90_pred, p90_true),
    }


def _score_pair(filled: object, truth: object, plan: object, elapsed_s: float, gf: str = "legacy") -> dict[str, float]:
    sc = score_engine(truth, filled, plan, engine=gf)  # type: ignore[arg-type]
    hold_dates = sorted(plan.holdout_ymd)  # type: ignore[attr-defined]
    t_daily = truth.daily[truth.daily["YYYYMMDD"].astype(str).isin(hold_dates)]  # type: ignore[attr-defined]
    p_daily = filled.slot_df(18)  # type: ignore[attr-defined]
    p_daily = p_daily[p_daily["YYYYMMDD"].astype(str).isin(hold_dates)]
    t_mass = float(pd.to_numeric(t_daily["PRECIP"], errors="coerce").fillna(0.0).sum())
    p_mass = float(pd.to_numeric(p_daily["PRECIP"], errors="coerce").fillna(0.0).sum())

    t_by = _group_precip_by_day(truth.precip)  # type: ignore[attr-defined]
    p_by = _group_precip_by_day(filled.slot_df(15))  # type: ignore[attr-defined]
    t_i30, p_i30, t_dep, p_dep = [], [], [], []
    for ymd in hold_dates:
        tg = t_by.get(ymd)
        if tg is not None and not tg.empty and float(tg["PRECIP"].sum()) > 1e-9:
            t_i30.append(i30_proxy(tg))
            t_dep.append(float(tg["PRECIP"].sum()))
        pg = p_by.get(ymd)
        if pg is not None and not pg.empty and float(pg["PRECIP"].sum()) > 1e-9:
            p_i30.append(i30_proxy(pg))
            p_dep.append(float(pg["PRECIP"].sum()))

    mean_dep_t = float(np.mean(t_dep)) if t_dep else float("nan")
    mean_dep_p = float(np.mean(p_dep)) if p_dep else float("nan")
    mean_i30_t = float(np.mean(t_i30)) if t_i30 else float("nan")
    mean_i30_p = float(np.mean(p_i30)) if p_i30 else float("nan")
    p90_i30_t = float(np.percentile(t_i30, 90)) if t_i30 else float("nan")
    p90_i30_p = float(np.percentile(p_i30, 90)) if p_i30 else float("nan")

    out: dict[str, float] = {
        "elapsed_s": float(elapsed_s),
        "rmse_min": float(sc.daily_rmse.get("MIN_TEMP", float("nan"))),
        "rmse_max": float(sc.daily_rmse.get("MAX_TEMP", float("nan"))),
        "rmse_sorad": float(sc.daily_rmse.get("SO_RAD", float("nan"))),
        "rmse_wvel": float(sc.daily_rmse.get("W_VEL", float("nan"))),
        "rmse_wdir": float(sc.daily_rmse.get("W_DIR", float("nan"))),
        "rmse_dp": float(sc.daily_rmse.get("DP_TEMP", float("nan"))),
        "event_acc": float(sc.precip.get("event_accuracy", float("nan"))),
        "wet_true": float(len(t_dep)),
        "wet_pred": float(len(p_dep)),
        "mass_ratio": (p_mass / t_mass) if t_mass > 1e-9 else float("nan"),
        "dep_rel_bias": _rel(mean_dep_p, mean_dep_t),
        "mean_i30_true": mean_i30_t,
        "mean_i30_pred": mean_i30_p,
        "i30_rel_bias": _rel(mean_i30_p, mean_i30_t),
        "p90_i30_true": p90_i30_t,
        "p90_i30_pred": p90_i30_p,
        "p90_i30_rel_bias": _rel(p90_i30_p, p90_i30_t),
        "temp_order_violations": float(sc.temp_order_violations),
    }
    return {k: v for k, v in out.items() if math.isfinite(v)}


def _run_engine(base: object, truth: object, plan: object, csv_path: Path, gf: str, seed: int = 42) -> dict[str, float]:
    priors = load_default_priors()
    if gf == "phigi" and priors is None:
        raise RuntimeError("PHIGI priors failed to load")
    work = deep_copy_data(base)  # type: ignore[arg-type]
    apply_holdout_plan(work, plan)  # type: ignore[arg-type]
    cfg = _make_cfg(csv_path, gf)
    set_config(cfg)
    started = time.perf_counter()
    with contextlib.redirect_stdout(io.StringIO()):
        returned = run_gapfill_engine(work, gf=gf, st="t", seed=seed)
    elapsed = time.perf_counter() - started
    filled = work if returned is None else returned
    with contextlib.redirect_stdout(io.StringIO()):
        return _score_pair(filled, truth, plan, elapsed, gf=gf)


def _benchmark_one_station(entry: dict[str, object], scenarios: list[str], seed: int) -> dict[str, object]:
    """Top-level worker. Windows ProcessPoolExecutor uses spawn, so this must pickle."""
    warnings.filterwarnings("ignore")
    station_key = str(entry.get("station_key", ""))
    try:
        csv_path = Path(str(entry["csv_path"]))
        cfg = _make_cfg(csv_path, "legacy")
        with contextlib.redirect_stdout(io.StringIO()):
            base = build_pre_gapfill_data(csv_path, cfg)
            truth = capture_truth_snapshot(base)
        scenario_out: dict[str, object] = {}
        for scen_name in scenarios:
            plan = build_holdout_plan(truth, CompareScenario(scen_name), fraction=0.10, seed=seed)
            engines: dict[str, object] = {}
            for engine, gf in ENGINES:
                try:
                    engines[engine] = {"status": "ok", **_run_engine(base, truth, plan, csv_path, gf)}
                except Exception as exc:
                    engines[engine] = {"status": "error", "error": f"{type(exc).__name__}: {exc}"}
            scenario_out[scen_name] = engines
        return {
            "station_key": station_key,
            "stid": entry.get("stid"),
            "state": entry.get("state"),
            "koppen_zone": entry.get("koppen_zone"),
            "koppen_group": entry.get("koppen_group"),
            "status": "ok",
            "scenarios": scenario_out,
        }
    except Exception as exc:
        return {
            "station_key": station_key,
            "stid": entry.get("stid"),
            "state": entry.get("state"),
            "koppen_zone": entry.get("koppen_zone"),
            "koppen_group": entry.get("koppen_group"),
            "status": "error",
            "error": f"{type(exc).__name__}: {exc}",
        }


def _load_manifest(data_dir: Path) -> list[dict[str, object]]:
    manifest_path = data_dir / "manifest.json"
    if manifest_path.exists():
        data = json.loads(manifest_path.read_text(encoding="utf-8"))
        if isinstance(data, list):
            return [row for row in data if isinstance(row, dict) and row.get("csv_path")]
    entries = []
    for path in sorted(data_dir.glob("*.csv")):
        state = path.stem.split("_", 1)[0]
        cached = _read_cached_station(path, state)
        if cached is not None:
            entries.append(cached)
    return entries


def _done_keys(path: Path) -> set[str]:
    if not path.exists():
        return set()
    done: set[str] = set()
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        try:
            record = json.loads(line)
        except json.JSONDecodeError:
            continue
        if record.get("status") == "ok" and record.get("station_key"):
            done.add(str(record["station_key"]))
    return done


def _fmt_pair(mice: dict[str, object], phigi: dict[str, object], key: str) -> str:
    left = _finite(mice.get(key))
    right = _finite(phigi.get(key))
    left_s = "na" if left is None else f"{left:.3f}"
    right_s = "na" if right is None else f"{right:.3f}"
    return f"{left_s}/{right_s}"


def _progress_line(done: int, total: int, record: dict[str, object]) -> str:
    stid = str(record.get("stid") or record.get("station_key"))
    group = str(record.get("koppen_group") or "?")
    if record.get("status") != "ok":
        return f"[{done}/{total}] {stid} ({group}) ERROR {record.get('error')}"
    parts = [f"[{done}/{total}] {stid} ({group})"]
    scenarios = record.get("scenarios")
    if isinstance(scenarios, dict):
        for name, engines in scenarios.items():
            if not isinstance(engines, dict):
                continue
            mice = engines.get("mice") if isinstance(engines.get("mice"), dict) else {}
            phigi = engines.get("phigi") if isinstance(engines.get("phigi"), dict) else {}
            label = SHORT_SCENARIO.get(str(name), str(name))
            parts.append(
                f"{label}: Tmin {_fmt_pair(mice, phigi, 'rmse_min')} "
                f"Tmax {_fmt_pair(mice, phigi, 'rmse_max')} "
                f"Srad {_fmt_pair(mice, phigi, 'rmse_sorad')} "
                f"mass {_fmt_pair(mice, phigi, 'mass_ratio')} "
                f"I30 {_fmt_pair(mice, phigi, 'i30_rel_bias')}"
            )
    return " ".join(parts)


def run_benchmark(args: argparse.Namespace) -> None:
    data_dir = Path(args.data_dir)
    results_path = Path(args.results_jsonl)
    if not data_dir.is_absolute():
        data_dir = REPO_ROOT / data_dir
    if not results_path.is_absolute():
        results_path = REPO_ROOT / results_path
    results_path.parent.mkdir(parents=True, exist_ok=True)
    manifest = _load_manifest(data_dir)[: max(0, args.max_stations)]
    done = _done_keys(results_path)
    pending = [entry for entry in manifest if str(entry.get("station_key")) not in done]
    scenarios = [part.strip() for part in str(args.scenarios).split(",") if part.strip()]
    print(f"benchmark {len(pending)} stations ({len(done)} already done) workers={args.workers}", flush=True)
    if not pending:
        return
    total = len(pending)
    finished = 0
    with results_path.open("a", encoding="utf-8") as handle:
        with ProcessPoolExecutor(max_workers=max(1, args.workers)) as pool:
            futures = {
                pool.submit(_benchmark_one_station, entry, scenarios, args.seed): entry
                for entry in pending
            }
            for future in as_completed(futures):
                entry = futures[future]
                try:
                    record = future.result()
                except Exception as exc:
                    record = {
                        "station_key": entry.get("station_key"),
                        "stid": entry.get("stid"),
                        "koppen_group": entry.get("koppen_group"),
                        "status": "error",
                        "error": f"{type(exc).__name__}: {exc}",
                    }
                handle.write(json.dumps(record, default=str) + "\n")
                handle.flush()
                finished += 1
                print(_progress_line(finished, total, record), flush=True)


def _load_results(path: Path) -> list[dict[str, object]]:
    if not path.exists():
        return []
    rows: list[dict[str, object]] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        try:
            record = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(record, dict):
            rows.append(record)
    return rows


def _engine_metrics(record: dict[str, object], scenario: str, engine: str) -> dict[str, object] | None:
    scenarios = record.get("scenarios")
    if not isinstance(scenarios, dict):
        return None
    engines = scenarios.get(scenario)
    if not isinstance(engines, dict):
        return None
    payload = engines.get(engine)
    if isinstance(payload, dict):
        return payload
    return None


def _paired(rows: list[dict[str, object]], scenario: str, metric: str) -> list[tuple[float, float]]:
    pairs: list[tuple[float, float]] = []
    for record in rows:
        if record.get("status") != "ok":
            continue
        mice = _engine_metrics(record, scenario, "mice")
        phigi = _engine_metrics(record, scenario, "phigi")
        if not mice or not phigi or mice.get("status") == "error" or phigi.get("status") == "error":
            continue
        left = _finite(mice.get(metric))
        right = _finite(phigi.get(metric))
        if left is None or right is None:
            continue
        pairs.append((left, right))
    return pairs


def _transform(value: float, mode: str) -> float:
    if mode == "abs":
        return abs(value)
    if mode == "abs1":
        return abs(value - 1.0)
    return value


def _win_rate(pairs: list[tuple[float, float]], mode: str) -> float | None:
    if not pairs:
        return None
    wins = 0
    for mice, phigi in pairs:
        left = _transform(mice, mode)
        right = _transform(phigi, mode)
        if mode == "higher":
            wins += int(phigi > mice)
        else:
            wins += int(right < left)
    return 100.0 * wins / len(pairs)


def _wilcoxon_p(pairs: list[tuple[float, float]], mode: str) -> float | None:
    if len(pairs) < 1:
        return None
    left = [_transform(a, mode) for a, _b in pairs]
    right = [_transform(b, mode) for _a, b in pairs]
    if all(a == b for a, b in zip(left, right, strict=True)):
        return None
    try:
        result = wilcoxon(left, right, alternative="two-sided", zero_method="wilcox")
    except ValueError:
        return None
    p_value = float(result.pvalue)
    if not math.isfinite(p_value):
        return None
    return p_value


def _center(values: list[float]) -> tuple[float | None, float | None]:
    if not values:
        return None, None
    return statistics.median(values), statistics.fmean(values)


def _summarize_slice(rows: list[dict[str, object]], scenario: str) -> dict[str, object]:
    mice_err = phigi_err = 0
    station_err = sum(1 for row in rows if row.get("status") != "ok")
    for row in rows:
        if row.get("status") != "ok":
            mice_err += 1
            phigi_err += 1
            continue
        mice = _engine_metrics(row, scenario, "mice")
        phigi = _engine_metrics(row, scenario, "phigi")
        if not mice or mice.get("status") == "error":
            mice_err += 1
        if not phigi or phigi.get("status") == "error":
            phigi_err += 1
    metrics: dict[str, object] = {}
    for metric in ALL_METRICS:
        pairs = _paired(rows, scenario, metric)
        mice_med, mice_mean = _center([a for a, _b in pairs])
        phigi_med, phigi_mean = _center([b for _a, b in pairs])
        mode = WIN_MODE.get(metric)
        metrics[metric] = {
            "n": len(pairs),
            "mice_median": mice_med,
            "mice_mean": mice_mean,
            "phigi_median": phigi_med,
            "phigi_mean": phigi_mean,
            "phigi_win_pct": None if mode is None else _win_rate(pairs, mode),
            "wilcoxon_p": None if mode is None else _wilcoxon_p(pairs, mode),
        }
    return {
        "n_stations": len(rows),
        "station_errors": station_err,
        "mice_errors": mice_err,
        "phigi_errors": phigi_err,
        "metrics": metrics,
    }


def _fmt_cell(value: object, digits: int = 4) -> str:
    number = _finite(value)
    if number is None:
        return ""
    return f"{number:.{digits}g}"


def _markdown(summary: dict[str, object]) -> str:
    lines = ["# Multi-station MICE vs PHIGI benchmark", ""]
    scenarios = summary.get("scenarios")
    if not isinstance(scenarios, dict):
        return "\n".join(lines)
    for scenario, blocks in scenarios.items():
        if not isinstance(blocks, dict):
            continue
        for label, block in blocks.items():
            if not isinstance(block, dict):
                continue
            lines.append(f"## {scenario} / {label}")
            lines.append("")
            lines.append(
                f"N={block.get('n_stations')} station_errors={block.get('station_errors')} "
                f"MICE_errors={block.get('mice_errors')} PHIGI_errors={block.get('phigi_errors')}"
            )
            lines.append("")
            lines.append(
                "| Metric | MICE median | PHIGI median | MICE mean | PHIGI mean | PHIGI win % | Wilcoxon p |"
            )
            lines.append("| --- | ---: | ---: | ---: | ---: | ---: | ---: |")
            metrics = block.get("metrics")
            if isinstance(metrics, dict):
                for name, stats in metrics.items():
                    if not isinstance(stats, dict):
                        continue
                    lines.append(
                        "| {name} | {mm} | {pm} | {mn} | {pn} | {win} | {p} |".format(
                            name=name,
                            mm=_fmt_cell(stats.get("mice_median")),
                            pm=_fmt_cell(stats.get("phigi_median")),
                            mn=_fmt_cell(stats.get("mice_mean")),
                            pn=_fmt_cell(stats.get("phigi_mean")),
                            win=_fmt_cell(stats.get("phigi_win_pct"), 3),
                            p=_fmt_cell(stats.get("wilcoxon_p"), 3),
                        )
                    )
            lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def _json_ready(value: object) -> object:
    if isinstance(value, float):
        return value if math.isfinite(value) else None
    if isinstance(value, dict):
        return {str(key): _json_ready(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_json_ready(item) for item in value]
    return value


def summarize(args: argparse.Namespace) -> None:
    results_path = Path(args.results_jsonl)
    summary_md = Path(args.summary_md)
    summary_json = Path(args.summary_json)
    if not results_path.is_absolute():
        results_path = REPO_ROOT / results_path
    if not summary_md.is_absolute():
        summary_md = REPO_ROOT / summary_md
    if not summary_json.is_absolute():
        summary_json = REPO_ROOT / summary_json
    rows = _load_results(results_path)
    scenarios = sorted(
        {
            str(name)
            for row in rows
            if isinstance(row.get("scenarios"), dict)
            for name in row["scenarios"]
        }
    )
    if not scenarios:
        scenarios = [part.strip() for part in str(args.scenarios).split(",") if part.strip()]
    summary_scenarios: dict[str, object] = {}
    for scenario in scenarios:
        blocks: dict[str, object] = {"overall": _summarize_slice(rows, scenario)}
        by_group: dict[str, object] = {}
        for group in KOPPEN_GROUPS:
            subset = [row for row in rows if str(row.get("koppen_group")) == group]
            by_group[group] = _summarize_slice(subset, scenario)
        blocks["by_koppen"] = by_group
        flat = {"overall": blocks["overall"], **by_group}
        summary_scenarios[scenario] = flat
    summary = {"n_records": len(rows), "scenarios": summary_scenarios}
    text = _markdown({"scenarios": {
        scenario: {
            "overall": payload["overall"],
            **{group: payload[group] for group in KOPPEN_GROUPS},
        }
        for scenario, payload in summary_scenarios.items()
    }})
    summary_md.parent.mkdir(parents=True, exist_ok=True)
    summary_json.parent.mkdir(parents=True, exist_ok=True)
    summary_md.write_text(text, encoding="utf-8")
    summary_json.write_text(json.dumps(_json_ready(summary), indent=2), encoding="utf-8")
    print(text, flush=True)


def _parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Stratified multi-station MICE vs PHIGI benchmark")
    parser.add_argument("--fetch", action="store_true", help="fetch stratified stations into --data-dir")
    parser.add_argument("--run", action="store_true", help="run the parallel benchmark on cached stations")
    parser.add_argument("--summarize", action="store_true", help="aggregate JSONL results into Markdown and JSON")
    parser.add_argument("--target-stations", type=int, default=250)
    parser.add_argument("--max-stations", type=int, default=250)
    parser.add_argument("--workers", type=int, default=18)
    parser.add_argument("--fetch-workers", type=int, default=10)
    parser.add_argument("--scenarios", default="holdout_random,seasonal_gap")
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--data-dir", default="Data/benchmark_stations_200")
    parser.add_argument("--results-jsonl", default="Development/reports/multistation_200_results.jsonl")
    parser.add_argument("--summary-md", default="Development/reports/multistation_200_summary.md")
    parser.add_argument("--summary-json", default="Development/reports/multistation_200_summary.json")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> None:
    args = _parse_args(argv)
    if not (args.fetch or args.run or args.summarize):
        raise SystemExit("choose at least one of --fetch, --run, --summarize")
    if args.fetch:
        fetch_stations(args)
    if args.run:
        run_benchmark(args)
    if args.summarize:
        summarize(args)


if __name__ == "__main__":
    main()
