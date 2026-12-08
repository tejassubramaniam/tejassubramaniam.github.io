"""Shared definitions for the precomputed person-level tables (speaker_metrics.csv, judge_metrics.csv).
Standard library only."""
import csv
from pathlib import Path

DATA = Path(__file__).resolve().parent.parent / "data"

# key: (table, column, higher_is_better, eligibility, label)
# eligibility: (column, minimum) or None; rows with a blank value are never ranked
SPEAKER = {
    "career": ("speaker", "career_avg", True, ("comps_bp", 10), "career speaker average (BP, 10+ comps)"),
    "last10": ("speaker", "last10_avg", True, ("comps_bp", 10), "average over last 10 comps (BP)"),
    "last5": ("speaker", "last5_avg", True, ("comps_bp", 5), "average over last 5 comps (BP)"),
    "calendar_year": ("speaker", "best_cal_year", True, None, "best calendar year average (5+ comps)"),
    "academic_year": ("speaker", "best_acad_year", True, None, "best academic year average, May-April (5+ comps)"),
    "consecutive_pair": ("speaker", "best_consec_pair", True, None, "best two consecutive calendar years (8+ comps)"),
    "any_pair": ("speaker", "best_any_pair", True, None, "best two calendar years, any pair (8+ comps)"),
    "cv": ("speaker", "cv_speaking_bp", True, None, "Auto-CV speaking score, BP tabs"),
    "cv_combined": ("speaker", "cv_combined_bp", True, None, "Auto-CV combined (speaking + judging), BP tabs"),
    "cv_all_formats": ("speaker", "cv_speaking_all", True, None, "Auto-CV speaking score, all formats"),
    "elo": ("speaker", "elo", True, ("comps_bp", 5), "Elo, raw current"),
    "elo_peak": ("speaker", "elo_peak", True, ("comps_bp", 5), "Elo, raw peak"),
    "elo_adj": ("speaker", "elo_adj_current", True, ("comps_bp", 5), "Elo vs that year's top-50, current (one-sided)"),
    "elo_adj_peak": ("speaker", "elo_adj_peak", True, ("comps_bp", 5), "Elo vs that year's top-50, best year"),
    "elo_adj_blend": ("speaker", "elo_adj_blend", True, ("comps_bp", 5), "Elo vs year, mean of current and peak"),
    "glicko": ("speaker", "glicko", True, ("comps_bp", 5), "Glicko-2, current"),
    "glicko_peak": ("speaker", "glicko_peak", True, ("comps_bp", 5), "Glicko-2, peak (RD <= 50)"),
    "combined": ("speaker", "combined_pct", True, None, "mean percentile of Auto-CV (BP) and adjusted Elo"),
}
JUDGE = {
    "fairy": ("judge", "lean", True, ("rooms", 25), "most generous chairs (speaks vs speakers' other rounds)"),
    "tank": ("judge", "lean", False, ("rooms", 25), "harshest chairs"),
    "calibrated": ("judge", "error", False, ("rooms", 25), "most calibrated chairs (smallest typical error)"),
    "uncalibrated": ("judge", "error", True, ("rooms", 25), "least calibrated chairs"),
    "uncalibrated_teams": ("judge", "error_team_level", True, ("rooms", 25), "least calibrated on team totals (partner splits removed)"),
    "partner_gaps": ("judge", "partner_gap_excess", True, ("rooms", 25), "widest partner splits beyond expected"),
    "gap3": ("judge", "gap3_share", True, ("rooms", 25), "most partner splits of 3+ points"),
    "even_partners": ("judge", "partner_gap_excess", False, ("rooms", 25), "most even partner scoring"),
    "strong_fairy": ("judge", "strong_lean", True, ("strong_speeches", 40), "most generous to strong speakers (speaking CV 8.5+)"),
    "strong_tank": ("judge", "strong_lean", False, ("strong_speeches", 40), "harshest to strong speakers"),
    "strong_calibrated": ("judge", "strong_error", False, ("strong_speeches", 40), "most calibrated on strong speakers"),
}
ALL = {**SPEAKER, **JUDGE}
FILES = {"speaker": "speaker_metrics.csv", "judge": "judge_metrics.csv"}
_cache = {}


def table(kind):
    if kind not in _cache:
        with open(DATA / FILES[kind], newline="", encoding="utf-8") as f:
            _cache[kind] = list(csv.DictReader(f))
    return _cache[kind]


def num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def ranked(key, min_override=None, min_speaking_cv=None):
    """Eligible rows for a metric, best first, each with 'value' and 'rank'."""
    kind, col, high, elig, _ = ALL[key]
    rows = []
    for r in table(kind):
        v = num(r.get(col))
        if v is None:
            continue
        if elig:
            need = min_override if min_override is not None else elig[1]
            if (num(r.get(elig[0])) or 0) < need:
                continue
        if min_speaking_cv is not None and (num(r.get("cv_speaking_bp")) or 0) < min_speaking_cv:
            continue
        rows.append(dict(r, value=v))
    rows.sort(key=lambda r: -r["value"] if high else r["value"])
    for i, r in enumerate(rows, 1):
        r["rank"] = i
    return rows


def person_rows(kind, persons):
    return [r for r in table(kind) if r["person"] in persons]


def people_for(names):
    """Person ids for a set of tab names (people.csv)."""
    out = set()
    with open(DATA / "people.csv", newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            if r["name"] in names:
                out.add(r["person"])
    return out
