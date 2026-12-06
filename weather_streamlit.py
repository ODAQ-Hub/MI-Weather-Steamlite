"""Laika ziņu Streamlit aplikācija (dati: Open-Meteo, API atslēga nav vajadzīga).

Palaišana:  streamlit run weather_streamlit.py
"""

import base64
import html
from pathlib import Path

import altair as alt
import pandas as pd
import requests
import streamlit as st

from weather_cache import RequestCache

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
    return r.json()


@st.cache_resource
def request_caches():
    return RequestCache(ttl=3600), RequestCache(ttl=1200)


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
    st.caption("Prognoze tiek saglabāta 20 minūtes.")
    st.caption("Dati: [Open-Meteo](https://open-meteo.com)")

if not query.strip():
    st.info("Ievadi pilsētas nosaukumu sānjoslā.")
    st.stop()

city_cache, weather_cache = request_caches()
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

try:
    lat, lon = city["latitude"], city["longitude"]
    data, weather_error, refresh_limited = weather_cache.get(
        (lat, lon, days), lambda: get_weather(lat, lon, days), force=refresh
    )
except requests.RequestException as e:
    st.error(f"Neizdevās iegūt laika datus: {e}")
    st.stop()

if weather_error is not None:
    st.warning(f"Neizdevās atjaunot laika datus; tiek rādīta pēdējā veiksmīgā prognoze: {weather_error}")
elif refresh_limited:
    st.info("Dati nesen atjaunoti. Nākamo manuālo atjaunošanu var veikt pēc vienas minūtes.")

cur = data["current"]
daily = data["daily"]

render_header(header_slot, city_label(city), cur["time"].replace("T", " "))

st.markdown(f"## {describe(cur['weather_code'])}")

c1, c2, c3, c4, c5 = st.columns(5)
c1.metric("🌡️ Temperatūra", f"{cur['temperature_2m']:.1f} °C",
          f"jūtas kā {cur['apparent_temperature']:.1f} °C", delta_color="off")
c2.metric("💧 Mitrums", f"{cur['relative_humidity_2m']} %")
c3.metric("🌬️ Vējš", f"{cur['wind_speed_10m']:.1f} m/s", wind_dir(cur["wind_direction_10m"]),
          delta_color="off")
c4.metric("🌧️ Nokrišņi", f"{cur['precipitation']} mm")
c5.metric("📊 Spiediens", f"{cur['pressure_msl']:.0f} hPa")

st.divider()

# Dienas prognoze
st.subheader(f"📅 Prognoze {days} dienām")
dates = pd.to_datetime(daily["time"])
PER_ROW = 7
for i, d in enumerate(dates):
    if i % PER_ROW == 0:  # jauna rinda ik pēc 7 dienām
        cols = st.columns(PER_ROW)
    with cols[i % PER_ROW], st.container(border=True):
        st.markdown(f"**{WEEKDAYS[d.weekday()]} {d.day}.{d.month:02d}.**")
        st.markdown(describe(daily["weather_code"][i]))
        st.markdown(f"{daily['temperature_2m_max'][i]:.0f}° / {daily['temperature_2m_min'][i]:.0f}°")
        st.caption(f"{daily['precipitation_sum'][i]:.1f} mm")

daily_df = pd.DataFrame({
    "Datums": dates.strftime("%d.%m.%Y"),
    "Laiks": [describe(c) for c in daily["weather_code"]],
    "Min °C": daily["temperature_2m_min"],
    "Max °C": daily["temperature_2m_max"],
    "Nokrišņi mm": daily["precipitation_sum"],
    "Max vējš m/s": daily["wind_speed_10m_max"],
    "Saullēkts": [t[-5:] for t in daily["sunrise"]],
    "Saulriets": [t[-5:] for t in daily["sunset"]],
})
with st.expander("Detalizēta tabula"):
    st.dataframe(daily_df, hide_index=True, width="stretch")

# Stundu grafiki
st.subheader("📈 Temperatūra un nokrišņi pa stundām")
hourly = pd.DataFrame({
    "Laiks": pd.to_datetime(data["hourly"]["time"]),
    "Temperatūra °C": data["hourly"]["temperature_2m"],
    "Nokrišņi mm": data["hourly"]["precipitation"],
})

WARM_COLOR = "#e4572e"
COLD_COLOR = "#2e86de"

# Fona joslas: katra diena ir savs taisnstūris, katra otrā – par 10% tumšāka
day_bands = pd.DataFrame({"start": dates, "end": dates + pd.Timedelta(days=1)})
day_bands["shaded"] = [i % 2 == 1 for i in range(len(day_bands))]
day_bands["label"] = [f"{WEEKDAYS[d.weekday()]} {d.day}.{d.month:02d}." for d in dates]


def night_periods():
    """Nakts intervāli: no saulrieta līdz nākamās dienas saullēktam."""
    sunrises = [pd.to_datetime(t) if t else None for t in daily["sunrise"]]
    sunsets = [pd.to_datetime(t) if t else None for t in daily["sunset"]]
    chart_start, chart_end = dates[0], dates[-1] + pd.Timedelta(days=1)
    edges = [chart_start]  # pirms pirmā saullēkta ir nakts
    for rise, sset in zip(sunrises, sunsets):
        if rise is None or sset is None:  # polārā diena/nakts – izlaižam
            continue
        edges += [rise, sset]
    edges.append(chart_end)
    rows = [{"start": edges[i], "end": edges[i + 1]} for i in range(0, len(edges) - 1, 2)
            if edges[i] < edges[i + 1]]
    return pd.DataFrame(rows, columns=["start", "end"])


nights = night_periods()
now = pd.to_datetime(cur["time"])  # pilsētas vietējais laiks


def temperature_segments():
    """Sadala temperatūras līniju siltajos (>= 0) un aukstajos (< 0) posmos.
    Nulles šķērsošanas vietā ievieto punktu ar 0 °C, lai krāsas saskartos bez spraugām."""
    rows, seg, prev = [], 0, None
    for t, v in zip(hourly["Laiks"], hourly["Temperatūra °C"]):
        if v is None or pd.isna(v):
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
    return pd.DataFrame(rows)


def chart_with_day_bands(value_col, mark):
    night_layer = alt.Chart(nights).mark_rect(color="#1f3a6b", opacity=0.13).encode(
        x="start:T", x2="end:T",
    )
    bands = alt.Chart(day_bands).mark_rect(color="gray").encode(
        x="start:T",
        x2="end:T",
        opacity=alt.condition("datum.shaded", alt.value(0.10), alt.value(0.0)),
        tooltip=[alt.Tooltip("label:N", title="Diena")],
    )
    separators = alt.Chart(day_bands.iloc[1:]).mark_rule(
        color="gray", strokeDash=[4, 3], opacity=0.6
    ).encode(x="start:T")
    # Bieza horizontāla "0" līnija
    zero_line = alt.Chart(pd.DataFrame({"y": [0]})).mark_rule(
        color="gray", strokeWidth=2.5
    ).encode(y="y:Q")
    # Atzīme "Tagad"
    now_label = "Datu laiks" if weather_error is not None else "Tagad"
    now_df = pd.DataFrame({"Laiks": [now], "label": [now_label]})
    now_rule = alt.Chart(now_df).mark_rule(color="#f5a623", strokeWidth=2).encode(x="Laiks:T")
    now_text = alt.Chart(now_df).mark_text(
        color="#f5a623", align="left", baseline="top", dx=4, dy=4, fontWeight="bold"
    ).encode(x="Laiks:T", y=alt.value(0), text="label:N")

    x_axis = alt.X("Laiks:T", title=None, axis=alt.Axis(format="%d.%m.", tickCount="day"))
    tooltip = [alt.Tooltip("Laiks:T", title="Laiks", format="%d.%m. %H:%M"),
               alt.Tooltip(f"{value_col}:Q", format=".1f")]
    if mark == "line":
        # Līnija krāsojas pēc vērtības: zem 0 – zila, virs 0 – sarkana
        data_layer = alt.Chart(temperature_segments()).mark_line(strokeWidth=2).encode(
            x_axis,
            y=f"{value_col}:Q",
            color=alt.Color("kind:N", scale=alt.Scale(domain=["silts", "auksts"],
                                                      range=[WARM_COLOR, COLD_COLOR]),
                            legend=None),
            detail="seg:N",
            tooltip=tooltip,
        )
    else:
        data_layer = alt.Chart(hourly).mark_bar(color=COLD_COLOR).encode(
            x_axis, y=f"{value_col}:Q", tooltip=tooltip
        )
    layers = night_layer + bands + separators + zero_line + data_layer + now_rule + now_text
    return layers.properties(height=350)


tab1, tab2 = st.tabs(["🌡️ Temperatūra", "🌧️ Nokrišņi"])
with tab1:
    st.altair_chart(chart_with_day_bands("Temperatūra °C", "line"), width="stretch")
with tab2:
    st.altair_chart(chart_with_day_bands("Nokrišņi mm", "bar"), width="stretch")
time_caption = "datu laiks" if weather_error is not None else "Tagad"
st.caption("🌙 Tumšāks fons – nakts (no saulrieta līdz saullēktam) · "
           f"🟧 {time_caption} · temperatūra: 🟥 virs 0 °C, 🟦 zem 0 °C")

# Karte
st.subheader("🗺️ Atrašanās vieta")
st.map(pd.DataFrame({"lat": [city["latitude"]], "lon": [city["longitude"]]}), zoom=8)
