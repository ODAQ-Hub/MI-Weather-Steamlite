import unittest
from unittest.mock import Mock, patch

import requests

from weather_cache import RequestCache


def rate_limit(retry_after="300"):
    response = requests.Response()
    response.status_code = 429
    response.headers["Retry-After"] = retry_after
    return requests.HTTPError("429 Too Many Requests", response=response)


class RequestCacheTests(unittest.TestCase):
    def setUp(self):
        self.now = 100.0
        self.clock = patch("weather_cache.monotonic", side_effect=lambda: self.now)
        self.clock.start()
        self.addCleanup(self.clock.stop)
        self.cache = RequestCache(ttl=1200)

    def test_expiration_and_manual_refresh(self):
        fetch = Mock(side_effect=[{"version": 1}, {"version": 2}, {"version": 3}])
        self.assertEqual(self.cache.get("riga", fetch)[0], {"version": 1})
        self.now += 59
        self.assertTrue(self.cache.get("riga", fetch, force=True)[2])
        self.assertEqual(fetch.call_count, 1)
        self.now += 1
        self.assertEqual(self.cache.get("riga", fetch, force=True)[0], {"version": 2})
        self.now += 1199
        self.assertEqual(self.cache.get("riga", fetch)[0], {"version": 2})
        self.now += 1
        self.assertEqual(self.cache.get("riga", fetch)[0], {"version": 3})
        self.assertEqual(fetch.call_count, 3)

    def test_stale_data_and_rate_limit_are_shared_between_keys(self):
        fetch = Mock(return_value={"version": 1})
        self.cache.get(("riga", 7), fetch)
        self.cache.get(("riga", 14), fetch)
        self.now += 1200
        error = rate_limit()
        fetch.side_effect = error

        data, warning, _ = self.cache.get(("riga", 7), fetch)
        self.assertEqual(data, {"version": 1})
        self.assertIs(warning, error)
        self.assertEqual(self.cache.get(("riga", 14), fetch)[1], error)
        with self.assertRaises(requests.HTTPError):
            self.cache.get(("liepaja", 7), fetch)
        self.assertEqual(fetch.call_count, 3)

        self.now += 299
        self.cache.get(("riga", 7), fetch, force=True)
        self.assertEqual(fetch.call_count, 3)
        self.now += 1
        fetch.side_effect = None
        fetch.return_value = {"version": 2}
        self.assertEqual(self.cache.get(("riga", 7), fetch)[0], {"version": 2})
        self.assertEqual(fetch.call_count, 4)

    def test_failed_first_request_is_not_cached_as_success(self):
        fetch = Mock(side_effect=requests.ConnectionError("offline"))
        with self.assertRaises(requests.ConnectionError):
            self.cache.get("riga", fetch)
        with self.assertRaises(requests.ConnectionError):
            self.cache.get("riga", fetch, force=True)
        self.assertEqual(fetch.call_count, 1)
        self.now += 60
        fetch.side_effect = None
        fetch.return_value = []
        self.assertEqual(self.cache.get("riga", fetch)[0], [])


if __name__ == "__main__":
    unittest.main()
