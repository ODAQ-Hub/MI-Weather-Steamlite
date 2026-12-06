import json
import unittest
from datetime import datetime, timedelta
from unittest.mock import Mock, patch

import requests
import streamlit as st
from streamlit.testing.v1 import AppTest

from test_met_weather import met_fixture


class WeatherAppTests(unittest.TestCase):
    def setUp(self):
        st.cache_resource.clear()
        self.addCleanup(st.cache_resource.clear)
        start = datetime(2026, 12, 1)
        dates = [(start + timedelta(days=i)).strftime("%Y-%m-%d") for i in range(7)]
        hours = [(start + timedelta(hours=i)).strftime("%Y-%m-%dT%H:%M") for i in range(168)]
        self.forecast = {
            "timezone": "UTC",
            "current": {
                "time": hours[0], "temperature_2m": 1.0, "apparent_temperature": 0.0,
                "relative_humidity_2m": 80, "precipitation": 0, "weather_code": 0,
                "wind_speed_10m": 2.0, "wind_direction_10m": 90, "pressure_msl": 1013,
            },
            "daily": {
                "time": dates, "weather_code": [0] * 7, "temperature_2m_max": [2] * 7,
                "temperature_2m_min": [-1] * 7, "precipitation_sum": [0] * 7,
                "wind_speed_10m_max": [2] * 7, "sunrise": [d + "T08:00" for d in dates],
                "sunset": [d + "T16:00" for d in dates],
            },
            "hourly": {
                "time": hours, "temperature_2m": [1] * 168, "precipitation": [1] * 168,
            },
        }
        self.city = {
            "name": "Rīga", "country": "Latvija", "latitude": 56.946,
            "longitude": 24.10589, "timezone": "UTC",
        }
        self.clock = 100.0
        self.failed = set()
        self.calls = []
        self.request_patch = patch("requests.get", side_effect=self.request)
        self.clock_patch = patch("weather_cache.monotonic", side_effect=lambda: self.clock)
        self.request_patch.start()
        self.clock_patch.start()
        self.addCleanup(self.request_patch.stop)
        self.addCleanup(self.clock_patch.stop)

    def request(self, url, **kwargs):
        self.calls.append(url)
        response = Mock(status_code=200, headers={})
        source = "city" if "geocoding" in url else "met" if "api.met.no" in url else "open"
        if source in self.failed:
            error_response = requests.Response()
            error_response.status_code = 429
            error_response.headers["Retry-After"] = "300"
            response.raise_for_status.side_effect = requests.HTTPError(
                "429 Too Many Requests", response=error_response
            )
        elif source == "city":
            response.json.return_value = {"results": [self.city]}
        elif source == "met":
            response.json.return_value = met_fixture()
        else:
            response.json.return_value = self.forecast
        return response

    def app(self):
        return AppTest.from_file("weather_streamlit.py", default_timeout=90).run()

    def test_both_sources_and_refresh_intervals(self):
        app = self.app()
        self.assertEqual(len(app.exception), 0)
        self.assertEqual(len(app.metric), 5)
        markdown = [element.value for element in app.markdown]
        heading = markdown.index("## ☀️ Skaidrs")
        self.assertEqual(heading, 1)
        self.assertEqual(len(self.calls), 3)
        charts = app.get("vega_lite_chart")
        self.assertEqual(len(charts), 2)
        temperature_layers = json.loads(charts[0].proto.spec)["layer"]
        lines = [layer["mark"] for layer in temperature_layers if layer["mark"]["type"] == "line"]
        self.assertEqual([line["strokeDash"] for line in lines], [[1, 0], [2, 4]])
        precipitation_layers = json.loads(charts[1].proto.spec)["layer"]
        bars = [layer for layer in precipitation_layers if layer["mark"].get("stroke") in ("#173b78", "#16803c")]
        self.assertEqual([bar["mark"]["stroke"] for bar in bars], ["#173b78", "#16803c"])
        for bar in bars:
            self.assertEqual(bar["mark"]["type"], "rect")
            self.assertEqual(bar["encoding"]["x"]["field"], "Sākums UTC")
            self.assertEqual(bar["encoding"]["x2"]["field"], "Beigas UTC")
            self.assertEqual(bar["encoding"]["y2"]["datum"], 0)
            self.assertEqual(bar["encoding"]["x"]["scale"]["type"], "utc")
            self.assertTrue(all(tick["utc"] for tick in bar["encoding"]["x"]["axis"]["values"]))
        app.button[0].click().run()
        self.assertEqual(len(self.calls), 3)
        self.clock += 1800
        app.button[0].click().run()
        self.assertEqual(len(app.exception), 0)
        self.assertEqual(len(self.calls), 4)

    def test_met_fallback_without_open_forecast(self):
        self.failed.add("open")
        app = self.app()
        self.assertEqual(len(app.exception), 0)
        self.assertEqual(len(app.metric), 5)
        self.assertTrue(any("Open-Meteo: dati nav pieejami" in w.value for w in app.warning))
        self.assertTrue(any("dienu tabula: MET Norway" in c.value for c in app.caption))

    def test_invalid_open_forecast_uses_met(self):
        self.forecast["daily"]["time"] = []
        app = self.app()
        self.assertEqual(len(app.exception), 0)
        self.assertEqual(len(app.metric), 5)
        self.assertTrue(any("nederīgu prognozi" in w.value for w in app.warning))
        self.assertTrue(any("dienu tabula: MET Norway" in c.value for c in app.caption))

    def test_missing_current_field_uses_met(self):
        del self.forecast["current"]["pressure_msl"]
        app = self.app()
        self.assertEqual(len(app.exception), 0)
        self.assertTrue(any("nederīgu prognozi" in w.value for w in app.warning))
        self.assertTrue(any("dienu tabula: MET Norway" in c.value for c in app.caption))

    def test_fresh_met_is_preferred_over_stale_open_meteo(self):
        app = self.app()
        self.clock += 1800
        self.failed.add("open")
        app.run()
        self.assertEqual(len(app.exception), 0)
        self.assertTrue(any("dienu tabula: MET Norway" in c.value for c in app.caption))
        self.assertTrue(any("Open-Meteo: tiek izmantoti pēdējie saglabātie dati" in w.value
                            for w in app.warning))
        self.assertEqual(len(self.calls), 4)

    def test_stale_data_remains_visible_if_both_fail(self):
        app = self.app()
        self.clock += 10800
        self.failed.update(("open", "met"))
        app.button[0].click().run()
        self.assertEqual(len(app.exception), 0)
        self.assertEqual(len(app.metric), 5)
        self.assertEqual(len(app.warning), 2)
        self.assertTrue(all("pēdējie saglabātie dati" in w.value for w in app.warning))
        calls = len(self.calls)
        app.button[0].click().run()
        self.assertEqual(len(self.calls), calls)

    def test_both_sources_fail_without_cached_data(self):
        self.failed.update(("open", "met"))
        app = self.app()
        self.assertEqual(len(app.exception), 0)
        self.assertEqual(len(app.metric), 0)
        self.assertTrue(any("Neizdevās iegūt" in e.value for e in app.error))


if __name__ == "__main__":
    unittest.main()
