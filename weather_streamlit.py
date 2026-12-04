"""Laika ziņu Streamlit aplikācija (dati: Open-Meteo, API atslēga nav vajadzīga).

Palaišana:  streamlit run weather_streamlit.py
"""

import pandas as pd
import requests
import streamlit as st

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


@st.cache_data(ttl=3600)
def search_cities(name):
    r = requests.get(GEO_URL, params={"name": name, "count": 10, "language": "lv"}, timeout=10)
    r.raise_for_status()
    return r.json().get("results", [])


@st.cache_data(ttl=600)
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


def city_label(c):
    parts = [c["name"], c.get("admin1"), c.get("country")]
    return ", ".join(dict.fromkeys(p for p in parts if p))


# ---------------- UI ----------------
st.set_page_config(page_title="Laika ziņas", page_icon="🌦️", layout="wide")
st.title("🌦️ Laika ziņas")

with st.sidebar:
    st.header("Iestatījumi")
    query = st.text_input("Pilsēta", value="Rīga")
    days = st.slider("Prognozes dienas", 1, 14, 7)
    st.caption("Dati: [Open-Meteo](https://open-meteo.com)")

if not query.strip():
    st.info("Ievadi pilsētas nosaukumu sānjoslā.")
    st.stop()

try:
    cities = search_cities(query.strip())
except requests.RequestException as e:
    st.error(f"Neizdevās sazināties ar serveri: {e}")
    st.stop()

if not cities:
    st.warning(f"Pilsēta **{query}** netika atrasta.")
    st.stop()

# Ja ir vairākas pilsētas ar vienādu nosaukumu, ļauj izvēlēties
if len(cities) > 1:
    city = st.sidebar.selectbox("Precizē atrašanās vietu", cities, format_func=city_label)
else:
    city = cities[0]

try:
    data = get_weather(city["latitude"], city["longitude"], days)
except requests.RequestException as e:
    st.error(f"Neizdevās iegūt laika datus: {e}")
    st.stop()

cur = data["current"]
daily = data["daily"]

st.subheader(f"📍 {city_label(city)}")
st.caption(f"Atjaunots: {cur['time'].replace('T', ' ')} (vietējais laiks)")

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
    with cols[i % PER_ROW]:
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
}).set_index("Laiks")

tab1, tab2 = st.tabs(["🌡️ Temperatūra", "🌧️ Nokrišņi"])
with tab1:
    st.line_chart(hourly["Temperatūra °C"])
with tab2:
    st.bar_chart(hourly["Nokrišņi mm"])

# Karte
st.subheader("🗺️ Atrašanās vieta")
st.map(pd.DataFrame({"lat": [city["latitude"]], "lon": [city["longitude"]]}), zoom=8)
