"""MET Norway pieprasījums un prognozes pielāgošana lietotnes datu formātam."""

import logging
import math
from datetime import datetime, time, timedelta, timezone
from email.utils import parsedate_to_datetime
from zoneinfo import ZoneInfo

import pandas as pd
import requests
from astral import Observer
from astral.sun import sunrise, sunset

MET_URL = "https://api.met.no/weatherapi/locationforecast/2.0/compact"
USER_AGENT = "MI-Weather-Steamlite/1.0 github.com/ODAQ-Hub/MI-Weather-Steamlite"


def _http_timestamp(value):
    if not value:
        return 0.0
    try:
        parsed = parsedate_to_datetime(value)
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)
        return parsed.timestamp()
    except (TypeError, ValueError, OverflowError) as error:
        logging.warning("Nederīga MET Norway HTTP datuma galvene %r: %s", value, error)
        return 0.0


def met_coordinates(lat, lon):
    return math.trunc(lat * 10000) / 10000, math.trunc(lon * 10000) / 10000


def fetch_met(lat, lon, previous=None):
    headers = {"User-Agent": USER_AGENT}
    if previous and previous.get("last_modified"):
        headers["If-Modified-Since"] = previous["last_modified"]
    response = requests.get(
        MET_URL,
        params=dict(zip(("lat", "lon"), met_coordinates(lat, lon))),
        headers=headers,
        timeout=10,
    )
    response.raise_for_status()
    if response.status_code == 304:
        if previous is None:
            raise requests.RequestException("MET Norway atgrieza 304 bez saglabātiem datiem")
        payload = previous["payload"]
    else:
        payload = response.json()
        properties = payload.get("properties") if isinstance(payload, dict) else None
        series = properties.get("timeseries") if isinstance(properties, dict) else None
        if not isinstance(series, list) or not series:
            raise requests.RequestException("MET Norway atgrieza tukšu vai nederīgu prognozi")
        try:
            times = [pd.Timestamp(item["time"]).tz_convert("UTC") for item in series]
            if times != sorted(times) or not isinstance(properties.get("meta", {}), dict):
                raise ValueError("nederīga prognozes secība vai dati")
            for item in series:
                details = item["data"]["instant"]["details"]
                if not isinstance(details, dict):
                    raise ValueError("nederīgi laikapstākļu dati")
                for key in ("next_1_hours", "next_6_hours"):
                    period = item["data"].get(key)
                    if period is not None and (
                        not isinstance(period, dict)
                        or not isinstance(period.get("details", {}), dict)
                        or not isinstance(period.get("summary", {}), dict)
                    ):
                        raise ValueError("nederīgi prognozes intervāla dati")
        except (KeyError, TypeError, ValueError, AttributeError) as error:
            raise requests.RequestException(f"MET Norway atgrieza nederīgu prognozi: {error}") from error
    return {
        "payload": payload,
        "last_modified": response.headers.get("Last-Modified", previous.get("last_modified") if previous else None),
        "expires": _http_timestamp(response.headers.get("Expires")),
        "deprecated": response.status_code == 203 or bool(previous and previous.get("deprecated") and response.status_code == 304),
    }


def met_periods(payload):
    """Nokrišņi nepārklājošos intervālos ar sākumu un beigām UTC."""
    series = payload["properties"]["timeseries"]
    periods = []
    for index, item in enumerate(series[:-1]):
        start = pd.Timestamp(item["time"]).tz_convert("UTC")
        next_time = pd.Timestamp(series[index + 1]["time"]).tz_convert("UTC")
        for hours in (1, 6):
            part = item["data"].get(f"next_{hours}_hours", {})
            amount = part.get("details", {}).get("precipitation_amount")
            end = start + pd.Timedelta(hours=hours)
            if amount is not None and end <= next_time:
                periods.append({"start": start, "end": end, "amount": amount, "hours": hours})
                break
    return periods


def _solar_time(observer, day, tz, calculation):
    try:
        return calculation(observer, date=day, tzinfo=tz).replace(tzinfo=None).isoformat()
    except ValueError:
        return None


def normalize_met(payload, city, days, now=None):
    tz = ZoneInfo(city["timezone"])
    series = payload["properties"]["timeseries"]
    points = []
    for item in series:
        utc_time = pd.Timestamp(item["time"]).tz_convert("UTC")
        local_time = utc_time.tz_convert(tz)
        details = item["data"].get("instant", {}).get("details", {})
        period = item["data"].get("next_1_hours") or item["data"].get("next_6_hours") or {}
        points.append({
            "utc": utc_time,
            "local": local_time,
            "details": details,
            "symbol": period.get("summary", {}).get("symbol_code"),
        })

    periods = met_periods(payload)
    first_day = points[0]["local"].date()
    last_day = min(points[-1]["local"].date(), first_day + timedelta(days=days - 1))
    available = [p for p in points if p["local"].date() <= last_day]
    current_time = pd.Timestamp(now or datetime.now(timezone.utc))
    current = next((p for p in available if p["utc"] >= current_time), available[-1])
    d = current["details"]
    current_period = next((p for p in periods if p["start"] == current["utc"]), None)
    cur = {
        "time": current["local"].replace(tzinfo=None).isoformat(),
        "temperature_2m": d.get("air_temperature"),
        "apparent_temperature": d.get("apparent_air_temperature"),
        "relative_humidity_2m": d.get("relative_humidity"),
        "precipitation": current_period["amount"] if current_period else None,
        "precipitation_hours": current_period["hours"] if current_period else None,
        "weather_code": current["symbol"],
        "wind_speed_10m": d.get("wind_speed"),
        "wind_direction_10m": d.get("wind_from_direction"),
        "pressure_msl": d.get("air_pressure_at_sea_level"),
    }
    daily = {name: [] for name in (
        "time", "weather_code", "temperature_2m_max", "temperature_2m_min",
        "precipitation_sum", "wind_speed_10m_max", "sunrise", "sunset",
    )}
    observer = Observer(latitude=city["latitude"], longitude=city["longitude"])
    day = first_day
    while day <= last_day:
        day_points = [p for p in available if p["local"].date() == day]
        temps = [p["details"]["air_temperature"] for p in day_points
                 if p["details"].get("air_temperature") is not None]
        winds = [p["details"]["wind_speed"] for p in day_points
                 if p["details"].get("wind_speed") is not None]
        midpoint = datetime.combine(day, time(12), tzinfo=tz)
        symbol = min(day_points, key=lambda p: abs(p["local"] - midpoint))["symbol"] if day_points else None
        start = pd.Timestamp(datetime.combine(day, time.min, tzinfo=tz)).tz_convert("UTC")
        end = pd.Timestamp(datetime.combine(day + timedelta(days=1), time.min, tzinfo=tz)).tz_convert("UTC")
        day_periods = [p for p in periods if p["start"] >= start and p["end"] <= end]
        cursor = start
        for period in day_periods:
            if period["start"] != cursor:
                break
            cursor = period["end"]
        total = sum(p["amount"] for p in day_periods) if cursor == end else None
        daily["time"].append(day.isoformat())
        daily["weather_code"].append(symbol)
        daily["temperature_2m_max"].append(max(temps) if temps else None)
        daily["temperature_2m_min"].append(min(temps) if temps else None)
        daily["precipitation_sum"].append(total)
        daily["wind_speed_10m_max"].append(max(winds) if winds else None)
        daily["sunrise"].append(_solar_time(observer, day, tz, sunrise))
        daily["sunset"].append(_solar_time(observer, day, tz, sunset))
        day += timedelta(days=1)
    return {
        "current": cur,
        "daily": daily,
        "hourly": {
            "time": [p["local"].replace(tzinfo=None).isoformat() for p in available],
            "temperature_2m": [p["details"].get("air_temperature") for p in available],
        },
        "periods": periods,
        "updated_at": payload["properties"].get("meta", {}).get("updated_at"),
    }


def precipitation_series(open_data, met_data, timezone_name, days):
    """Salīdzina tikai pilnus, vienāda garuma nokrišņu intervālus."""
    tz = ZoneInfo(timezone_name)
    open_periods = []
    if open_data is not None:
        times = pd.to_datetime(open_data["hourly"]["time"])
        times = times.tz_localize(tz, ambiguous="infer", nonexistent="shift_forward").tz_convert("UTC")
        for end, value in zip(times, open_data["hourly"]["precipitation"]):
            if value is not None and not pd.isna(value):
                open_periods.append({"start": end - pd.Timedelta(hours=1), "end": end, "amount": value, "hours": 1})
    met_periods_list = met_data["periods"] if met_data is not None else []
    if met_data is not None:
        first = datetime.fromisoformat(met_data["daily"]["time"][0]).date()
        limit = pd.Timestamp(datetime.combine(first + timedelta(days=days), time.min, tzinfo=tz)).tz_convert("UTC")
        met_periods_list = [p for p in met_periods_list if p["end"] <= limit]

    rows = []
    covered = set()
    for period in met_periods_list:
        matching = [p for p in open_periods if p["start"] >= period["start"] and p["end"] <= period["end"]]
        complete = (len(matching) == period["hours"] and matching
                    and matching[0]["start"] == period["start"] and matching[-1]["end"] == period["end"]
                    and all(matching[i]["end"] == matching[i + 1]["start"] for i in range(len(matching) - 1)))
        rows.append((period, "MET Norway"))
        if complete:
            combined = {**period, "amount": sum(p["amount"] for p in matching)}
            rows.append((combined, "Open-Meteo"))
            covered.update(p["start"] for p in matching)
    rows.extend((p, "Open-Meteo") for p in open_periods if p["start"] not in covered)
    rows.sort(key=lambda pair: (pair[1], pair[0]["start"]))
    amounts = {}
    for period, source in rows:
        amounts.setdefault((period["start"], period["end"]), {})[source] = period["amount"]
    output = []
    previous = {}
    segments = {}
    for period, source in rows:
        last = previous.get(source)
        if last is None or last["end"] != period["start"] or last["hours"] != period["hours"]:
            segments[source] = segments.get(source, 0) + 1
        matching_amounts = amounts[(period["start"], period["end"])]
        output.append({
            "Laiks": period["end"].tz_convert(tz).tz_localize(None),
            "Sākums UTC": period["start"],
            "Beigas UTC": period["end"],
            "Sākums": period["start"].tz_convert(tz).strftime("%d.%m.%Y %H:%M %z"),
            "Beigas": period["end"].tz_convert(tz).strftime("%d.%m.%Y %H:%M %z"),
            "Nokrišņi mm": period["amount"],
            "Open-Meteo mm": matching_amounts.get("Open-Meteo"),
            "MET Norway mm": matching_amounts.get("MET Norway"),
            "Open-Meteo": f"{matching_amounts['Open-Meteo']:.1f} mm" if "Open-Meteo" in matching_amounts else "Nav datu",
            "MET Norway": f"{matching_amounts['MET Norway']:.1f} mm" if "MET Norway" in matching_amounts else "Nav datu",
            "Avots": source,
            "Periods": f"{period['hours']} h",
            "segments": segments[source],
        })
        previous[source] = period
    return pd.DataFrame(output, columns=[
        "Laiks", "Sākums UTC", "Beigas UTC", "Sākums", "Beigas",
        "Nokrišņi mm", "Open-Meteo mm", "MET Norway mm", "Open-Meteo", "MET Norway",
        "Avots", "Periods", "segments",
    ])
