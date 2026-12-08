#!/usr/bin/env python3
"""Rank everyone in the dataset by one metric.

  python3 leaderboard.py --list                     # metrics and what they mean
  python3 leaderboard.py career                     # top 30 by career average
  python3 leaderboard.py elo_adj --top 50
  python3 leaderboard.py calibrated --min-speaking-cv 9   # judges, filtered to strong speakers
  python3 leaderboard.py tank --min 40              # override the eligibility minimum (rooms or comps)
  python3 leaderboard.py cv --json

Standard library only.
"""
import argparse, json, sys
import metrics as M

COLS = {  # extra columns shown per metric
    "calendar_year": ["best_cal_year_when", "best_cal_year_comps"], "academic_year": ["best_acad_year_when", "best_acad_year_comps"],
    "consecutive_pair": ["best_consec_pair_when"], "any_pair": ["best_any_pair_when"],
    "elo_adj": ["elo_adj_last", "elo_adj_median5"], "elo_adj_peak": ["elo_adj_peak_year"], "elo_adj_blend": ["elo_adj_current", "elo_adj_peak"],
    "glicko": ["glicko_rd"], "combined": ["cv_speaking_bp", "elo_adj_current"],
    "cv": ["cv_judging_bp", "cv_combined_bp"], "cv_combined": ["cv_speaking_bp", "cv_judging_bp"],
}


def clean(v):
    try:
        f = float(v)
        return str(int(f)) if f == int(f) else f"{f:.2f}"
    except (TypeError, ValueError):
        return v


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("metric", nargs="?")
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--top", type=int, default=30)
    ap.add_argument("--min", type=float, help="override the eligibility minimum (comps for speakers, rooms for judges)")
    ap.add_argument("--min-speaking-cv", type=float, help="only people with at least this BP speaking CV")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    if a.list or not a.metric:
        print("Speaker metrics:")
        for k, v in M.SPEAKER.items():
            print(f"  {k:19s} {v[4]}")
        print("Judge metrics (prelim chairs, BP):")
        for k, v in M.JUDGE.items():
            print(f"  {k:19s} {v[4]}")
        return
    if a.metric not in M.ALL:
        sys.exit(f"unknown metric {a.metric!r}; see --list")
    rows = M.ranked(a.metric, a.min, a.min_speaking_cv)
    kind, col, _, elig, label = M.ALL[a.metric]
    extra = COLS.get(a.metric, []) + ([elig[0]] if elig else [])
    out = [{"rank": r["rank"], "name": r["name"], col: r["value"], **{c: r.get(c) for c in extra}} for r in rows[:a.top]]
    if a.json:
        print(json.dumps({"metric": a.metric, "label": label, "eligible": len(rows), "rows": out}, indent=1)); return
    need = f", {elig[0]} >= {a.min if a.min is not None else elig[1]:g}" if elig else ""
    cv = f", speaking CV >= {a.min_speaking_cv:g}" if a.min_speaking_cv is not None else ""
    print(f"{label} ({len(rows)} eligible{need}{cv})")
    for o in out:
        v = o[col]
        vs = f"{v:+.0f}" if col.startswith("elo_adj") else f"{v:.1%}" if col.endswith("share") else f"{v:.2f}"
        rest = "  ".join(f"{c}={clean(o[c])}" for c in extra if o.get(c) not in (None, ""))
        print(f"{o['rank']:4d}  {o['name']:30s} {vs:>8s}  {rest}")


if __name__ == "__main__":
    main()
