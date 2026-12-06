import unittest
from datetime import datetime, timedelta
from unittest.mock import Mock, patch

import requests
from streamlit.testing.v1 import AppTest


class WeatherAppTests(unittest.TestCase):
    def test_refresh_failure_displays_last_successful_forecast(self):
        start = datetime(2026, 12, 1)
        dates = [(start + timedelta(days=i)).strftime("%Y-%m-%d") for i in range(7)]
        hours = [(start + timedelta(hours=i)).strftime("%Y-%m-%dT%H:%M") for i in range(168)]
        forecast = {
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
                "time": hours, "temperature_2m": [1] * 168, "precipitation": [0] * 168,
            },
        }
        city = {"name": "Rīga", "country": "Latvija", "latitude": 56.946, "longitude": 24.10589}
        clock = [100.0]
        failed = [False]
        calls = []

        def request(url, **kwargs):
            calls.append(url)
            response = Mock()
            if "geocoding" in url:
                response.json.return_value = {"results": [city]}
            elif failed[0]:
                error_response = requests.Response()
                error_response.status_code = 429
                error_response.headers["Retry-After"] = "300"
                response.raise_for_status.side_effect = requests.HTTPError(
                    "429 Too Many Requests", response=error_response
                )
            else:
                response.json.return_value = forecast
            return response

        with patch("requests.get", side_effect=request), patch(
            "weather_cache.monotonic", side_effect=lambda: clock[0]
        ):
            app = AppTest.from_file("weather_streamlit.py", default_timeout=90).run()
            self.assertEqual(len(app.exception), 0)
            self.assertEqual(len(app.metric), 5)
            self.assertEqual(len(calls), 2)

            app.run()
            self.assertEqual(len(calls), 2)
            clock[0] += 61
            failed[0] = True
            app.button[0].click().run()
            self.assertEqual(len(app.exception), 0)
            self.assertEqual(len(app.metric), 5)
            self.assertIn("pēdējā veiksmīgā prognoze", app.warning[0].value)
            self.assertEqual(len(calls), 3)

            app.button[0].click().run()
            self.assertEqual(len(calls), 3)
            self.assertIn("pēdējā veiksmīgā prognoze", app.warning[0].value)

            app.slider[0].set_value(8).run()
            self.assertEqual(len(app.metric), 0)
            self.assertIn("Neizdevās iegūt laika datus", app.error[0].value)
            self.assertEqual(len(calls), 3)

            app.slider[0].set_value(7).run()
            clock[0] += 300
            failed[0] = False
            app.button[0].click().run()
            self.assertEqual(len(app.exception), 0)
            self.assertEqual(len(app.warning), 0)
            self.assertEqual(len(app.metric), 5)
            self.assertEqual(len(calls), 4)


if __name__ == "__main__":
    unittest.main()
