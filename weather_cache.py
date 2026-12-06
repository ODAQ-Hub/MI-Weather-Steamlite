"""Kopīga pieprasījumu kešatmiņa ar pēdējās veiksmīgās atbildes saglabāšanu."""

from collections import OrderedDict
from dataclasses import dataclass
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from threading import Lock
from time import monotonic, sleep, time

import requests


@dataclass
class CacheEntry:
    data: object = None
    updated: float = 0
    error: requests.RequestException | None = None
    retry_at: float = 0
    not_before: float = 0


class RequestCache:
    def __init__(self, ttl, max_entries=128, force_interval=60, request_interval=0):
        self.ttl = ttl
        self.max_entries = max_entries
        self.force_interval = force_interval
        self.request_interval = request_interval
        self.last_request = None
        self.entries = OrderedDict()
        self.lock = Lock()
        self.rate_limit_error = None
        self.rate_limit_retry_at = 0

    def get(self, key, fetch, force=False, *, with_previous=False, expires_at=None):
        with self.lock:
            now = monotonic()
            entry = self.entries.get(key)
            if entry is not None:
                self.entries.move_to_end(key)
                if entry.error is not None and now < entry.retry_at:
                    return self._fallback(entry, entry.error)
                if entry.data is not None:
                    if not force and now < max(entry.updated + self.ttl, entry.not_before):
                        return entry.data, None, False
                    if force and now < entry.not_before:
                        return entry.data, None, True

            if self.rate_limit_error is not None and now < self.rate_limit_retry_at:
                return self._fallback(entry, self.rate_limit_error)

            if entry is None:
                if len(self.entries) >= self.max_entries:
                    expired = next((k for k, item in self.entries.items()
                                    if now >= max(item.not_before, item.retry_at)), None)
                    if expired is None:
                        raise requests.RequestException("Pieprasījumu kešatmiņa ir pilna; mēģini vēlāk")
                    del self.entries[expired]
                entry = CacheEntry()
                self.entries[key] = entry

            if self.last_request is not None:
                delay = self.request_interval - (monotonic() - self.last_request)
                if delay > 0:
                    sleep(delay)
            self.last_request = monotonic()
            try:
                data = fetch(entry.data) if with_previous else fetch()
            except requests.RequestException as error:
                delay = max(self.force_interval, self._retry_delay(error))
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
            delay = self.force_interval
            if expires_at is not None:
                delay = max(delay, expires_at(data) - time())
            entry.not_before = entry.updated + delay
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
