import unittest
from datetime import date

import pandas as pd

from antarctic_viz import analysis, charts, parsers
from tests.helpers import (
    edc_text,
    gml_text,
    ice_core_co2_text,
    ozone_daily_text,
    reader_text,
    sea_ice_text,
)


def first_dataset(spec):
    """The data rows embedded in a chart spec that has one (main) dataset."""
    return next(iter(spec["datasets"].values()))


class TestCharts(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.monthly = parsers.parse_reader_monthly(reader_text(1975, 2000))
        clim = analysis.monthly_climatology(cls.monthly, (1981, 1990))
        cls.anomalies = analysis.monthly_anomalies(cls.monthly, clim)
        cls.daily = parsers.parse_sea_ice_daily(sea_ice_text(1990))

    def test_break_gaps_inserts_null_inside_outages_only(self):
        gappy = self.monthly[~self.monthly["date"].dt.year.between(1980, 1983)]
        broken = charts.break_gaps(gappy)
        self.assertEqual(len(broken), len(gappy) + 1)
        filler = broken[broken["value"].isna()]["date"].iloc[0]
        self.assertTrue(1980 <= filler.year <= 1983)
        self.assertIs(charts.break_gaps(self.monthly), self.monthly)
        short = self.monthly.head(2)
        self.assertIs(charts.break_gaps(short), short)

    def test_time_series_layers(self):
        trend = analysis.linear_trend(self.monthly)
        plain = charts.time_series(self.monthly, "T").to_dict()
        full = charts.time_series(
            self.monthly,
            "T",
            smooth=analysis.rolling_mean(self.monthly, 12),
            trend=analysis.trend_line(self.monthly, trend),
        ).to_dict()
        self.assertEqual(len(plain["layer"]), 1)
        self.assertEqual(len(full["layer"]), 3)

    def test_year_overlay_colors_highlighted_years_in_order(self):
        days = analysis.with_day_of_year(self.daily)
        band = analysis.daily_climatology_band(self.daily, (1991, 2000))
        spec = charts.year_overlay(days, band, [2025, 2024], "E").to_dict()
        focus = spec["layer"][-1]["encoding"]["color"]["scale"]
        self.assertEqual(focus["domain"], ["2025", "2024"])
        self.assertEqual(focus["range"], charts.SERIES[:2])
        without_band = charts.year_overlay(days, None, [], "E").to_dict()
        self.assertEqual(len(without_band["layer"]), 2)

    def test_anomaly_heatmap_can_reverse_poles(self):
        normal = charts.anomaly_heatmap(self.anomalies, "A").to_dict()
        flipped = charts.anomaly_heatmap(self.anomalies, "A", reverse=True).to_dict()
        self.assertEqual(normal["encoding"]["color"]["scale"]["range"][0], charts.COLD)
        self.assertEqual(flipped["encoding"]["color"]["scale"]["range"][0], charts.WARM)

    def test_anomaly_heatmap_all_zero_uses_unit_domain(self):
        flat = self.anomalies.assign(anomaly=0.0)
        spec = charts.anomaly_heatmap(flat, "A").to_dict()
        self.assertEqual(spec["encoding"]["color"]["scale"]["domain"], [-1.0, 0, 1.0])

    def test_anomaly_bars_can_reverse_poles(self):
        normal = charts.anomaly_bars(self.anomalies, "A").to_dict()
        flipped = charts.anomaly_bars(self.anomalies, "A", reverse=True).to_dict()
        self.assertEqual(normal["encoding"]["color"]["condition"]["value"], charts.COLD)
        self.assertEqual(flipped["encoding"]["color"]["condition"]["value"], charts.WARM)

    def test_other_charts_serialize(self):
        yearly = self.anomalies.groupby("year", as_index=False)["anomaly"].mean()
        lines = yearly.rename(columns={"anomaly": "value"}).assign(station="A")
        cases = {
            "seasonal_bars": charts.seasonal_bars(analysis.seasonal_cycle(self.monthly), "S"),
            "annual_extremes": charts.annual_extremes(analysis.annual_summary(self.daily), "E"),
            "multi_line": charts.multi_line(lines, "station", "T", ["A"]),
            "simple_bars": charts.simple_bars(yearly, "year", "anomaly", "A"),
        }
        for name, chart in cases.items():
            with self.subTest(chart=name):
                self.assertIn("$schema", chart.to_dict())

    def test_fill_missing_years_inserts_nulls_per_group(self):
        lines = pd.DataFrame(
            {"year": [2000, 2001, 2004, 2000, 2001], "value": [1.0] * 5, "station": list("AAABB")}
        )
        filled = charts.fill_missing_years(lines, "station")
        self.assertEqual(filled[filled["station"] == "A"]["year"].tolist(), list(range(2000, 2005)))
        self.assertEqual(int(filled["value"].isna().sum()), 2)
        self.assertEqual(len(filled[filled["station"] == "B"]), 2)

    def test_trend_caption(self):
        caption = charts.trend_caption(analysis.Trend(0.05, 0.0, 0.5, 10), "°C")
        self.assertIn("+0.500 °C/10年", caption)
        self.assertIn("n = 10", caption)


class TestOzoneChart(unittest.TestCase):
    def test_season_draws_band_mean_max_and_observed_days_only(self):
        daily = parsers.parse_ozone_daily(ozone_daily_text(2024, date(2024, 9, 30)))
        spec = charts.ozone_season(daily).to_dict()
        self.assertEqual(len(spec["layer"]), 4)
        self.assertEqual(spec["layer"][0]["mark"]["type"], "area")
        observed = spec["datasets"][spec["layer"][-1]["data"]["name"]]
        self.assertEqual(len(observed), 274)  # Jan 1 - Sep 30, leap year


class TestIceCoreCharts(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.co2 = parsers.parse_ice_core_co2(ice_core_co2_text())
        cls.temperature = parsers.parse_edc_temperature(edc_text())

    def test_paleo_co2_reference_line_is_optional(self):
        self.assertEqual(len(charts.paleo_co2(self.co2).to_dict()["layer"]), 1)
        spec = charts.paleo_co2(self.co2, modern=424.0).to_dict()
        self.assertEqual(len(spec["layer"]), 3)
        self.assertIn("現在 424 ppm", str(spec))

    def test_paleo_axes_run_past_to_present(self):
        spec = charts.paleo_temperature(self.temperature).to_dict()
        self.assertTrue(spec["encoding"]["x"]["scale"]["reverse"])

    def test_recent_co2_joins_instrumental_after_since_year(self):
        instrumental = analysis.instrumental_as_age(parsers.parse_gml_monthly(gml_text(1976, 1980)))
        spec = charts.recent_co2(self.co2, instrumental, since_year=1000).to_dict()
        rows = first_dataset(spec)
        self.assertEqual({r["source"] for r in rows}, {"アイスコア", "南極点 直接観測"})
        self.assertGreaterEqual(min(r["year"] for r in rows), 1000)
        ice_only = charts.recent_co2(self.co2, None, since_year=0).to_dict()
        rows = first_dataset(ice_only)
        self.assertEqual({r["source"] for r in rows}, {"アイスコア"})

    def test_scatter_encodes_co2_against_temperature(self):
        pairs = analysis.paired_on_ages(self.co2, self.temperature)
        spec = charts.co2_temperature_scatter(pairs).to_dict()
        self.assertEqual(spec["encoding"]["x"]["field"], "co2")
        self.assertEqual(spec["encoding"]["y"]["field"], "temperature")


class TestReportCharts(unittest.TestCase):
    def test_anomaly_heatmap_shows_report_notes(self):
        anomalies = pd.DataFrame(
            {"year": [2020], "month": [1], "value": [1.0], "anomaly": [0.5], "note": ["晴れ"]}
        )
        tooltips = charts.anomaly_heatmap(anomalies, "A").to_dict()["encoding"]["tooltip"]
        self.assertEqual(tooltips[-1]["title"], "概況")
        plain = charts.anomaly_heatmap(anomalies.drop(columns="note"), "A").to_dict()
        self.assertNotIn("概況", [t["title"] for t in plain["encoding"]["tooltip"]])

    def test_blizzard_grid_kinds_and_counts(self):
        events = pd.DataFrame(
            {
                "year": [2020, 2020, 2020],
                "month": [1, 2, 3],
                "blizzard_count": [3.5, None, None],
                "ブリザード": [True, True, False],
            }
        )
        spec = charts.blizzard_grid(events).to_dict()
        rows = first_dataset(spec)
        self.assertEqual([r["kind"] for r in rows], charts.BLIZZARD_KINDS)
        self.assertEqual([r["label"] for r in rows], ["3.5", "", ""])

    def test_count_heatmap_keeps_the_given_column_order(self):
        counts = pd.DataFrame({"year": [2020, 2020], "event": ["a", "b"], "value": [3, 0]})
        spec = charts.count_heatmap(counts, "event", "year", "月数", ["a", "b"]).to_dict()
        self.assertEqual(spec["layer"][0]["encoding"]["x"]["sort"], ["a", "b"])

    def test_expression_matrix_counts_label_pairs(self):
        table = pd.DataFrame({"text_label": ["高い", "高い"], "computed_label": ["高い", "平年並"]})
        labels = ["低い", "平年並", "高い"]
        spec = charts.expression_matrix(table, labels).to_dict()
        self.assertEqual(spec["layer"][0]["encoding"]["x"]["scale"]["domain"], labels)
        rows = first_dataset(spec)
        self.assertEqual(sorted(r["value"] for r in rows), [1, 1])
