import unittest
from datetime import datetime, timezone
from unittest.mock import Mock, patch

import pandas as pd
import requests

from met_weather import fetch_met, normalize_met, precipitation_series


def met_fixture():
    times = ["2026-12-01T00:00:00Z", "2026-12-01T01:00:00Z", "2026-12-01T07:00:00Z"]
    return {"properties": {"meta": {"updated_at": times[0]}, "timeseries": [
        {"time": times[0], "data": {
            "instant": {"details": {"air_temperature": -2, "wind_speed": 3}},
            "next_1_hours": {"summary": {"symbol_code": "clearsky_night"},
                             "details": {"precipitation_amount": 1}},
        }},
        {"time": times[1], "data": {
            "instant": {"details": {"air_temperature": 4, "relative_humidity": 80}},
            "next_6_hours": {"summary": {"symbol_code": "cloudy"},
                             "details": {"precipitation_amount": 6}},
        }},
        {"time": times[2], "data": {"instant": {"details": {"air_temperature": 3}}}},
    ]}}


class MetWeatherTests(unittest.TestCase):
    def test_request_identification_coordinates_and_conditional_response(self):
        response = Mock(status_code=200, headers={
            "Last-Modified": "Tue, 01 Dec 2026 00:00:00 GMT",
            "Expires": "Tue, 01 Dec 2026 03:00:00 GMT",
        })
        response.json.return_value = met_fixture()
        with patch("met_weather.requests.get", return_value=response) as get:
            previous = fetch_met(56.946012, 24.105899)
            self.assertEqual(get.call_args.kwargs["params"], {"lat": 56.946, "lon": 24.1058})
            self.assertIn("github.com/ODAQ-Hub/MI-Weather-Steamlite", get.call_args.kwargs["headers"]["User-Agent"])
            self.assertGreater(previous["expires"], 0)
            response.status_code = 304
            response.headers = {}
            result = fetch_met(56.946012, 24.105899, previous)
            self.assertIs(result["payload"], previous["payload"])
            self.assertEqual(get.call_args.kwargs["headers"]["If-Modified-Since"], previous["last_modified"])

    def test_invalid_forecast_is_reported(self):
        response = Mock(status_code=200, headers={})
        response.json.return_value = {"properties": {"timeseries": []}}
        with patch("met_weather.requests.get", return_value=response):
            with self.assertRaises(requests.RequestException):
                fetch_met(56, 24)

    def test_malformed_nested_forecast_is_rejected(self):
        response = Mock(status_code=200, headers={})
        payload = met_fixture()
        payload["properties"]["timeseries"][0]["data"]["instant"] = None
        response.json.return_value = payload
        with patch("met_weather.requests.get", return_value=response):
            with self.assertRaises(requests.RequestException):
                fetch_met(56, 24)

    def test_met_time_zone_intervals_and_incomplete_day(self):
        city = {"latitude": 56.946, "longitude": 24.10589, "timezone": "Europe/Riga"}
        met = normalize_met(met_fixture(), city, 14, now=datetime(2026, 12, 1, tzinfo=timezone.utc))
        self.assertEqual(met["hourly"]["time"][0], "2026-12-01T02:00:00")
        self.assertEqual(len(met["daily"]["time"]), 1)
        self.assertEqual(met["daily"]["temperature_2m_min"], [-2])
        self.assertEqual(met["daily"]["temperature_2m_max"], [4])
        self.assertEqual(met["daily"]["precipitation_sum"], [None])
        self.assertEqual([p["hours"] for p in met["periods"]], [1, 6])

    def test_precipitation_compares_equal_intervals_and_keeps_tail(self):
        city = {"latitude": 0, "longitude": 0, "timezone": "UTC"}
        met = normalize_met(met_fixture(), city, 7, now=datetime(2026, 12, 1, tzinfo=timezone.utc))
        times = pd.date_range("2026-12-01", periods=10, freq="h")
        open_data = {"hourly": {
            "time": times.strftime("%Y-%m-%dT%H:%M").tolist(),
            "precipitation": [1] * 10,
        }}
        frame = precipitation_series(open_data, met, "UTC", 7)
        six = frame[(frame["Avots"] == "Open-Meteo") & (frame["Periods"] == "6 h")]
        self.assertEqual(six["Nokrišņi mm"].tolist(), [6])
        self.assertEqual(six["Laiks"].iloc[0], pd.Timestamp("2026-12-01T07:00"))
        self.assertEqual((six["Beigas UTC"] - six["Sākums UTC"]).iloc[0], pd.Timedelta(hours=6))
        self.assertEqual(six["MET Norway mm"].tolist(), [6])
        tail = frame[(frame["Avots"] == "Open-Meteo") & (frame["Laiks"] == pd.Timestamp("2026-12-01T09:00"))]
        self.assertEqual(tail["Periods"].tolist(), ["1 h"])
        self.assertEqual((tail["Beigas UTC"] - tail["Sākums UTC"]).iloc[0], pd.Timedelta(hours=1))
        self.assertEqual(tail["MET Norway"].tolist(), ["Nav datu"])

    def test_polar_sun_events_are_missing_not_fabricated(self):
        city = {"latitude": 89, "longitude": 0, "timezone": "UTC"}
        met = normalize_met(met_fixture(), city, 7, now=datetime(2026, 12, 1, tzinfo=timezone.utc))
        self.assertEqual(met["daily"]["sunrise"], [None])
        self.assertEqual(met["daily"]["sunset"], [None])

    def test_precipitation_respects_clock_change(self):
        open_data = {"hourly": {
            "time": ["2026-10-25T02:00", "2026-10-25T03:00",
                     "2026-10-25T03:00", "2026-10-25T04:00"],
            "precipitation": [1, 2, 3, 4],
        }}
        frame = precipitation_series(open_data, None, "Europe/Riga", 1)
        self.assertEqual(frame["Nokrišņi mm"].tolist(), [1, 2, 3, 4])
        self.assertEqual(frame["segments"].nunique(), 1)
        self.assertTrue(((frame["Beigas UTC"] - frame["Sākums UTC"]) == pd.Timedelta(hours=1)).all())
        self.assertIn("+0300", frame["Sākums"].iloc[2])
        self.assertIn("+0200", frame["Beigas"].iloc[2])


if __name__ == "__main__":
    unittest.main()
