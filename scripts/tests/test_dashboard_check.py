"""Tests for scripts/dashboard-check.py: the checks DSH-01 to DSH-14.

Expected ids, severities and exit codes come from
data-dashboards/references/dashboard-check.md.
"""

import copy
import json
import os
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import script_runs  # noqa: E402

REPO_ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
CHECKER = os.path.join(REPO_ROOT, "scripts", "dashboard-check.py")

_GOOD = {
    "dashboard": {
        "title": "Support queue health",
        "audience": "support team leads",
        "decision": "whether to move agents onto the queue this week",
        "timezone": "UTC",
        "shared_across_tenants": True,
        "tenant_filter": {"column": "tenant_id", "enforced_by": "row_level_security"},
        "freshness": {"shown": True, "field": "max(loaded_at)", "stale_after_minutes": 90},
        "refresh_seconds": 3600,
        "data_update_seconds": 3600,
        "palette": {"background": "#ffffff", "text": "#1a1a1a", "colors": ["#1f5fa8", "#b3261e"]},
        "panels": [
            {"id": "resolution-rate", "metric": "ticket_resolution_rate", "question": "trend",
             "chart": "line",
             "time_window": {"range": "28d", "bucket": "1d", "incomplete_period": "excluded"},
             "threshold": {"value": 0.9, "source": "SLO support-resolution"},
             "color_meaning": "below or above the SLO",
             "redundant_cues": ["label", "threshold line"]},
            {"id": "first-reply", "metric": "first_reply_latency", "question": "trend",
             "chart": "line", "aggregation": "p95",
             "time_window": {"range": "7d", "bucket": "1h", "incomplete_period": "marked"}},
        ],
    },
    "metrics": {
        "ticket_resolution_rate": {
            "definition": "tickets resolved in the window divided by tickets opened in the window",
            "type": "ratio", "numerator": "tickets resolved", "denominator": "tickets opened",
            "unit": "ratio", "grain": "ticket", "owner": "support-ops", "filters": ["spam excluded"]},
        "first_reply_latency": {
            "definition": "time from ticket opened to first agent reply",
            "type": "latency", "unit": "s", "grain": "ticket", "owner": "support-ops",
            "filters": []},
    },
}


def good_spec():
    """A spec that produces no finding at all; a fresh copy on each call."""
    return copy.deepcopy(_GOOD)


def run_raw(text_or_bytes, *args, env=None):
    """Write the spec file as given and run the checker on it."""
    with tempfile.TemporaryDirectory() as tmp:
        path = os.path.join(tmp, "spec.json")
        if isinstance(text_or_bytes, bytes):
            with open(path, "wb") as f:
                f.write(text_or_bytes)
        else:
            with open(path, "w", encoding="utf-8") as f:
                f.write(text_or_bytes)
        return run_args([path] + list(args), cwd=tmp, env=env)


def run_args(args, cwd=None, env=None):
    return subprocess.run(
        [sys.executable, CHECKER] + list(args), cwd=cwd or tempfile.gettempdir(),
        capture_output=True, text=True, encoding="utf-8", errors="replace",
        timeout=script_runs.RUN_TIMEOUT_SECONDS, env=env)


def run_spec(spec, *args):
    """Run the checker with --json on a spec dict; return (process, parsed output)."""
    proc = run_raw(json.dumps(spec, ensure_ascii=False), "--json", *args)
    try:
        out = json.loads(proc.stdout)
    except ValueError:
        out = None
    return proc, out


def findings(out, check_id, severity=None):
    return [f for f in out["findings"]
            if f["id"] == check_id and (severity is None or f["severity"] == severity)]


class CheckCase(unittest.TestCase):
    def check(self, spec, *args):
        proc, out = run_spec(spec, *args)
        self.assertIsNotNone(out, f"no JSON output; exit {proc.returncode}; stderr {proc.stderr!r}")
        return proc, out

    def assertFinding(self, spec, check_id, severity, *args):
        proc, out = self.check(spec, *args)
        self.assertTrue(findings(out, check_id, severity),
                        f"expected {severity} {check_id}; got {[(f['id'], f['severity']) for f in out['findings']]}")
        if severity == "FAIL":
            self.assertEqual(proc.returncode, 1)
        return out

    def assertNoFinding(self, spec, check_id, *args):
        _, out = self.check(spec, *args)
        self.assertFalse(findings(out, check_id), f"unexpected {check_id}: {findings(out, check_id)}")
        return out

    def assertWarnOnly(self, spec, check_id):
        out = self.assertFinding(spec, check_id, "WARN")
        self.assertFalse(findings(out, check_id, "FAIL"))


def panel(spec, i=0):
    return spec["dashboard"]["panels"][i]


def metric(spec, name="ticket_resolution_rate"):
    return spec["metrics"][name]


class GoodSpec(CheckCase):
    def test_good_spec_has_no_finding_and_exits_0(self):
        proc, out = self.check(good_spec())
        self.assertEqual(out["findings"], [])
        self.assertEqual((out["failed"], out["warnings"], out["panels"]), (0, 0, 2))
        self.assertEqual(proc.returncode, 0)

    def test_totals_match_findings(self):
        spec = good_spec()
        del spec["dashboard"]["audience"]
        del spec["dashboard"]["palette"]
        _, out = self.check(spec)
        sev = [f["severity"] for f in out["findings"]]
        self.assertEqual(out["failed"], sev.count("FAIL"))
        self.assertEqual(out["warnings"], sev.count("WARN"))
        for f in out["findings"]:
            self.assertEqual(set(f), {"id", "severity", "file", "line", "message", "evidence", "remediation"})
            self.assertEqual(f["line"], 0)


class Dsh01AudienceAndDecision(CheckCase):
    def test_missing_or_blank_or_wrong_type_fails(self):
        for key, value in (("audience", None), ("decision", "   "), ("decision", 42), ("audience", "")):
            with self.subTest(key=key, value=value):
                spec = good_spec()
                if value is None:
                    del spec["dashboard"][key]
                else:
                    spec["dashboard"][key] = value
                self.assertFinding(spec, "DSH-01", "FAIL")


class Dsh02MetricInCatalogue(CheckCase):
    def test_unknown_missing_or_non_string_metric_fails(self):
        for value in ("p95_latency", None, 5):
            with self.subTest(value=value):
                spec = good_spec()
                if value is None:
                    del panel(spec)["metric"]
                else:
                    panel(spec)["metric"] = value
                self.assertFinding(spec, "DSH-02", "FAIL")

    def test_message_names_panel_id_or_index(self):
        spec = good_spec()
        panel(spec, 1)["id"] = "latency-p95"
        panel(spec, 1)["metric"] = "nope"
        out = self.assertFinding(spec, "DSH-02", "FAIL")
        self.assertIn("latency-p95", findings(out, "DSH-02")[0]["message"])
        spec = good_spec()
        del panel(spec, 1)["id"]
        panel(spec, 1)["metric"] = "nope"
        out = self.assertFinding(spec, "DSH-02", "FAIL")
        self.assertIn("panels[1]", findings(out, "DSH-02")[0]["message"])


class Dsh03CatalogueFields(CheckCase):
    def test_each_required_field_missing_fails(self):
        for key in ("definition", "unit", "owner", "grain"):
            with self.subTest(key=key):
                spec = good_spec()
                del metric(spec)[key]
                self.assertFinding(spec, "DSH-03", "FAIL")

    def test_blank_field_fails(self):
        spec = good_spec()
        metric(spec)["owner"] = "  "
        self.assertFinding(spec, "DSH-03", "FAIL")

    def test_filters_absent_warns_only(self):
        spec = good_spec()
        del metric(spec)["filters"]
        self.assertWarnOnly(spec, "DSH-03")

    def test_filters_wrong_shape_fails(self):
        for value in ("x", [""], [3]):
            with self.subTest(value=value):
                spec = good_spec()
                metric(spec)["filters"] = value
                self.assertFinding(spec, "DSH-03", "FAIL")

    def test_empty_filters_list_passes(self):
        spec = good_spec()
        metric(spec)["filters"] = []
        self.assertNoFinding(spec, "DSH-03")

    def test_unused_catalogue_metric_is_not_checked(self):
        spec = good_spec()
        spec["metrics"]["unused"] = {}
        self.assertNoFinding(spec, "DSH-03")


class Dsh04RatioParts(CheckCase):
    def test_ratio_without_numerator_or_denominator_fails(self):
        cases = (
            ({"type": "ratio"}, "numerator"),
            ({"type": "simple", "unit": "percent"}, "denominator"),
            ({"type": "simple", "unit": "%"}, "numerator"),
            ({"type": "simple", "unit": "share "}, "numerator"),
            ({"type": "simple", "unit": "Fraction"}, "denominator"),
        )
        for changes, drop in cases:
            with self.subTest(changes=changes, drop=drop):
                spec = good_spec()
                metric(spec).update(changes)
                del metric(spec)[drop]
                panel(spec).pop("threshold")
                self.assertFinding(spec, "DSH-04", "FAIL")

    def test_same_numerator_and_denominator_fails(self):
        spec = good_spec()
        metric(spec)["denominator"] = "tickets resolved"
        self.assertFinding(spec, "DSH-04", "FAIL")

    def test_per_second_rate_needs_no_parts(self):
        spec = good_spec()
        m = metric(spec)
        m.update({"type": "simple", "unit": "req/s"})
        del m["numerator"], m["denominator"]
        panel(spec).pop("threshold")
        self.assertNoFinding(spec, "DSH-04")


class Dsh05LatencyPercentiles(CheckCase):
    def latency(self, panel_agg=None, metric_agg=None, unit="s", mtype="latency"):
        spec = good_spec()
        p, m = panel(spec, 1), metric(spec, "first_reply_latency")
        p.pop("aggregation", None)
        m.update({"unit": unit, "type": mtype})
        if panel_agg is not None:
            p["aggregation"] = panel_agg
        if metric_agg is not None:
            m["aggregation"] = metric_agg
        return spec

    def test_non_percentile_aggregations_fail(self):
        for agg in (None, "mean", "avg", "average", "sum", "p0", "p101"):
            with self.subTest(agg=agg):
                self.assertFinding(self.latency(panel_agg=agg), "DSH-05", "FAIL")

    def test_percentiles_median_and_max_pass(self):
        for agg in ("p95", "p99.9", "median", "max"):
            with self.subTest(agg=agg):
                self.assertNoFinding(self.latency(panel_agg=agg), "DSH-05")

    def test_panel_aggregation_wins_over_metric(self):
        self.assertNoFinding(self.latency(panel_agg="p95", metric_agg="mean"), "DSH-05")
        self.assertFinding(self.latency(panel_agg="mean", metric_agg="p95"), "DSH-05", "FAIL")
        self.assertNoFinding(self.latency(metric_agg="p99"), "DSH-05")

    def test_duration_unit_makes_a_latency_metric(self):
        for unit in ("ms", "seconds", "milliseconds", " ms "):
            with self.subTest(unit=unit):
                self.assertFinding(self.latency(panel_agg="mean", unit=unit, mtype="simple"), "DSH-05", "FAIL")

    def test_type_unit_and_aggregation_compare_in_any_case(self):
        self.assertFinding(self.latency(panel_agg="Mean", unit="MS", mtype="simple"), "DSH-05", "FAIL")
        self.assertNoFinding(self.latency(panel_agg="P95"), "DSH-05")
        spec = good_spec()
        metric(spec)["type"] = "RATIO"
        del metric(spec)["numerator"]
        self.assertFinding(spec, "DSH-04", "FAIL")

    def test_percentile_digits_must_be_ascii(self):
        self.assertFinding(self.latency(panel_agg="p\u0669\u0665"), "DSH-05", "FAIL")

    def test_count_metric_needs_no_percentile(self):
        self.assertNoFinding(self.latency(unit="count", mtype="simple"), "DSH-05")

    def test_distribution_chart_needs_no_aggregation(self):
        for chart in ("heatmap", "histogram", "box", "boxplot", "latency_heatmap"):
            with self.subTest(chart=chart):
                spec = self.latency()
                panel(spec, 1).update(chart=chart, question="distribution")
                self.assertNoFinding(spec, "DSH-05")

    def test_distribution_chart_still_checks_a_named_aggregation(self):
        spec = self.latency(panel_agg="mean")
        panel(spec, 1).update(chart="heatmap", question="distribution")
        self.assertFinding(spec, "DSH-05", "FAIL")
        spec = self.latency()
        panel(spec, 1).update(chart="line", question="distribution")
        self.assertFinding(spec, "DSH-05", "FAIL")


class Dsh06Freshness(CheckCase):
    def test_missing_or_hidden_freshness_fails(self):
        cases = (
            lambda d: d.pop("freshness"),
            lambda d: d["freshness"].update(shown=False),
            lambda d: d["freshness"].update(shown="true"),
            lambda d: d["freshness"].pop("field"),
            lambda d: d["freshness"].update(stale_after_minutes=0),
            lambda d: d["freshness"].update(stale_after_minutes=-5),
            lambda d: d["freshness"].update(stale_after_minutes="90"),
        )
        for i, change in enumerate(cases):
            with self.subTest(case=i):
                spec = good_spec()
                change(spec["dashboard"])
                self.assertFinding(spec, "DSH-06", "FAIL")

    def test_stale_age_absent_warns_only(self):
        spec = good_spec()
        del spec["dashboard"]["freshness"]["stale_after_minutes"]
        self.assertWarnOnly(spec, "DSH-06")


class Dsh07Thresholds(CheckCase):
    def test_unsourced_or_non_numeric_threshold_fails(self):
        for threshold in ({"value": 0.9}, {"value": 0.9, "source": ""},
                          {"value": "0.9", "source": "SLO"}, {"value": True, "source": "SLO"}):
            with self.subTest(threshold=threshold):
                spec = good_spec()
                panel(spec)["threshold"] = threshold
                self.assertFinding(spec, "DSH-07", "FAIL")

    def test_value_off_the_metric_scale_fails(self):
        for unit, value in (("ratio", 99), ("percent", 101), ("%", -1),
                            ("ratio ", 99), ("fraction", 99), (" Share", 99), ("Percent ", 101)):
            with self.subTest(unit=unit, value=value):
                spec = good_spec()
                metric(spec)["unit"] = unit
                panel(spec)["threshold"] = {"value": value, "source": "SLO"}
                self.assertFinding(spec, "DSH-07", "FAIL")

    def test_value_on_the_scale_passes(self):
        for unit, value in (("ratio", 1), ("percent", 99), ("count", 5000)):
            with self.subTest(unit=unit, value=value):
                spec = good_spec()
                metric(spec)["unit"] = unit
                panel(spec)["threshold"] = {"value": value, "source": "SLO"}
                self.assertNoFinding(spec, "DSH-07")

    def test_one_bad_item_in_thresholds_list_fails(self):
        spec = good_spec()
        del panel(spec)["threshold"]
        panel(spec)["thresholds"] = [{"value": 0.9, "source": "SLO"}, {"value": 0.8}]
        self.assertFinding(spec, "DSH-07", "FAIL")

    def test_thresholds_not_a_list_or_item_not_an_object_fails(self):
        for group in ("x", [1]):
            with self.subTest(thresholds=group):
                spec = good_spec()
                del panel(spec)["threshold"]
                panel(spec)["thresholds"] = group
                self.assertFinding(spec, "DSH-07", "FAIL")

    def test_fraction_on_a_percent_metric_warns_only(self):
        for unit, value in (("percent", 0.99), ("%", 0.5)):
            with self.subTest(unit=unit, value=value):
                spec = good_spec()
                metric(spec)["unit"] = unit
                panel(spec)["threshold"] = {"value": value, "source": "SLO 99 percent"}
                self.assertWarnOnly(spec, "DSH-07")
        for value in (0, 1):
            with self.subTest(unit="percent", value=value):
                spec = good_spec()
                metric(spec)["unit"] = "percent"
                panel(spec)["threshold"] = {"value": value, "source": "SLO"}
                self.assertNoFinding(spec, "DSH-07")


class Dsh08ChartAntiPatterns(CheckCase):
    def chart(self, **fields):
        spec = good_spec()
        p = panel(spec, 1)
        p.update(fields)
        p["question"] = "detail"
        return spec

    def test_3d_charts_fail(self):
        for chart in ("3d_pie", "Bar3D", "3D column"):
            with self.subTest(chart=chart):
                self.assertFinding(self.chart(chart=chart, slices=3), "DSH-08", "FAIL")

    def test_3d_beside_no_chart_word_warns_only(self):
        self.assertWarnOnly(self.chart(chart="sparkline_last_3d"), "DSH-08")
        for chart in ("pie3d", "3dcolumn", "column_3d"):
            with self.subTest(chart=chart):
                self.assertFinding(self.chart(chart=chart, slices=3), "DSH-08", "FAIL")

    def test_bar_axis_must_start_at_zero(self):
        self.assertFinding(self.chart(chart="bar", y_axis_min=10), "DSH-08", "FAIL")
        self.assertFinding(self.chart(chart="stacked_bar", y_axis_min=5), "DSH-08", "FAIL")
        self.assertNoFinding(self.chart(chart="bar", y_axis_min=0), "DSH-08")
        self.assertNoFinding(self.chart(chart="line", y_axis_min=10), "DSH-08")

    def test_pie_slice_maximum_is_five_by_default(self):
        self.assertFinding(self.chart(chart="pie", slices=6), "DSH-08", "FAIL")
        self.assertNoFinding(self.chart(chart="pie", slices=6), "DSH-08", "--max-pie-slices", "6")
        self.assertNoFinding(self.chart(chart="pie", slices=5), "DSH-08")
        self.assertFinding(self.chart(chart="donut", slices=9), "DSH-08", "FAIL")

    def test_bad_slice_counts_fail(self):
        for slices in (0, 2.5, True, "4"):
            with self.subTest(slices=slices):
                self.assertFinding(self.chart(chart="pie", slices=slices), "DSH-08", "FAIL")

    def test_pie_without_slices_and_dual_axes_warn_only(self):
        self.assertWarnOnly(self.chart(chart="pie"), "DSH-08")
        self.assertWarnOnly(self.chart(chart="line", y_axes=2), "DSH-08")
        self.assertNoFinding(self.chart(chart="line", y_axes=1), "DSH-08")


class Dsh09ColourOnly(CheckCase):
    def test_colour_without_a_second_cue_fails(self):
        for cues in (None, [], [""], "label"):
            with self.subTest(cues=cues):
                spec = good_spec()
                if cues is None:
                    del panel(spec)["redundant_cues"]
                else:
                    panel(spec)["redundant_cues"] = cues
                self.assertFinding(spec, "DSH-09", "FAIL")

    def test_second_cue_or_no_colour_meaning_passes(self):
        spec = good_spec()
        panel(spec)["redundant_cues"] = ["label"]
        self.assertNoFinding(spec, "DSH-09")
        spec = good_spec()
        del panel(spec)["color_meaning"], panel(spec)["redundant_cues"]
        self.assertNoFinding(spec, "DSH-09")


def _lin(c):
    c = c / 255
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def contrast(a, b):
    def lum(h):
        r, g, bl = (int(h[i:i + 2], 16) for i in (1, 3, 5))
        return 0.2126 * _lin(r) + 0.7152 * _lin(g) + 0.0722 * _lin(bl)
    hi, lo = sorted((lum(a), lum(b)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


class Dsh10Contrast(CheckCase):
    def palette(self, **fields):
        spec = good_spec()
        spec["dashboard"]["palette"].update(fields)
        return spec

    def test_palette_absent_warns_only(self):
        spec = good_spec()
        del spec["dashboard"]["palette"]
        self.assertWarnOnly(spec, "DSH-10")

    def test_series_colour_below_3_to_1_fails(self):
        self.assertLess(contrast("#ffff00", "#ffffff"), 3)
        self.assertLess(contrast("#959595", "#ffffff"), 3)
        self.assertFinding(self.palette(colors=["#ffff00"]), "DSH-10", "FAIL")
        self.assertFinding(self.palette(colors=["#1f5fa8", "#959595"]), "DSH-10", "FAIL")

    def test_series_colour_at_or_above_3_to_1_passes(self):
        self.assertGreaterEqual(contrast("#949494", "#ffffff"), 3)
        self.assertNoFinding(self.palette(colors=["#949494", "#888888"]), "DSH-10")

    def test_text_needs_4_5_to_1(self):
        self.assertGreater(contrast("#767676", "#ffffff"), 4.5)
        self.assertLess(contrast("#888888", "#ffffff"), 4.45)
        self.assertNoFinding(self.palette(text="#767676"), "DSH-10")
        self.assertFinding(self.palette(text="#888888"), "DSH-10", "FAIL")

    def test_short_hex_is_accepted(self):
        self.assertNoFinding(self.palette(colors=["#036"], text="#000"), "DSH-10")

    def test_bad_colours_fail(self):
        for colors in (["red"], ["#12345"], ["#gggggg"], "x"):
            with self.subTest(colors=colors):
                self.assertFinding(self.palette(colors=colors), "DSH-10", "FAIL")

    def test_bad_background_or_text_colour_fails(self):
        for fields in ({"background": "red"}, {"text": "#12"}):
            with self.subTest(fields=fields):
                self.assertFinding(self.palette(**fields), "DSH-10", "FAIL")


class Dsh11TenantFilter(CheckCase):
    def test_unstated_sharing_fails(self):
        for value in (None, "yes"):
            with self.subTest(value=value):
                spec = good_spec()
                if value is None:
                    del spec["dashboard"]["shared_across_tenants"]
                else:
                    spec["dashboard"]["shared_across_tenants"] = value
                self.assertFinding(spec, "DSH-11", "FAIL")

    def test_unshared_dashboard_needs_no_filter(self):
        spec = good_spec()
        spec["dashboard"]["shared_across_tenants"] = False
        del spec["dashboard"]["tenant_filter"]
        self.assertNoFinding(spec, "DSH-11")

    def test_filter_the_viewer_can_change_or_none_fails(self):
        cases = (
            lambda d: d.pop("tenant_filter"),
            lambda d: d["tenant_filter"].update(enforced_by="viewer_variable"),
            lambda d: d["tenant_filter"].update(column=""),
        )
        for i, change in enumerate(cases):
            with self.subTest(case=i):
                spec = good_spec()
                change(spec["dashboard"])
                self.assertFinding(spec, "DSH-11", "FAIL")

    def test_server_side_enforcement_passes(self):
        for how in ("row_level_security", "server_side_query", "per_tenant_view"):
            with self.subTest(how=how):
                spec = good_spec()
                spec["dashboard"]["tenant_filter"]["enforced_by"] = how
                self.assertNoFinding(spec, "DSH-11")


class Dsh12TimeWindows(CheckCase):
    def test_timezone(self):
        spec = good_spec()
        del spec["dashboard"]["timezone"]
        self.assertFinding(spec, "DSH-12", "FAIL")
        for zone in ("browser", "LOCAL"):
            with self.subTest(zone=zone):
                spec = good_spec()
                spec["dashboard"]["timezone"] = zone
                self.assertWarnOnly(spec, "DSH-12")
        spec = good_spec()
        spec["dashboard"]["timezone"] = "Europe/Berlin"
        self.assertNoFinding(spec, "DSH-12")

    def test_window_parts_missing_fail(self):
        cases = (
            lambda p: p.pop("time_window"),
            lambda p: p["time_window"].pop("bucket"),
            lambda p: p["time_window"].pop("incomplete_period"),
            lambda p: p["time_window"].update(incomplete_period="included"),
        )
        for i, change in enumerate(cases):
            with self.subTest(case=i):
                spec = good_spec()
                change(panel(spec))
                self.assertFinding(spec, "DSH-12", "FAIL")

    def test_incomplete_period_values_pass(self):
        for value in ("rolling", "marked", "excluded"):
            with self.subTest(value=value):
                spec = good_spec()
                panel(spec)["time_window"]["incomplete_period"] = value
                self.assertNoFinding(spec, "DSH-12")


class Dsh13ChartFitsQuestion(CheckCase):
    def test_missing_unknown_or_mismatched_question_warns_only(self):
        for question, chart in ((None, "line"), ("vibes", "line"), ("distribution", "line"), ([], "line"), ({"q": 1}, "line")):
            with self.subTest(question=question):
                spec = good_spec()
                panel(spec)["chart"] = chart
                if question is None:
                    del panel(spec)["question"]
                else:
                    panel(spec)["question"] = question
                self.assertWarnOnly(spec, "DSH-13")

    def test_matching_chart_passes(self):
        for question, chart in (("trend", "line"), ("part_to_whole", "stacked_bar")):
            with self.subTest(question=question):
                spec = good_spec()
                panel(spec).update(question=question, chart=chart)
                self.assertNoFinding(spec, "DSH-13")


class Dsh14Refresh(CheckCase):
    def refresh(self, **fields):
        spec = good_spec()
        d = spec["dashboard"]
        d.pop("refresh_seconds")
        d.pop("data_update_seconds")
        d.update(fields)
        return spec

    def test_refresh_faster_than_data_warns_only(self):
        self.assertWarnOnly(self.refresh(refresh_seconds=30, data_update_seconds=3600), "DSH-14")

    def test_equal_or_single_value_passes(self):
        self.assertNoFinding(self.refresh(refresh_seconds=3600, data_update_seconds=3600), "DSH-14")
        self.assertNoFinding(self.refresh(refresh_seconds=30), "DSH-14")

    def test_non_positive_or_non_numeric_fails(self):
        for key in ("refresh_seconds", "data_update_seconds"):
            for value in (0, "60"):
                with self.subTest(key=key, value=value):
                    fields = {"refresh_seconds": 3600, "data_update_seconds": 3600, key: value}
                    self.assertFinding(self.refresh(**fields), "DSH-14", "FAIL")


if __name__ == "__main__":
    unittest.main()
