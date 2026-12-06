"""Laika ziņu Streamlit aplikācija (dati: Open-Meteo un MET Norway).

Palaišana:  streamlit run weather_streamlit.py
"""

import base64
import html
from pathlib import Path
from zoneinfo import ZoneInfoNotFoundError

import altair as alt
import pandas as pd
import requests
import streamlit as st

from weather_cache import RequestCache
from met_weather import fetch_met, met_coordinates, normalize_met, precipitation_series

GEO_URL = "https://geocoding-api.open-meteo.com/v1/search"
FORECAST_URL = "https://api.open-meteo.com/v1/forecast"

WEATHER_CODES = {
    0: ("Skaidrs", "☀️"), 1: ("Pārsvarā skaidrs", "🌤️"), 2: ("Daļēji mākoņains", "⛅"),
    3: ("Apmācies", "☁️"), 45: ("Migla", "🌫️"), 48: ("Sarmas migla", "🌫️"),
    51: ("Viegla smidzināšana", "🌦️"), 53: ("Smidzināšana", "🌦️"), 55: ("Spēcīga smidzināšana", "🌧️"),
    56: ("Salstoša smidzināšana", "🌧️"), 57: ("Spēcīga salstoša smidzināšana", "🌧️"),
    61: ("Neliels lietus", "🌧️"), 63: ("Lietus", "🌧️"), 65: ("Stiprs lietus", "🌧️"),
    66: ("Salstošs lietus", "🌧️"), 67: ("Stiprs salstošs lietus", "🌧️"),
    71: ("Neliels sniegs", "🌨️"), 73: ("Sniegs", "🌨️"), 75: ("Stiprs sniegs", "❄️"),
    77: ("Sniega graudi", "🌨️"), 80: ("Vieglas lietusgāzes", "🌦️"), 81: ("Lietusgāzes", "🌧️"),
    82: ("Spēcīgas lietusgāzes", "⛈️"), 85: ("Sniegputenis", "🌨️"), 86: ("Spēcīgs sniegputenis", "❄️"),
    95: ("Pērkona negaiss", "⛈️"), 96: ("Negaiss ar krusu", "⛈️"), 99: ("Spēcīgs negaiss ar krusu", "⛈️"),
}
WIND_DIRECTIONS = ["Z", "ZA", "A", "DA", "D", "DR", "R", "ZR"]
WEEKDAYS = ["P", "O", "T", "C", "Pk", "S", "Sv"]


def describe(code):
    if code is None:
        return "❔ Nav datu"
    if isinstance(code, str):
        symbol = code.removesuffix("_day").removesuffix("_night").removesuffix("_polartwilight")
        symbols = {
            "clearsky": ("Skaidrs", "☀️"), "fair": ("Pārsvarā skaidrs", "🌤️"),
            "partlycloudy": ("Daļēji mākoņains", "⛅"), "cloudy": ("Apmācies", "☁️"),
            "fog": ("Migla", "🌫️"), "rain": ("Lietus", "🌧️"),
            "lightrain": ("Neliels lietus", "🌧️"), "heavyrain": ("Stiprs lietus", "🌧️"),
            "rainshowers": ("Lietusgāzes", "🌦️"), "lightrainshowers": ("Vieglas lietusgāzes", "🌦️"),
            "heavyrainshowers": ("Spēcīgas lietusgāzes", "🌧️"),
            "snow": ("Sniegs", "🌨️"), "lightsnow": ("Neliels sniegs", "🌨️"),
            "heavysnow": ("Stiprs sniegs", "❄️"), "snowshowers": ("Sniegputenis", "🌨️"),
            "sleet": ("Slapjš sniegs", "🌨️"), "sleetshowers": ("Slapja sniega brāzmas", "🌨️"),
        }
        text, icon = symbols.get(symbol, (f"MET Norway: {code}", "❔"))
        return f"{icon} {text}"
    text, icon = WEATHER_CODES.get(code, (f"Nezināms ({code})", "❔"))
    return f"{icon} {text}"


def wind_dir(degrees):
    return WIND_DIRECTIONS[round(degrees / 45) % 8]


def search_cities(name):
    r = requests.get(GEO_URL, params={"name": name, "count": 10, "language": "lv"}, timeout=10)
    r.raise_for_status()
    return r.json().get("results", [])


def get_weather(lat, lon, days):
    params = {
        "latitude": lat,
        "longitude": lon,
        "current": "temperature_2m,apparent_temperature,relative_humidity_2m,precipitation,"
                   "weather_code,wind_speed_10m,wind_direction_10m,pressure_msl",
        "hourly": "temperature_2m,precipitation",
        "daily": "weather_code,temperature_2m_max,temperature_2m_min,precipitation_sum,"
                 "wind_speed_10m_max,sunrise,sunset",
        "timezone": "auto",
        "wind_speed_unit": "ms",
        "forecast_days": days,
    }
    r = requests.get(FORECAST_URL, params=params, timeout=10)
    r.raise_for_status()
    data = r.json()
    try:
        current = data["current"]
        for field in ("time", "weather_code", "temperature_2m", "apparent_temperature",
                      "relative_humidity_2m", "precipitation", "wind_speed_10m",
                      "wind_direction_10m", "pressure_msl"):
            if field not in current:
                raise KeyError(field)
        for section, fields in (
            ("daily", ("time", "weather_code", "temperature_2m_max", "temperature_2m_min",
                       "precipitation_sum", "wind_speed_10m_max", "sunrise", "sunset")),
            ("hourly", ("time", "temperature_2m", "precipitation")),
        ):
            values = data[section]
            length = len(values["time"])
            if not length or any(len(values[field]) != length for field in fields):
                raise ValueError(f"{section}: tukši dati vai atšķirīgs vērtību skaits")
            pd.to_datetime(values["time"], errors="raise")
        pd.Timestamp(current["time"])
    except (KeyError, TypeError, ValueError, AttributeError) as error:
        raise requests.RequestException(f"Open-Meteo atgrieza nederīgu prognozi: {error}") from error
    return data


@st.cache_resource
def request_caches():
    return (
        RequestCache(ttl=3600),
        RequestCache(ttl=1800, force_interval=1800),
        RequestCache(ttl=10800, force_interval=10800, request_interval=0.051, max_entries=1024),
    )


def city_label(c):
    parts = [c["name"], c.get("admin1"), c.get("country")]
    return ", ".join(dict.fromkeys(p for p in parts if p))


# ---------------- UI ----------------
st.set_page_config(page_title="Laika ziņas", page_icon="🌦️", layout="wide")


HEADER_PATH = Path(__file__).parent / "assets" / "header.jpg"


@st.cache_data
def _load_b64(path, mtime):  # mtime kešatmiņas atslēgā – faila maiņa atjauno attēlu
    return base64.b64encode(Path(path).read_bytes()).decode()


def header_image_b64():
    if not HEADER_PATH.exists():
        return None
    return _load_b64(str(HEADER_PATH), HEADER_PATH.stat().st_mtime)


def render_header(slot, location=None, updated=None):
    """Galvene ar pilnu fona attēlu; zem virsraksta – lokācija un atjaunošanas laiks."""
    img = header_image_b64()
    with slot.container():
        if not img:
            st.title("🌦️ Laika ziņas")
            if location:
                st.subheader(f"📍 {location}")
                st.caption(f"Atjaunots: {updated} (vietējais laiks)")
            return
        location_html = ""
        if location:
            location_html = f"""
            <div>
                <div style="font-size:2rem; font-weight:700;">📍 {html.escape(location)}</div>
                <div style="font-size:1rem; opacity:0.9;">Atjaunots: {updated} (vietējais laiks)</div>
            </div>"""
        header_html = f"""
            <div style="
                background-image:
                    linear-gradient(180deg, rgba(0,0,0,0.45) 0%, rgba(0,0,0,0) 30%,
                                    rgba(0,0,0,0) 65%, rgba(0,0,0,0.55) 100%),
                    url('data:image/jpeg;base64,{img}');
                background-size: cover;
                background-position: center;
                aspect-ratio: 1600 / 893;
                width: 100%;
                border-radius: 14px;
                display: flex;
                flex-direction: column;
                justify-content: space-between;
                padding: 1.6rem 2rem;
                margin-bottom: 1.5rem;
                box-sizing: border-box;
                color: white;
                text-shadow: 0 2px 8px rgba(0,0,0,0.75);
                box-shadow: 0 4px 18px rgba(0,0,0,0.25);">
                <div>
                    <div style="font-size:2.8rem; font-weight:700; line-height:1.1;">🌦️ Laika ziņas</div>
                    <div style="font-size:1.05rem; margin-top:0.3rem;">
                        Laikapstākļi un prognoze jebkurai pasaules pilsētai</div>
                </div>
                {location_html}
            </div>
            """
        # Vienā rindā, lai Markdown atkāpes/tukšās rindas neuztvertu kā koda bloku
        one_line = " ".join(line.strip() for line in header_html.splitlines() if line.strip())
        st.markdown(one_line, unsafe_allow_html=True)


header_slot = st.empty()
render_header(header_slot)

with st.sidebar:
    st.header("Iestatījumi")
    query = st.text_input("Pilsēta", value="Rīga")
    days = st.slider("Prognozes dienas", 1, 14, 7)
    refresh = st.button("🔄 Atjaunot")
    st.caption("Open-Meteo: 30 min; MET Norway: vismaz 3 h.")
    st.caption("Dati: [Open-Meteo](https://open-meteo.com) · "
               "[MET Norway](https://www.met.no/en) · "
               "[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)")

if not query.strip():
    st.info("Ievadi pilsētas nosaukumu sānjoslā.")
    st.stop()

city_cache, weather_cache, met_cache = request_caches()
city_query = query.strip()
try:
    cities, city_error, _ = city_cache.get(
        city_query.casefold(), lambda: search_cities(city_query)
    )
except requests.RequestException as e:
    st.error(f"Neizdevās sazināties ar serveri: {e}")
    st.stop()

if city_error is not None:
    st.warning(f"Neizdevās atjaunot pilsētu sarakstu; tiek izmantoti iepriekšējie dati: {city_error}")

if not cities:
    st.warning(f"Pilsēta **{query}** netika atrasta.")
    st.stop()

# Ja ir vairākas pilsētas ar vienādu nosaukumu, ļauj izvēlēties
if len(cities) > 1:
    city = st.sidebar.selectbox("Precizē atrašanās vietu", cities, format_func=city_label)
else:
    city = cities[0]

lat, lon = city["latitude"], city["longitude"]
open_data, met_data = None, None
open_error, met_error = None, None
open_limited, met_limited = False, False
try:
    open_data, open_error, open_limited = weather_cache.get(
        (lat, lon, days), lambda: get_weather(lat, lon, days), force=refresh
    )
except requests.RequestException as error:
    open_error = error

timezone_name = city.get("timezone") or (open_data or {}).get("timezone")
try:
    met_result, met_error, met_limited = met_cache.get(
        met_coordinates(lat, lon), lambda previous: fetch_met(lat, lon, previous), force=refresh,
        with_previous=True, expires_at=lambda result: result["expires"],
    )
    if met_result["deprecated"]:
        st.warning("MET Norway norāda, ka izmantotā API versija ir novecojusi.")
    if not timezone_name:
        raise ValueError("pilsētai nav zināma laika josla")
    met_data = normalize_met(met_result["payload"], {**city, "timezone": timezone_name}, days)
except (requests.RequestException, KeyError, TypeError, ValueError, ZoneInfoNotFoundError) as error:
    met_error = error

if open_error is not None:
    message = "tiek izmantoti pēdējie saglabātie dati" if open_data is not None else "dati nav pieejami"
    st.warning(f"Open-Meteo: {message}. {open_error}")
if met_error is not None:
    message = "tiek izmantoti pēdējie saglabātie dati" if met_data is not None else "dati nav pieejami"
    st.warning(f"MET Norway: {message}. {met_error}")
if refresh and (open_limited or met_limited):
    st.info("Daži dati vēl ir kešatmiņā; atjaunošana notiks pēc avota atļautā intervāla.")
if open_data is None and met_data is None:
    st.error("Neizdevās iegūt vai atrast saglabātu laika prognozi.")
    st.stop()

if open_data is not None and (open_error is None or met_data is None or met_error is not None):
    data, source, weather_error = open_data, "Open-Meteo", open_error
else:
    data, source, weather_error = met_data, "MET Norway", met_error

cur, daily = data["current"], data["daily"]
st.caption(f"Pašreizējie rādītāji un dienu tabula: {source}. "
           + ("MET Norway dienas temperatūra un vējš aprēķināti no pieejamajiem prognozes punktiem."
              if source == "MET Norway" else ""))
if open_data is not None:
    st.caption(f"Open-Meteo datu laiks: {open_data['current']['time'].replace('T', ' ')}"
               + (" (saglabātie dati)" if open_error is not None else ""))
if met_data is not None:
    updated = met_data["updated_at"]
    if updated:
        try:
            updated = pd.Timestamp(updated).tz_convert(timezone_name).strftime("%Y-%m-%d %H:%M")
        except (TypeError, ValueError):
            st.warning("MET Norway modeļa atjauninājuma laiku neizdevās nolasīt.")
            updated = None
    st.caption(f"MET Norway modeļa atjauninājums: {updated or 'nav norādīts'}"
               + (" (saglabātie dati)" if met_error is not None else ""))
if met_data is not None and len(met_data["daily"]["time"]) < days:
    st.info(f"MET Norway prognoze pieejama {len(met_data['daily']['time'])} dienām.")

render_header(header_slot, city_label(city), cur["time"].replace("T", " "))

st.markdown(f"## {describe(cur['weather_code'])}")

c1, c2, c3, c4, c5 = st.columns(5)
def format_value(value, suffix="", precision=1):
    return "Nav datu" if value is None or pd.isna(value) else f"{value:.{precision}f}{suffix}"


apparent = cur.get("apparent_temperature")
c1.metric("🌡️ Temperatūra", format_value(cur.get("temperature_2m"), " °C"),
          f"jūtas kā {format_value(apparent, ' °C')}" if apparent is not None else None, delta_color="off")
c2.metric("💧 Mitrums", format_value(cur.get("relative_humidity_2m"), " %", 0))
direction = cur.get("wind_direction_10m")
c3.metric("🌬️ Vējš", format_value(cur.get("wind_speed_10m"), " m/s"), wind_dir(direction) if direction is not None else None,
          delta_color="off")
precipitation_label = "🌧️ Nokrišņi"
if source == "MET Norway" and cur.get("precipitation_hours"):
    precipitation_label += f" ({cur['precipitation_hours']} h prognoze)"
c4.metric(precipitation_label, format_value(cur.get("precipitation"), " mm"))
c5.metric("📊 Spiediens", format_value(cur.get("pressure_msl"), " hPa", 0))

st.divider()

# Dienas prognoze
st.subheader(f"📅 Prognoze {len(daily['time'])} dienām")
dates = pd.to_datetime(daily["time"])
PER_ROW = 7
for i, d in enumerate(dates):
    if i % PER_ROW == 0:  # jauna rinda ik pēc 7 dienām
        cols = st.columns(PER_ROW)
    with cols[i % PER_ROW], st.container(border=True):
        st.markdown(f"**{WEEKDAYS[d.weekday()]} {d.day}.{d.month:02d}.**")
        st.markdown(describe(daily["weather_code"][i]))
        st.markdown(f"{format_value(daily['temperature_2m_max'][i], '°', 0)} / "
                    f"{format_value(daily['temperature_2m_min'][i], '°', 0)}")
        st.caption(format_value(daily["precipitation_sum"][i], " mm"))

daily_df = pd.DataFrame({
    "Datums": dates.strftime("%d.%m.%Y"),
    "Laiks": [describe(c) for c in daily["weather_code"]],
    "Min °C": daily["temperature_2m_min"],
    "Max °C": daily["temperature_2m_max"],
    "Nokrišņi mm": daily["precipitation_sum"],
    "Max vējš m/s": daily["wind_speed_10m_max"],
    "Saullēkts": [pd.Timestamp(t).strftime("%H:%M") if t else "Nav datu" for t in daily["sunrise"]],
    "Saulriets": [pd.Timestamp(t).strftime("%H:%M") if t else "Nav datu" for t in daily["sunset"]],
})
with st.expander("Detalizēta tabula"):
    st.dataframe(daily_df, hide_index=True, width="stretch")

# Prognožu grafiki
st.subheader("📈 Temperatūra un nokrišņi")
hourly_sources = {
    name: pd.DataFrame({
        "Laiks": pd.to_datetime(forecast["hourly"]["time"]),
        "Temperatūra °C": forecast["hourly"]["temperature_2m"],
    })
    for name, forecast in (("Open-Meteo", open_data), ("MET Norway", met_data))
    if forecast is not None
}
if timezone_name:
    try:
        precipitation = precipitation_series(open_data, met_data, timezone_name, days)
    except (ValueError, KeyError, TypeError, ZoneInfoNotFoundError) as error:
        st.warning(f"Neizdevās salīdzināt nokrišņu datus: {error}")
        precipitation = pd.DataFrame(columns=["Sākums UTC", "Beigas UTC", "Sākums", "Beigas",
                                              "Nokrišņi mm", "Open-Meteo", "MET Norway", "Avots", "Periods"])
else:
    st.warning("Nokrišņu grafiks nav pieejams: pilsētai nav zināma laika josla.")
    precipitation = pd.DataFrame(columns=["Sākums UTC", "Beigas UTC", "Sākums", "Beigas",
                                          "Nokrišņi mm", "Open-Meteo", "MET Norway", "Avots", "Periods"])

WARM_COLOR = "#e4572e"
COLD_COLOR = "#2e86de"

# Fona joslas: katra diena ir savs taisnstūris, katra otrā – par 10% tumšāka
all_dates = sorted({pd.Timestamp(day) for forecast in (open_data, met_data) if forecast is not None
                    for day in forecast["daily"]["time"]})
day_bands = pd.DataFrame({"start": all_dates})
day_bands["end"] = day_bands["start"] + pd.Timedelta(days=1)
day_bands["shaded"] = [i % 2 == 1 for i in range(len(day_bands))]
day_bands["label"] = [f"{WEEKDAYS[d.weekday()]} {d.day}.{d.month:02d}." for d in all_dates]


def night_periods():
    """Nakts intervāli: no saulrieta līdz nākamās dienas saullēktam."""
    sunrises = [pd.to_datetime(t) if t else None for t in daily["sunrise"]]
    sunsets = [pd.to_datetime(t) if t else None for t in daily["sunset"]]
    rows = []
    for day, rise, sset in zip(dates, sunrises, sunsets):
        end = day + pd.Timedelta(days=1)
        if rise is not None and day <= rise <= end:
            rows.append({"start": day, "end": rise})
        if sset is not None and day <= sset <= end:
            rows.append({"start": sset, "end": end})
    return pd.DataFrame(rows, columns=["start", "end"])


nights = night_periods()
now = pd.to_datetime(cur["time"])  # pilsētas vietējais laiks


def temperature_segments(hourly):
    """Sadala temperatūras līniju siltajos (>= 0) un aukstajos (< 0) posmos.
    Nulles šķērsošanas vietā ievieto punktu ar 0 °C, lai krāsas saskartos bez spraugām."""
    rows, seg, prev = [], 0, None
    for t, v in zip(hourly["Laiks"], hourly["Temperatūra °C"]):
        if v is None or pd.isna(v):
            prev = None
            seg += 1
            continue
        kind = "silts" if v >= 0 else "auksts"
        if prev is not None and kind != prev[2]:
            pt, pv, pkind = prev
            tc = pt + (t - pt) * (pv / (pv - v))
            rows.append({"Laiks": tc, "Temperatūra °C": 0.0, "kind": pkind, "seg": seg})
            seg += 1
            rows.append({"Laiks": tc, "Temperatūra °C": 0.0, "kind": kind, "seg": seg})
        rows.append({"Laiks": t, "Temperatūra °C": v, "kind": kind, "seg": seg})
        prev = (t, v, kind)
    return pd.DataFrame(rows, columns=["Laiks", "Temperatūra °C", "kind", "seg"])


def chart_with_day_bands(value_col):
    chart_nights = nights
    chart_bands = day_bands
    chart_now = now
    axis = alt.Axis(format="%d.%m.", tickCount="day")
    scale = alt.Undefined
    if value_col == "Nokrišņi mm" and not precipitation.empty:
        def local_to_utc(value):
            return pd.Timestamp(value).tz_localize(
                timezone_name, ambiguous=False, nonexistent="shift_forward"
            ).tz_convert("UTC")

        chart_nights = nights.copy()
        chart_bands = day_bands.copy()
        for field in ("start", "end"):
            chart_nights[field] = chart_nights[field].map(local_to_utc)
            chart_bands[field] = chart_bands[field].map(local_to_utc)
        chart_now = local_to_utc(now)
        ticks = [alt.DateTime(
            year=value.year, month=value.month, date=value.day, hours=value.hour,
            minutes=value.minute, seconds=value.second, utc=True
        ) for value in chart_bands["start"]]
        tick_millis = [int(value.timestamp() * 1000) for value in chart_bands["start"]]
        labels = [date.strftime("%d.%m.") for date in all_dates]
        label_expr = " : ".join(f"datum.value == {tick} ? '{label}'" for tick, label in zip(tick_millis, labels)) + " : ''"
        axis = alt.Axis(values=ticks, labelExpr=label_expr)
        scale = alt.Scale(type="utc")

    night_layer = alt.Chart(chart_nights).mark_rect(color="#1f3a6b", opacity=0.13).encode(
        x=alt.X("start:T", title=None, axis=axis, scale=scale), x2="end:T",
    )
    bands = alt.Chart(chart_bands).mark_rect(color="gray").encode(
        x="start:T",
        x2="end:T",
        opacity=alt.condition("datum.shaded", alt.value(0.10), alt.value(0.0)),
        tooltip=[alt.Tooltip("label:N", title="Diena")],
    )
    separators = alt.Chart(chart_bands.iloc[1:]).mark_rule(
        color="gray", strokeDash=[4, 3], opacity=0.6
    ).encode(x="start:T")
    # Bieza horizontāla "0" līnija
    zero_line = alt.Chart(pd.DataFrame({"y": [0]})).mark_rule(
        color="gray", strokeWidth=2.5
    ).encode(y="y:Q")
    # Atzīme "Tagad"
    now_label = "Datu laiks" if weather_error is not None else "Tagad"
    now_df = pd.DataFrame({"Laiks": [chart_now], "label": [now_label]})
    now_rule = alt.Chart(now_df).mark_rule(color="#f5a623", strokeWidth=2).encode(x="Laiks:T")
    now_text = alt.Chart(now_df).mark_text(
        color="#f5a623", align="left", baseline="top", dx=4, dy=4, fontWeight="bold"
    ).encode(x="Laiks:T", y=alt.value(0), text="label:N")

    x_axis = alt.X("Laiks:T", title=None, axis=axis, scale=scale)
    layers = night_layer + bands + separators + zero_line
    for name in ("Open-Meteo", "MET Norway"):
        dash = [1, 0] if name == "Open-Meteo" else [2, 4]
        if value_col == "Temperatūra °C":
            if name not in hourly_sources:
                continue
            frame = temperature_segments(hourly_sources[name])
            frame["Avots"] = name
            data_layer = alt.Chart(frame).mark_line(strokeWidth=2, strokeDash=dash, point=True).encode(
                x_axis,
                y=alt.Y(f"{value_col}:Q"),
                color=alt.Color("kind:N", scale=alt.Scale(domain=["silts", "auksts"],
                                                          range=[WARM_COLOR, COLD_COLOR]),
                                legend=None),
                detail="seg:N",
                tooltip=[alt.Tooltip("Avots:N"), alt.Tooltip("Laiks:T", title="Laiks", format="%d.%m. %H:%M"),
                         alt.Tooltip(f"{value_col}:Q", format=".1f")],
            )
        else:
            frame = precipitation[precipitation["Avots"] == name]
            if frame.empty:
                continue
            stroke = "#173b78" if name == "Open-Meteo" else "#16803c"
            width = 4 if name == "Open-Meteo" else 2
            data_layer = alt.Chart(frame).mark_rect(
                fill=stroke, fillOpacity=0.12, stroke=stroke, strokeOpacity=1, strokeWidth=width
            ).encode(
                x=alt.X("Sākums UTC:T", title=None, axis=axis, scale=scale),
                x2="Beigas UTC:T",
                y=alt.Y(f"{value_col}:Q", title="Nokrišņi (mm attiecīgajā periodā)"),
                y2=alt.Y2(datum=0),
                tooltip=[alt.Tooltip("Avots:N"), alt.Tooltip("Sākums:N", title="Perioda sākums"),
                         alt.Tooltip("Beigas:N", title="Perioda beigas"), alt.Tooltip("Periods:N"),
                         alt.Tooltip("Open-Meteo:N"), alt.Tooltip("MET Norway:N")],
            )
        layers = layers + data_layer
    layers = layers + now_rule + now_text
    return layers.properties(height=350)


tab1, tab2 = st.tabs(["🌡️ Temperatūra", "🌧️ Nokrišņi"])
with tab1:
    st.caption("Open-Meteo: nepārtraukta līnija · MET Norway: punktota līnija.")
    st.altair_chart(chart_with_day_bands("Temperatūra °C"), width="stretch")
with tab2:
    st.caption("🟦 Open-Meteo · 🟩 MET Norway. Stabiņu platums atbilst perioda ilgumam; "
               "nokrišņus var salīdzināt tikai vienādiem periodiem.")
    st.altair_chart(chart_with_day_bands("Nokrišņi mm"), width="stretch")
time_caption = "datu laiks" if weather_error is not None else "Tagad"
st.caption("🌙 Tumšāks fons – nakts (no saulrieta līdz saullēktam) · "
           f"🟧 {time_caption} · temperatūra: 🟥 virs 0 °C, 🟦 zem 0 °C")

# Karte
st.subheader("🗺️ Atrašanās vieta")
st.map(pd.DataFrame({"lat": [city["latitude"]], "lon": [city["longitude"]]}), zoom=8)
