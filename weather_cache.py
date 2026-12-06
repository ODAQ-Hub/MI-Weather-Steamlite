"""Kopīga pieprasījumu kešatmiņa ar pēdējās veiksmīgās atbildes saglabāšanu."""

from collections import OrderedDict
from dataclasses import dataclass
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from threading import Lock
from time import monotonic

import requests


@dataclass
class CacheEntry:
    data: object = None
    updated: float = 0
    error: requests.RequestException | None = None
    retry_at: float = 0


class RequestCache:
    def __init__(self, ttl, max_entries=128):
        self.ttl = ttl
        self.max_entries = max_entries
        self.entries = OrderedDict()
        self.lock = Lock()
        self.rate_limit_error = None
        self.rate_limit_retry_at = 0

    def get(self, key, fetch, force=False):
        with self.lock:
            now = monotonic()
            entry = self.entries.get(key)
            if entry is not None:
                self.entries.move_to_end(key)
                if entry.error is not None and now < entry.retry_at:
                    return self._fallback(entry, entry.error)
                if entry.data is not None and not force and now - entry.updated < self.ttl:
                    return entry.data, None, False

            if self.rate_limit_error is not None and now < self.rate_limit_retry_at:
                return self._fallback(entry, self.rate_limit_error)

            if entry is not None and entry.data is not None and force and now - entry.updated < 60:
                return entry.data, None, True

            if entry is None:
                entry = CacheEntry()
                self.entries[key] = entry
                if len(self.entries) > self.max_entries:
                    self.entries.popitem(last=False)

            try:
                data = fetch()
            except requests.RequestException as error:
                delay = self._retry_delay(error)
                entry.error = error
                entry.retry_at = monotonic() + delay
                if error.response is not None and error.response.status_code == 429:
                    self.rate_limit_error = error
                    self.rate_limit_retry_at = entry.retry_at
                return self._fallback(entry, error)

            entry.data = data
            entry.updated = monotonic()
            entry.error = None
            entry.retry_at = 0
            return data, None, False

    @staticmethod
    def _fallback(entry, error):
        if entry is None or entry.data is None:
            raise error
        return entry.data, error, False

    @staticmethod
    def _retry_delay(error):
        delay = 60.0
        if error.response is None or error.response.status_code != 429:
            return delay
        retry_after = error.response.headers.get("Retry-After")
        if not retry_after:
            return delay
        try:
            return max(delay, float(retry_after))
        except ValueError:
            try:
                retry_time = parsedate_to_datetime(retry_after)
                if retry_time.tzinfo is None:
                    retry_time = retry_time.replace(tzinfo=timezone.utc)
                return max(delay, (retry_time - datetime.now(timezone.utc)).total_seconds())
            except (TypeError, ValueError, OverflowError):
                return delay
