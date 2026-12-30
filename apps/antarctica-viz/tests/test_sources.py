import os
import tempfile
import unittest
import urllib.error
from pathlib import Path
from unittest import mock

from antarctic_viz import sources


class FakeResponse:
    def __init__(self, body: bytes):
        self.body = body

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def read(self):
        return self.body


class TestCatalog(unittest.TestCase):
    def test_reader_temperature_builds_station_url(self):
        ds = sources.reader_temperature("Syowa")
        self.assertTrue(ds.url.endswith("/Syowa.All.temperature.txt"))
        self.assertIn("昭和基地", ds.title)

    def test_reader_temperature_rejects_unknown_station(self):
        with self.assertRaises(KeyError):
            sources.reader_temperature("Atlantis")

    def test_reader_series_picks_the_element_file(self):
        wind = sources.reader_series("Syowa", "wind_speed")
        self.assertTrue(wind.url.endswith("/Syowa.All.wind_speed.txt"))
        self.assertIn("風速", wind.title)
        self.assertTrue(
            sources.reader_series("Syowa", "pressure").url.endswith("/Syowa.All.msl_pressure.txt")
        )

    def test_plateau_stations_use_station_level_pressure(self):
        for station in ("Amundsen_Scott", "Vostok"):
            url = sources.reader_series(station, "pressure").url
            self.assertTrue(url.endswith(f"/{station}.All.station_level_pressure.txt"))

    def test_ozone_daily_builds_year_url(self):
        ds = sources.ozone_hole_daily(2024)
        self.assertIn("to3areas_2024_", ds.url)
        self.assertEqual(ds.key, "ozone_hole_daily_2024")

    def test_jma_report_url_pads_the_month(self):
        self.assertEqual(
            sources.jma_report_url(2026, 2), "https://www.data.jma.go.jp/antarctic/ant202602.html"
        )
        self.assertIn(sources.JMA_SYOWA_REPORTS, sources.CATALOG)

    def test_catalog_keys_are_unique(self):
        keys = [d.key for d in sources.CATALOG]
        self.assertEqual(len(keys), len(set(keys)))


class CacheCase(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.cache = Path(tmp.name)

    def write_cache(self, url: str, text: str, *, stale: bool = False) -> None:
        path = sources.cache_path(url, self.cache)
        path.write_text(text, encoding="utf-8")
        if stale:
            os.utime(path, (0, 0))


class TestFetchText(CacheCase):
    URL = "https://x/a"

    def setUp(self):
        super().setUp()
        self.requests = []

    def online(self, request, timeout):
        self.requests.append(request)
        return FakeResponse(b"downloaded")

    def offline(self, request, timeout):
        self.requests.append(request)
        raise urllib.error.URLError("offline")

    def fetch(self, opener, **kwargs):
        return sources.fetch_text(self.URL, cache_dir=self.cache, opener=opener, **kwargs)

    def test_downloads_and_writes_cache(self):
        self.cache = self.cache / "created on demand"
        self.assertEqual(self.fetch(self.online), "downloaded")
        self.assertEqual(self.requests[0].full_url, self.URL)
        self.assertEqual(self.requests[0].get_header("User-agent"), sources.USER_AGENT)
        cached = sources.cache_path(self.URL, self.cache).read_text(encoding="utf-8")
        self.assertEqual(cached, "downloaded")

    def test_fresh_cache_skips_download(self):
        self.write_cache(self.URL, "cached")
        self.assertEqual(self.fetch(self.online), "cached")
        self.assertEqual(self.requests, [])

    def test_stale_cache_is_refreshed(self):
        self.write_cache(self.URL, "cached", stale=True)
        self.assertEqual(self.fetch(self.online), "downloaded")

    def test_stale_cache_is_used_when_offline(self):
        self.write_cache(self.URL, "cached")
        self.assertEqual(self.fetch(self.offline, max_age=0), "cached")
        self.assertEqual(len(self.requests), 1)

    def test_server_error_without_cache_names_the_provider(self):
        def unavailable(request, timeout):
            raise urllib.error.HTTPError(request.full_url, 503, "Service Unavailable", {}, None)

        with self.assertRaises(sources.FetchError) as ctx:
            self.fetch(unavailable)
        self.assertIn("HTTP 503", str(ctx.exception))
        self.assertIn("提供元", str(ctx.exception))

    def test_offline_without_cache_raises_fetch_error(self):
        with self.assertRaises(sources.FetchError):
            self.fetch(self.offline)


class TestIsFresh(CacheCase):
    def test_is_fresh_follows_cache_age(self):
        url = "https://x/a"
        self.assertFalse(sources.is_fresh(url, cache_dir=self.cache))
        self.write_cache(url, "cached")
        self.assertTrue(sources.is_fresh(url, cache_dir=self.cache))
        self.write_cache(url, "cached", stale=True)
        self.assertFalse(sources.is_fresh(url, cache_dir=self.cache))


class TestFetchMany(CacheCase):
    def test_downloads_are_paced_and_failures_collected(self):
        def fetch(url, **kwargs):
            if url.endswith("bad"):
                raise sources.FetchError(f"offline: {url}")
            return f"body of {url}"

        sleeps = []
        self.write_cache("https://x/cached", "cached")
        urls = ["https://x/cached", "https://x/a", "https://x/bad", "https://x/b"]
        with mock.patch.object(sources, "fetch_text", side_effect=fetch):
            results = sources.fetch_many(urls, cache_dir=self.cache, sleep=sleeps.append)
        self.assertEqual(results["https://x/a"], "body of https://x/a")
        self.assertIsInstance(results["https://x/bad"], sources.FetchError)
        self.assertEqual(list(results), urls)
        # Three downloads: no pause before the first, one before each of the others.
        self.assertEqual(sleeps, [sources.REQUEST_INTERVAL] * 2)
