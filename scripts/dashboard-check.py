#!/usr/bin/env python3
"""Check a dashboard spec against the data-dashboards skill.

The spec is one JSON file holding the dashboard (audience, decision, time
zone, freshness, tenant sharing, palette, panels) and the metrics catalogue
its panels read. The format is in the skill's references/dashboard-check.md.

Checks:
    DSH-01 FAIL  the dashboard names no audience or no decision.
    DSH-02 FAIL  a panel names no metric, or one that is not in the catalogue.
    DSH-03 FAIL  a metric a panel uses lacks a definition, unit, owner or
                 grain, or its filters are not a list of strings; WARN when
                 filters are not stated at all.
    DSH-04 FAIL  a ratio or percent metric lacks a numerator or denominator,
                 or names the same text for both.
    DSH-05 FAIL  a latency or duration metric is shown with an aggregation
                 that is not a percentile (p50, p95, p99, p99.9, median, max);
                 a histogram, heatmap or box plot needs none.
    DSH-06 FAIL  no freshness indicator is shown, or it names no field;
                 WARN when no stale age is given.
    DSH-07 FAIL  a threshold has no numeric value or no source (target or
                 SLO), or its value is off the metric's scale; WARN for a
                 value between 0 and 1 on a percent metric.
    DSH-08 FAIL  a 3D chart, a bar axis that does not start at 0, a pie with
                 more slices than the maximum (house default 5); WARN for a
                 3d beside no chart word, a pie with no slice count and for
                 two value axes.
    DSH-09 FAIL  colour carries a meaning with no second cue.
    DSH-10 FAIL  a palette colour below 3:1 or a text colour below 4.5:1
                 against the background (WCAG 2.2 1.4.11 and 1.4.3), or a
                 colour that is not #rgb or #rrggbb; WARN when no palette.
    DSH-11 FAIL  tenant sharing not stated, or a dashboard shared across
                 tenants without a tenant filter enforced where data is read.
    DSH-12 FAIL  no time zone, or a panel without range, bucket and an
                 incomplete-period rule; WARN for a browser or local zone.
    DSH-13 WARN  a panel's chart does not fit its stated question (house
                 mapping), or the question is missing or unknown.
    DSH-14 FAIL  a refresh or data-update interval that is not above 0;
                 WARN when the dashboard refreshes faster than its data.

Usage:
    python dashboard-check.py spec.json [--json] [--strict] [--max-pie-slices N]
    python dashboard-check.py --self-test

Exit codes:
    0  no check failed (warnings are printed).
    1  a check failed, a warning under --strict, or a self-test case failed.
    2  bad usage, a missing, folder, special (a device or other path that
       is not a regular file) or unreadable path, a file that is not UTF-8,
       malformed JSON or a malformed spec, or an internal error: one line
       on stderr, no traceback.

It reads the spec, not the live dashboard: it cannot tell whether the
numbers are right, whether the tenant filter holds, or whether anyone acts
on the dashboard. A passing run means only that the implemented checks
passed. Standard library only.
"""

import argparse
import copy
import json
import math
import os
import re
import sys
import unicodedata

PROG = "dashboard-check"
DEFAULT_MAX_PIE_SLICES = 5  # house default, not a sourced figure; --max-pie-slices
MIN_GRAPHIC_CONTRAST = 3.0  # WCAG 2.2 success criterion 1.4.11 Non-text Contrast
MIN_TEXT_CONTRAST = 4.5  # WCAG 2.2 success criterion 1.4.3 Contrast (Minimum)
SRGB_LINEAR_LIMIT = 0.04045  # WCAG 2.2 definition of relative luminance
MAX_SHOWN_CHARS = 60  # longest value quoted in a message
ESCAPED_CATEGORIES = ("Cc", "Cf", "Zl", "Zp")  # control, format, line and paragraph separators

RATIO_UNITS = {"ratio", "fraction", "share"}
PERCENT_UNITS = {"percent", "%"}
DURATION_UNITS = {
    "ns", "us", "µs", "μs", "ms", "s", "sec", "min", "h", "d",
    "nanosecond", "nanoseconds", "microsecond", "microseconds", "millisecond",
    "milliseconds", "second", "seconds", "minute", "minutes", "hour", "hours",
    "day", "days",
}
PERCENTILE = re.compile(r"p([0-9]+(?:\.[0-9]+)?)")
OTHER_LATENCY_AGGREGATIONS = {"median", "max"}
REQUIRED_METRIC_FIELDS = ("definition", "unit", "owner", "grain")
BAR_WORDS = {"bar", "bars", "column", "columns", "histogram"}
PIE_WORDS = {"pie", "donut", "doughnut"}
TENANT_ENFORCEMENT = ("row_level_security", "server_side_query", "per_tenant_view")
INCOMPLETE_PERIODS = ("excluded", "marked", "rolling")
VIEWER_ZONES = {"browser", "local"}
HEX_COLOUR = re.compile(r"#([0-9a-fA-F]{3}|[0-9a-fA-F]{6})")
QUESTION_CHARTS = {  # house default mapping; DSH-13 only warns
    "trend": {"line", "area", "bar", "column", "sparkline"},
    "comparison": {"bar", "column", "table", "dot", "bullet"},
    "ranking": {"bar", "column", "table"},
    "part_to_whole": {"bar", "column", "stacked", "pie", "donut", "treemap"},
    "distribution": {"histogram", "heatmap", "box", "boxplot"},
    "relationship": {"scatter", "bubble"},
    "single_value": {"stat", "bullet", "number", "table"},
    "detail": {"table", "log", "logs"},
}
CHART_KINDS = set().union(*QUESTION_CHARTS.values()) | BAR_WORDS | PIE_WORDS

REMEDIATION = {
    "DSH-01": "Write the decision the dashboard serves and who makes it in dashboard.audience and dashboard.decision.",
    "DSH-02": "Point the panel at a metric defined in the metrics catalogue, or add the metric there.",
    "DSH-03": "Give the metric a definition, unit, owner and grain, and list its filters ([] when it has none).",
    "DSH-04": "Name the numerator and the denominator of the rate, each as its own count.",
    "DSH-05": "Show latency as a percentile such as p50, p95 or p99, built from a histogram, never as a mean.",
    "DSH-06": "Show when the data was last loaded (freshness.shown true, freshness.field) and when it counts as stale.",
    "DSH-07": "Give each threshold a numeric value on the metric's scale and the target or SLO it comes from.",
    "DSH-08": "Use a flat chart, start bars at 0, keep pies to a few slices, and split two scales into two panels.",
    "DSH-09": "Add a second cue beside colour: a label, shape, line style, icon or text status.",
    "DSH-10": "Use colours with at least 3:1 contrast against the background, and text with at least 4.5:1.",
    "DSH-11": "State shared_across_tenants; when true, enforce tenant_filter where the data is read, not in a viewer control.",
    "DSH-12": "Name one time zone, and give each panel a range, a bucket and how the incomplete period is shown.",
    "DSH-13": "Pick a chart that answers the panel's question (see the mapping in references/dashboard-check.md).",
    "DSH-14": "Refresh no faster than the data changes, with both intervals above 0 seconds.",
}


class SpecError(ValueError):
    """The spec does not have the shape the format requires."""


def finding(check_id: str, severity: str, file: str, message: str, evidence: str = "") -> dict:
    return {"id": check_id, "severity": severity, "file": file, "line": 0,
            "message": message, "evidence": evidence, "remediation": REMEDIATION[check_id]}


def is_text(value) -> bool:
    return isinstance(value, str) and value.strip() != ""


def is_number(value) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def is_positive(value) -> bool:
    return is_number(value) and value > 0


def is_whole(value) -> bool:
    if isinstance(value, bool):
        return False
    return isinstance(value, int) or (isinstance(value, float) and value.is_integer())


def visible(text: str) -> str:
    """Escape control, format and line or paragraph separator characters, so a spec cannot
    reorder a printed line (a bidi override) or split it into a forged one (U+2028, U+2029)."""
    return "".join(c.encode("unicode_escape").decode("ascii") if unicodedata.category(c) in ESCAPED_CATEGORIES else c
                   for c in text)


def shown(value) -> str:
    text = visible(json.dumps(value, ensure_ascii=False) if not isinstance(value, float) else repr(value))
    return text if len(text) <= MAX_SHOWN_CHARS else text[:MAX_SHOWN_CHARS - 3] + "..."


def lower(value) -> str:
    return value.lower() if isinstance(value, str) else ""


def chart_words(chart) -> set:
    return {w for w in re.split(r"[^0-9a-z]+", lower(chart)) if w}


# ---------------------------------------------------------------- reading

def unique_keys(pairs: list) -> dict:
    obj = {}
    for key, value in pairs:
        if key in obj:
            raise ValueError(f"duplicate key {shown(key)} in one JSON object")
        obj[key] = value
    return obj


def finite_float(text: str) -> float:
    value = float(text)
    if not math.isfinite(value):
        raise ValueError(f"number {shown(text)} is too large for a float")
    return value


def float_sized_int(text: str) -> int:
    value = int(text)
    if abs(value) > sys.float_info.max:
        raise ValueError("an integer is too large for a float")
    return value


def no_constant(name: str):
    raise ValueError(f"{name} is not allowed in the spec")


def load_spec(path: str):
    if not os.path.exists(path):
        raise SpecError(f"no such file: {path}")
    if os.path.isdir(path):
        raise SpecError(f"{path} is a folder; give the spec file")
    if not os.path.isfile(path):
        raise SpecError(f"{path} is not a regular file")
    with open(path, "r", encoding="utf-8") as f:
        text = f.read()
    if text.startswith("\ufeff"):
        text = text[1:]
    if not text.strip():
        raise SpecError(f"{path} is empty")
    return json.loads(text, object_pairs_hook=unique_keys, parse_float=finite_float,
                      parse_int=float_sized_int, parse_constant=no_constant)


def spec_parts(obj) -> tuple:
    """Return (dashboard, panels, metrics) or raise SpecError on a malformed shape."""
    if not isinstance(obj, dict):
        raise SpecError("the spec must be one JSON object with dashboard and metrics")
    dashboard, metrics = obj.get("dashboard"), obj.get("metrics")
    if not isinstance(dashboard, dict):
        raise SpecError("dashboard is missing or not an object")
    if not isinstance(metrics, dict):
        raise SpecError("metrics is missing or not an object")
    panels = dashboard.get("panels")
    if not isinstance(panels, list) or not panels:
        raise SpecError("dashboard.panels must be a non-empty list")
    for i, panel in enumerate(panels):
        if not isinstance(panel, dict):
            raise SpecError(f"panels[{i}] is not an object")
    for name, entry in metrics.items():
        if not isinstance(entry, dict):
            raise SpecError(f"metrics entry {shown(name)} is not an object")
    return dashboard, panels, metrics


# ---------------------------------------------------------------- checks

class Spec:
    """The parts of one spec that the checks read."""

    def __init__(self, obj, file: str, max_slices: int):
        self.dashboard, panel_list, self.metrics = spec_parts(obj)
        self.file = file
        self.max_slices = max_slices
        self.panels = [(panel_name(p, i), p) for i, p in enumerate(panel_list)]

    def used_metrics(self) -> dict:
        used = {}
        for _, panel in self.panels:
            name = panel.get("metric")
            if isinstance(name, str) and name in self.metrics:
                used.setdefault(name, self.metrics[name])
        return used

    def panel_metric(self, panel: dict) -> dict:
        name = panel.get("metric")
        return self.metrics.get(name, {}) if isinstance(name, str) else {}


def panel_name(panel: dict, index: int) -> str:
    pid = panel.get("id")
    return f"panel {shown(pid)}" if is_text(pid) else f"panels[{index}]"


def check_audience(s: Spec) -> list:
    return [finding("DSH-01", "FAIL", s.file, f"dashboard.{key} is missing or empty: say who acts on the dashboard and what they decide",
                    f"{key}: {shown(s.dashboard.get(key))}")
            for key in ("audience", "decision") if not is_text(s.dashboard.get(key))]


def check_panel_metrics(s: Spec) -> list:
    out = []
    for name, panel in s.panels:
        metric = panel.get("metric")
        if not isinstance(metric, str):
            out.append(finding("DSH-02", "FAIL", s.file, f"{name} names no metric", f"metric: {shown(metric)}"))
        elif metric not in s.metrics:
            out.append(finding("DSH-02", "FAIL", s.file, f"{name}: metric {shown(metric)} is not in the metrics catalogue"))
    return out


def check_catalogue(s: Spec) -> list:
    out = []
    for name, metric in s.used_metrics().items():
        missing = [k for k in REQUIRED_METRIC_FIELDS if not is_text(metric.get(k))]
        if missing:
            out.append(finding("DSH-03", "FAIL", s.file, f"metric {shown(name)} lacks {', '.join(missing)}"))
        filters = metric.get("filters")
        if "filters" not in metric:
            out.append(finding("DSH-03", "WARN", s.file, f"metric {shown(name)} states no filters; write [] when it has none"))
        elif not isinstance(filters, list) or not all(is_text(f) for f in filters):
            out.append(finding("DSH-03", "FAIL", s.file, f"metric {shown(name)}: filters must be a list of non-empty strings",
                               f"filters: {shown(filters)}"))
    return out


def unit_of(metric: dict) -> str:
    """The metric's unit, lower-cased, with the spaces around it removed."""
    return lower(metric.get("unit")).strip()


def is_ratio(metric: dict) -> bool:
    return lower(metric.get("type")) == "ratio" or unit_of(metric) in RATIO_UNITS | PERCENT_UNITS


def check_ratio_parts(s: Spec) -> list:
    out = []
    for name, metric in s.used_metrics().items():
        if not is_ratio(metric):
            continue
        num, den = metric.get("numerator"), metric.get("denominator")
        missing = [k for k, v in (("numerator", num), ("denominator", den)) if not is_text(v)]
        if missing:
            out.append(finding("DSH-04", "FAIL", s.file, f"rate {shown(name)} lacks its {' and '.join(missing)}"))
        elif num == den:
            out.append(finding("DSH-04", "FAIL", s.file, f"rate {shown(name)} names the same text as numerator and denominator",
                               f"numerator: {shown(num)}"))
    return out


def is_latency(metric: dict) -> bool:
    return lower(metric.get("type")) == "latency" or unit_of(metric) in DURATION_UNITS


def is_percentile(aggregation) -> bool:
    agg = lower(aggregation)
    if agg in OTHER_LATENCY_AGGREGATIONS:
        return True
    match = PERCENTILE.fullmatch(agg)
    return bool(match) and 0 < float(match.group(1)) <= 100


def check_latency(s: Spec) -> list:
    out = []
    for name, panel in s.panels:
        metric = s.panel_metric(panel)
        if not is_latency(metric):
            continue
        agg = panel["aggregation"] if "aggregation" in panel else metric.get("aggregation")
        if agg is None and chart_words(panel.get("chart")) & QUESTION_CHARTS["distribution"]:
            continue  # a histogram, heatmap or box plot shows the whole distribution
        if not is_percentile(agg):
            out.append(finding("DSH-05", "FAIL", s.file, f"{name} shows latency metric {shown(panel.get('metric'))} "
                               f"as {shown(agg)}, not as a percentile", "accepted: p<number> up to 100, median, max"))
    return out


def check_freshness(s: Spec) -> list:
    fresh = s.dashboard.get("freshness")
    if not isinstance(fresh, dict):
        return [finding("DSH-06", "FAIL", s.file, "the dashboard shows no data freshness", f"freshness: {shown(fresh)}")]
    out = []
    if fresh.get("shown") is not True:
        out.append(finding("DSH-06", "FAIL", s.file, "freshness.shown is not true: viewers cannot see how old the data is",
                           f"shown: {shown(fresh.get('shown'))}"))
    if not is_text(fresh.get("field")):
        out.append(finding("DSH-06", "FAIL", s.file, "freshness.field does not say what the shown time is computed from"))
    if "stale_after_minutes" not in fresh:
        out.append(finding("DSH-06", "WARN", s.file, "freshness states no stale_after_minutes: viewers cannot tell stale data"))
    elif not is_positive(fresh["stale_after_minutes"]):
        out.append(finding("DSH-06", "FAIL", s.file, "freshness.stale_after_minutes must be a number above 0",
                           f"stale_after_minutes: {shown(fresh['stale_after_minutes'])}"))
    return out


def panel_thresholds(panel: dict) -> tuple:
    """Return (threshold objects, shape problems) for one panel."""
    items, problems = [], []
    if "threshold" in panel:
        (items if isinstance(panel["threshold"], dict) else problems).append(panel["threshold"])
    if "thresholds" in panel:
        group = panel["thresholds"]
        if not isinstance(group, list):
            problems.append(group)
        else:
            for item in group:
                (items if isinstance(item, dict) else problems).append(item)
    return items, problems


def threshold_problem(item: dict, unit: str) -> tuple:
    """Return (severity, problem) for one threshold; ("", "") when it passes."""
    value = item.get("value")
    if not is_number(value):
        return "FAIL", f"value {shown(value)} is not a number"
    if not is_text(item.get("source")):
        return "FAIL", "it names no source (target or SLO)"
    if unit in RATIO_UNITS and not 0 <= value <= 1:
        return "FAIL", f"value {shown(value)} is off the 0-to-1 scale of a ratio metric"
    if unit in PERCENT_UNITS and not 0 <= value <= 100:
        return "FAIL", f"value {shown(value)} is off the 0-to-100 scale of a percent metric"
    if unit in PERCENT_UNITS and 0 < value < 1:
        return "WARN", (f"value {shown(value)} is below 1 on a 0-to-100 percent metric: "
                        "99 percent is written 99 (a target below 1 percent is right as it is)")
    return "", ""


def check_thresholds(s: Spec) -> list:
    out = []
    for name, panel in s.panels:
        items, problems = panel_thresholds(panel)
        for bad in problems:
            out.append(finding("DSH-07", "FAIL", s.file, f"{name}: a threshold is not an object", shown(bad)))
        unit = unit_of(s.panel_metric(panel))
        for item in items:
            severity, problem = threshold_problem(item, unit)
            if problem:
                out.append(finding("DSH-07", severity, s.file, f"{name}: threshold: {problem}", shown(item)))
    return out


def three_d_severity(chart) -> str:
    """FAIL when 3d is fused to or beside a chart word (bar3d, 3d_pie); WARN for another 3d (last_3d may be days)."""
    words = [w for w in re.split(r"[^0-9a-z]+", lower(chart)) if w]
    for i, word in enumerate(words):
        if "3d" not in word:
            continue
        fused = word.replace("3d", "", 1)
        beside = {fused} if fused else set(words[max(i - 1, 0):i] + words[i + 1:i + 2])
        if beside & CHART_KINDS:
            return "FAIL"
    return "WARN" if "3d" in lower(chart) else ""


def chart_problems(panel: dict, max_slices: int) -> list:
    """Return (severity, message) pairs for one panel's chart."""
    chart, words, out = panel.get("chart"), chart_words(panel.get("chart")), []
    three_d = three_d_severity(chart)
    if three_d == "FAIL":
        out.append(("FAIL", f"chart {shown(chart)} is 3D, which distorts the values it shows"))
    elif three_d:
        out.append(("WARN", f"chart {shown(chart)} contains 3d: if it means 3D, not a time span, use a flat chart"))
    if words & BAR_WORDS and "y_axis_min" in panel:
        start = panel["y_axis_min"]
        if not (is_number(start) and start == 0):
            out.append(("FAIL", f"bar chart axis starts at {shown(start)}, not 0: bar lengths stop being proportional"))
    if words & PIE_WORDS:
        slices = panel.get("slices")
        if "slices" not in panel:
            out.append(("WARN", "pie chart states no slice count"))
        elif not is_whole(slices) or slices < 1:
            out.append(("FAIL", f"slices {shown(slices)} is not a whole number above 0"))
        elif slices > max_slices:
            out.append(("FAIL", f"pie chart has {shown(slices)} slices, above the maximum of {max_slices}"))
    axes = panel.get("y_axes")
    if is_number(axes) and axes > 1:
        out.append(("WARN", f"{shown(axes)} value axes: where lines on different scales cross means nothing"))
    return out


def check_charts(s: Spec) -> list:
    return [finding("DSH-08", sev, s.file, f"{name}: {message}")
            for name, panel in s.panels for sev, message in chart_problems(panel, s.max_slices)]


def check_colour_only(s: Spec) -> list:
    out = []
    for name, panel in s.panels:
        if not is_text(panel.get("color_meaning")):
            continue
        cues = panel.get("redundant_cues")
        if not isinstance(cues, list) or not cues or not all(is_text(c) for c in cues):
            out.append(finding("DSH-09", "FAIL", s.file, f"{name}: colour shows {shown(panel['color_meaning'])} with no second cue",
                               f"redundant_cues: {shown(cues)}"))
    return out


def relative_luminance(colour: str) -> float:
    digits = colour[1:]
    if len(digits) == 3:
        digits = "".join(c * 2 for c in digits)
    channels = []
    for i in (0, 2, 4):
        c = int(digits[i:i + 2], 16) / 255
        channels.append(c / 12.92 if c <= SRGB_LINEAR_LIMIT else ((c + 0.055) / 1.055) ** 2.4)
    return 0.2126 * channels[0] + 0.7152 * channels[1] + 0.0722 * channels[2]


def contrast_ratio(a: str, b: str) -> float:
    hi, lo = sorted((relative_luminance(a), relative_luminance(b)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


def is_colour(value) -> bool:
    return isinstance(value, str) and HEX_COLOUR.fullmatch(value) is not None


def palette_pairs(palette: dict) -> tuple:
    """Return ((role, colour, minimum) pairs to compare, problems)."""
    pairs, problems = [], []
    colors = palette.get("colors")
    if not isinstance(colors, list):
        problems.append(f"palette.colors is not a list: {shown(colors)}")
    else:
        pairs += [("colour", c, MIN_GRAPHIC_CONTRAST) for c in colors]
    if "text" in palette:
        pairs.append(("text", palette["text"], MIN_TEXT_CONTRAST))
    return pairs, problems


def check_contrast(s: Spec) -> list:
    palette = s.dashboard.get("palette")
    if palette is None:
        return [finding("DSH-10", "WARN", s.file, "no palette given: contrast not checked")]
    if not isinstance(palette, dict):
        return [finding("DSH-10", "FAIL", s.file, "palette is not an object", shown(palette))]
    background = palette.get("background")
    if not is_colour(background):
        return [finding("DSH-10", "FAIL", s.file, f"palette.background {shown(background)} is not #rgb or #rrggbb")]
    pairs, problems = palette_pairs(palette)
    out = [finding("DSH-10", "FAIL", s.file, p) for p in problems]
    for role, colour, minimum in pairs:
        if not is_colour(colour):
            out.append(finding("DSH-10", "FAIL", s.file, f"{role} {shown(colour)} is not #rgb or #rrggbb"))
            continue
        ratio = contrast_ratio(colour, background)
        if ratio < minimum:
            out.append(finding("DSH-10", "FAIL", s.file,
                               f"{role} {colour} has contrast {ratio:.3f}:1 against {background}, below {minimum}:1"))
    return out


def check_tenant(s: Spec) -> list:
    shared = s.dashboard.get("shared_across_tenants")
    if not isinstance(shared, bool):
        return [finding("DSH-11", "FAIL", s.file, "shared_across_tenants is not true or false",
                        f"shared_across_tenants: {shown(shared)}")]
    if not shared:
        return []
    tf = s.dashboard.get("tenant_filter")
    if not isinstance(tf, dict):
        return [finding("DSH-11", "FAIL", s.file, "the dashboard is shared across tenants with no tenant_filter")]
    out = []
    if not is_text(tf.get("column")):
        out.append(finding("DSH-11", "FAIL", s.file, "tenant_filter names no column"))
    if tf.get("enforced_by") not in TENANT_ENFORCEMENT:
        out.append(finding("DSH-11", "FAIL", s.file,
                           f"tenant_filter is enforced by {shown(tf.get('enforced_by'))}: a filter the viewer can change is not access control",
                           "accepted: " + ", ".join(TENANT_ENFORCEMENT)))
    return out


def window_problem(window) -> str:
    if not isinstance(window, dict):
        return f"time_window is missing or not an object: {shown(window)}"
    missing = [k for k in ("range", "bucket") if not is_text(window.get(k))]
    if missing:
        return f"time_window lacks {' and '.join(missing)}"
    if window.get("incomplete_period") not in INCOMPLETE_PERIODS:
        return (f"incomplete_period {shown(window.get('incomplete_period'))} is not one of "
                + ", ".join(INCOMPLETE_PERIODS))
    return ""


def check_time(s: Spec) -> list:
    zone, out = s.dashboard.get("timezone"), []
    if not is_text(zone):
        out.append(finding("DSH-12", "FAIL", s.file, "the dashboard names no time zone", f"timezone: {shown(zone)}"))
    elif zone.lower() in VIEWER_ZONES:
        out.append(finding("DSH-12", "WARN", s.file, f"time zone {shown(zone)} gives each viewer different day buckets"))
    for name, panel in s.panels:
        problem = window_problem(panel.get("time_window"))
        if problem:
            out.append(finding("DSH-12", "FAIL", s.file, f"{name}: {problem}"))
    return out


def check_question(s: Spec) -> list:
    out = []
    for name, panel in s.panels:
        question = panel.get("question")
        if not isinstance(question, str) or question not in QUESTION_CHARTS:
            out.append(finding("DSH-13", "WARN", s.file, f"{name}: question {shown(question)} is missing or unknown",
                               "known: " + ", ".join(QUESTION_CHARTS)))
        elif not chart_words(panel.get("chart")) & QUESTION_CHARTS[question]:
            out.append(finding("DSH-13", "WARN", s.file,
                               f"{name}: chart {shown(panel.get('chart'))} does not fit question {shown(question)}",
                               "fits: " + ", ".join(sorted(QUESTION_CHARTS[question]))))
    return out


def check_refresh(s: Spec) -> list:
    out = []
    for key in ("refresh_seconds", "data_update_seconds"):
        if key in s.dashboard and not is_positive(s.dashboard[key]):
            out.append(finding("DSH-14", "FAIL", s.file, f"{key} must be a number above 0", f"{key}: {shown(s.dashboard[key])}"))
    refresh, update = s.dashboard.get("refresh_seconds"), s.dashboard.get("data_update_seconds")
    if is_positive(refresh) and is_positive(update) and refresh < update:
        out.append(finding("DSH-14", "WARN", s.file,
                           f"the dashboard refreshes every {shown(refresh)} s but its data changes every {shown(update)} s"))
    return out


CHECK_FUNCTIONS = (check_audience, check_panel_metrics, check_catalogue, check_ratio_parts, check_latency,
                   check_freshness, check_thresholds, check_charts, check_colour_only, check_contrast,
                   check_tenant, check_time, check_question, check_refresh)


def evaluate(obj, file: str, max_slices: int = DEFAULT_MAX_PIE_SLICES) -> tuple:
    """Return (findings, panel count, metrics checked); raise SpecError on a malformed spec."""
    spec = Spec(obj, file, max_slices)
    found = [f for check in CHECK_FUNCTIONS for f in check(spec)]
    order = {"FAIL": 0, "WARN": 1}
    return sorted(found, key=lambda f: (order[f["severity"]], f["id"])), len(spec.panels), len(spec.used_metrics())


# ---------------------------------------------------------------- self-test

SELF_TEST_SPEC = {
    "dashboard": {
        "audience": "support team leads", "decision": "whether to move agents onto the queue",
        "timezone": "UTC", "shared_across_tenants": True,
        "tenant_filter": {"column": "tenant_id", "enforced_by": "row_level_security"},
        "freshness": {"shown": True, "field": "max(loaded_at)", "stale_after_minutes": 90},
        "refresh_seconds": 3600, "data_update_seconds": 3600,
        "palette": {"background": "#ffffff", "text": "#1a1a1a", "colors": ["#1f5fa8", "#b3261e"]},
        "panels": [
            {"id": "rate", "metric": "resolution_rate", "question": "trend", "chart": "line",
             "time_window": {"range": "28d", "bucket": "1d", "incomplete_period": "excluded"},
             "threshold": {"value": 0.9, "source": "SLO support-resolution"},
             "color_meaning": "below the SLO", "redundant_cues": ["label"]},
            {"id": "reply", "metric": "reply_latency", "question": "trend", "chart": "line", "aggregation": "p95",
             "time_window": {"range": "7d", "bucket": "1h", "incomplete_period": "marked"}},
        ],
    },
    "metrics": {
        "resolution_rate": {"definition": "resolved / opened", "type": "ratio", "numerator": "resolved",
                            "denominator": "opened", "unit": "ratio", "grain": "ticket", "owner": "ops", "filters": []},
        "reply_latency": {"definition": "open to first reply", "type": "latency", "unit": "s",
                          "grain": "ticket", "owner": "ops", "filters": []},
    },
}

SELF_TEST_FAULTS = (  # (check id, severity, change applied to a fresh copy of the spec)
    ("DSH-01", "FAIL", lambda s: s["dashboard"].pop("decision")),
    ("DSH-02", "FAIL", lambda s: s["dashboard"]["panels"][0].update(metric="absent")),
    ("DSH-03", "FAIL", lambda s: s["metrics"]["resolution_rate"].pop("owner")),
    ("DSH-04", "FAIL", lambda s: s["metrics"]["resolution_rate"].pop("denominator")),
    ("DSH-05", "FAIL", lambda s: s["dashboard"]["panels"][1].update(aggregation="mean")),
    ("DSH-06", "FAIL", lambda s: s["dashboard"].pop("freshness")),
    ("DSH-07", "FAIL", lambda s: s["dashboard"]["panels"][0]["threshold"].update(value=99)),
    ("DSH-08", "FAIL", lambda s: s["dashboard"]["panels"][0].update(chart="bar", y_axis_min=50)),
    ("DSH-09", "FAIL", lambda s: s["dashboard"]["panels"][0].pop("redundant_cues")),
    ("DSH-10", "FAIL", lambda s: s["dashboard"]["palette"].update(colors=["#ffff00"])),
    ("DSH-11", "FAIL", lambda s: s["dashboard"]["tenant_filter"].update(enforced_by="viewer_variable")),
    ("DSH-12", "FAIL", lambda s: s["dashboard"]["panels"][1]["time_window"].pop("incomplete_period")),
    ("DSH-13", "WARN", lambda s: s["dashboard"]["panels"][0].update(question="distribution")),
    ("DSH-14", "WARN", lambda s: s["dashboard"].update(refresh_seconds=30)),
    ("DSH-08", "FAIL", lambda s: s["dashboard"]["panels"][0].update(chart="pie", slices=DEFAULT_MAX_PIE_SLICES + 1)),
)


def self_test() -> tuple:
    """Return (cases passed, cases run, failure lines)."""
    failures = []
    found, _, _ = evaluate(copy.deepcopy(SELF_TEST_SPEC), "<self-test>")
    if found:
        failures.append(f"the good spec raised {[(f['id'], f['severity']) for f in found]}")
    for check_id, severity, change in SELF_TEST_FAULTS:
        spec = copy.deepcopy(SELF_TEST_SPEC)
        change(spec)
        found, _, _ = evaluate(spec, "<self-test>")
        if not any(f["id"] == check_id and f["severity"] == severity for f in found):
            failures.append(f"the planted {check_id} fault was not reported as {severity}")
    total = len(SELF_TEST_FAULTS) + 1
    return total - len(failures), total, failures


# ---------------------------------------------------------------- command line

class OneLineParser(argparse.ArgumentParser):
    def error(self, message: str):
        sys.stderr.write(f"{PROG}: error: {visible(message)}\n")
        raise SystemExit(2)


def positive_int(text: str) -> int:
    if not re.fullmatch(r"[0-9]+", text) or int(text) < 1:
        raise argparse.ArgumentTypeError(f"must be a whole number above 0, got {shown(text)}")
    return int(text)


def build_parser() -> argparse.ArgumentParser:
    parser = OneLineParser(prog=PROG, description="Check a dashboard spec (JSON) against the data-dashboards skill. "
                                                  "Format: data-dashboards/references/dashboard-check.md.")
    parser.add_argument("path", nargs="?", help="the dashboard spec, one JSON file")
    parser.add_argument("--json", action="store_true", help="print the findings as one JSON object")
    parser.add_argument("--strict", action="store_true", help="warnings also fail the run")
    parser.add_argument("--max-pie-slices", type=positive_int, default=DEFAULT_MAX_PIE_SLICES,
                        help=f"most slices a pie may have (house default {DEFAULT_MAX_PIE_SLICES})")
    parser.add_argument("--self-test", action="store_true", help="run the built-in cases and print one count line")
    return parser


def print_text(found: list, panels: int, metrics: int) -> None:
    for f in found:
        print(f"{f['severity']}  {f['id']}  {f['file']}  {f['message']}")
        if f["evidence"]:
            print(f"        {f['evidence']}")
    failed = sum(f["severity"] == "FAIL" for f in found)
    print(f"{PROG}: {panels} panels, {metrics} metrics checked: {failed} failed, {len(found) - failed} warnings.")
    print("A passing run means only that the implemented checks passed.")


def run_self_test() -> int:
    passed, total, failures = self_test()
    for line in failures:
        sys.stderr.write(f"{PROG}: self-test: {line}\n")
    print(f"{PROG} self-test {'OK' if not failures else 'FAILED'}: {passed}/{total} cases passed (DSH-01 to DSH-14)")
    return 0 if not failures else 1


def main(argv=None) -> int:
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is not None:
            reconfigure(encoding="utf-8", errors="backslashreplace")
    args = build_parser().parse_args(argv)
    if args.self_test:
        return run_self_test()
    if args.path is None:
        sys.stderr.write(f"{PROG}: error: give a spec file, or --self-test\n")
        return 2
    file = visible(os.path.basename(args.path))
    try:
        found, panels, metrics = evaluate(load_spec(args.path), file, args.max_pie_slices)
    except SpecError as exc:
        sys.stderr.write(f"{PROG}: error: {visible(str(exc))}\n")
        return 2
    except UnicodeDecodeError:
        sys.stderr.write(f"{PROG}: error: {file} is not UTF-8 text\n")
        return 2
    except (OSError, ValueError, RecursionError) as exc:
        lines = str(exc).splitlines() or [type(exc).__name__]
        reason = "the JSON is nested too deeply" if isinstance(exc, RecursionError) else lines[0]
        sys.stderr.write(f"{PROG}: error: cannot read {file}: {visible(reason)}\n")
        return 2
    failed = sum(f["severity"] == "FAIL" for f in found)
    warned = len(found) - failed
    if args.json:
        print(json.dumps({"file": file, "panels": panels, "metrics_checked": metrics,
                          "failed": failed, "warnings": warned, "findings": found}, indent=2, ensure_ascii=False))
    else:
        print_text(found, panels, metrics)
    return 1 if failed or (args.strict and warned) else 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except SystemExit:
        raise
    except Exception as exc:  # one clean line instead of a traceback
        sys.stderr.write(f"{PROG}: internal error: {type(exc).__name__}: {visible(str(exc))}\n")
        raise SystemExit(2)
