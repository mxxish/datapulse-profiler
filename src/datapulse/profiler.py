"""Pure-Python statistical profiler, schema inference, contracts, and PSI/KS drift detector."""

from __future__ import annotations

import csv
import math
import re
from collections import Counter
from pathlib import Path
from typing import Any

_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
_UUID_RE = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$", re.IGNORECASE)
_ISO_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}(?:[T ]\d{2}:\d{2}(?::\d{2})?)?")


def infer_value_type(value: str) -> str:
    v = value.strip()
    if not v or v.lower() in {"null", "none", "na", "nan"}:
        return "null"
    if v.lower() in {"true", "false"}:
        return "bool"
    if _UUID_RE.match(v):
        return "uuid"
    if _EMAIL_RE.match(v):
        return "email"
    if _ISO_DATE_RE.match(v):
        return "date"
    try:
        int(v)
        return "int"
    except ValueError:
        pass
    try:
        float(v)
        return "float"
    except ValueError:
        return "string"


def _quantile(sorted_vals: list[float], q: float) -> float:
    if not sorted_vals:
        return 0.0
    pos = (len(sorted_vals) - 1) * q
    lo = int(math.floor(pos))
    hi = int(math.ceil(pos))
    if lo == hi:
        return sorted_vals[lo]
    return sorted_vals[lo] + (sorted_vals[hi] - sorted_vals[lo]) * (pos - lo)


def profile_rows(rows: list[dict[str, Any]], name: str = "dataset") -> dict[str, Any]:
    if not rows:
        return {"name": name, "row_count": 0, "columns": {}}

    col_names = list(rows[0].keys())
    columns: dict[str, Any] = {}
    n_rows = len(rows)

    for col in col_names:
        raw_vals = [str(r.get(col, "") if r.get(col) is not None else "") for r in rows]
        types = [infer_value_type(v) for v in raw_vals]
        non_null_vals = [v.strip() for v, t in zip(raw_vals, types) if t != "null"]
        null_count = n_rows - len(non_null_vals)
        type_counts = Counter(t for t in types if t != "null")

        inferred_type = "null"
        if type_counts:
            top_type, _ = type_counts.most_common(1)[0]
            if set(type_counts.keys()) <= {"int", "float"} and "float" in type_counts:
                inferred_type = "float"
            else:
                inferred_type = top_type

        freq = Counter(non_null_vals)
        info: dict[str, Any] = {
            "inferred_type": inferred_type,
            "null_count": null_count,
            "null_pct": round((null_count / n_rows) * 100.0, 2),
            "distinct_count": len(freq),
            "unique_pct": round((len(freq) / max(1, len(non_null_vals))) * 100.0, 2),
            "top_values": [{"value": k, "count": c} for k, c in freq.most_common(5)],
        }

        if inferred_type in {"int", "float"}:
            nums = sorted(float(v) for v in non_null_vals if infer_value_type(v) in {"int", "float"})
            if nums:
                mean = sum(nums) / len(nums)
                var = sum((x - mean) ** 2 for x in nums) / len(nums)
                std = math.sqrt(var)
                q1, med, q3 = _quantile(nums, 0.25), _quantile(nums, 0.5), _quantile(nums, 0.75)
                iqr = q3 - q1
                outliers = sum(1 for x in nums if x < (q1 - 1.5 * iqr) or x > (q3 + 1.5 * iqr)) if iqr > 0 else 0
                info["numeric"] = {
                    "min": round(nums[0], 4),
                    "p25": round(q1, 4),
                    "median": round(med, 4),
                    "mean": round(mean, 4),
                    "p75": round(q3, 4),
                    "max": round(nums[-1], 4),
                    "std": round(std, 4),
                    "iqr_outliers": outliers,
                }
        columns[col] = info

    return {"name": name, "row_count": n_rows, "column_count": len(col_names), "columns": columns}


def profile_csv(path: Path) -> dict[str, Any]:
    with path.open("r", encoding="utf-8", newline="") as fh:
        rows = list(csv.DictReader(fh))
    return profile_rows(rows, name=path.name)


def validate_contract(profile: dict[str, Any], rows: list[dict[str, Any]], contract: dict[str, Any]) -> list[dict[str, Any]]:
    violations: list[dict[str, Any]] = []
    cols_meta = profile.get("columns", {})
    for col, rules in (contract.get("columns") or {}).items():
        if col not in cols_meta:
            if rules.get("required", True):
                violations.append({"column": col, "rule": "required", "message": "Column missing from dataset."})
            continue
        meta = cols_meta[col]
        if rules.get("not_null") and meta["null_count"] > 0:
            violations.append({"column": col, "rule": "not_null", "message": f"Found {meta['null_count']} null values."})
        if rules.get("unique") and meta["unique_pct"] < 100.0:
            violations.append({"column": col, "rule": "unique", "message": f"Uniqueness is {meta['unique_pct']}% (< 100%)."})
        if "type" in rules and meta["inferred_type"] != rules["type"]:
            violations.append({"column": col, "rule": "type", "message": f"Expected {rules['type']}, got {meta['inferred_type']}."})
        if "min" in rules and "numeric" in meta and meta["numeric"]["min"] < rules["min"]:
            violations.append({"column": col, "rule": "min", "message": f"Min {meta['numeric']['min']} < {rules['min']}."})
        if "max" in rules and "numeric" in meta and meta["numeric"]["max"] > rules["max"]:
            violations.append({"column": col, "rule": "max", "message": f"Max {meta['numeric']['max']} > {rules['max']}."})
        if "enum" in rules:
            allowed = set(str(v) for v in rules["enum"])
            bad = [r[col] for r in rows if r.get(col) not in allowed and infer_value_type(str(r.get(col, ""))) != "null"]
            if bad:
                violations.append({"column": col, "rule": "enum", "message": f"Found {len(bad)} value(s) outside allowed enum."})
    return violations


def compute_psi(baseline: list[float], current: list[float], bins: int = 10) -> float:
    """Population Stability Index (PSI): <0.1 stable, 0.1-0.25 moderate shift, >0.25 severe drift."""
    if not baseline or not current:
        return 0.0
    sb = sorted(baseline)
    edges = [_quantile(sb, i / bins) for i in range(1, bins)]

    def _hist(vals: list[float]) -> list[float]:
        counts = [0] * bins
        for v in vals:
            idx = 0
            while idx < len(edges) and v > edges[idx]:
                idx += 1
            counts[idx] += 1
        eps = 1e-4
        return [max(eps, c / len(vals)) for c in counts]

    p = _hist(baseline)
    q = _hist(current)
    psi = sum((qi - pi) * math.log(qi / pi) for pi, qi in zip(p, q))
    return round(abs(psi), 4)


def detect_drift(baseline_rows: list[dict[str, Any]], current_rows: list[dict[str, Any]], numeric_cols: list[str]) -> dict[str, Any]:
    results: dict[str, Any] = {}
    for col in numeric_cols:
        b = [float(r[col]) for r in baseline_rows if r.get(col) not in (None, "") and infer_value_type(str(r[col])) in {"int", "float"}]
        c = [float(r[col]) for r in current_rows if r.get(col) not in (None, "") and infer_value_type(str(r[col])) in {"int", "float"}]
        psi = compute_psi(b, c)
        status = "severe" if psi >= 0.25 else "moderate" if psi >= 0.1 else "stable"
        results[col] = {"psi": psi, "status": status}
    return results


def render_markdown_report(profile: dict[str, Any]) -> str:
    lines = [
        f"# DataPulse Profile: `{profile['name']}`",
        "",
        f"- **Rows:** {profile['row_count']}",
        f"- **Columns:** {profile.get('column_count', len(profile['columns']))}",
        "",
        "| Column | Type | Null % | Distinct | Summary |",
        "|--------|------|--------|----------|---------|",
    ]
    for col, info in profile["columns"].items():
        summary = (
            f"min={info['numeric']['min']}, med={info['numeric']['median']}, max={info['numeric']['max']}, outliers={info['numeric']['iqr_outliers']}"
            if "numeric" in info
            else f"top={info['top_values'][0]['value'] if info['top_values'] else '—'}"
        )
        lines.append(f"| `{col}` | {info['inferred_type']} | {info['null_pct']}% | {info['distinct_count']} | {summary} |")
    return "\n".join(lines) + "\n"
