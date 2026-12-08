---
name: debate-speaker-stats
description: Debating statistics from a bundled dataset of ~500 university debating tabs worldwide (2020 onwards, class S-B or above on Andrew Chen's Auto-CV tournament list). Look up any debater or judge, or rank everyone, by speaker averages (last 5/10 comps, career, best calendar/academic year, best two years), Auto-CV speaking/judging/combined scores, Elo and Glicko-2 ratings (raw and adjusted to each year's field), a combined CV+Elo score, and judge tendencies (fairy/tank lean, calibration, partner-split habits, how they score strong speakers). Use whenever the user names a debater or judge, or asks about speaks, CVs, rankings, ratings, breaks, tournament history, or judges' scoring.
---

# Debate speaker stats

Everything runs offline from `data/`; no network access is needed. Three commands:

## 1. Look someone up

```bash
python3 scripts/lookup.py "Tejas Subramaniam"
python3 scripts/lookup.py "Matt Toomey" "Matthew Toomey"   # several spellings of one person
python3 scripts/lookup.py --search toomey                  # find spellings
```

Shows speaker averages (last 5, last 10, career), Auto-CV with the achievements behind it, the person's value and
rank on every metric below (speaker and judge), and their tournament list. Add `--all-formats` to include
Australs/AP/World Schools speaks in the averages, or `--json` for structured output.

Always check the "Matched tab names" line: it can pull in a different person with a similar name, and two people
with exactly the same name cannot be separated.

## 2. Rank everyone

```bash
python3 scripts/leaderboard.py --list                  # all metrics with descriptions
python3 scripts/leaderboard.py career                  # top 30
python3 scripts/leaderboard.py elo_adj --top 50
python3 scripts/leaderboard.py calibrated --min-speaking-cv 9   # judges, only strong speakers as judges
python3 scripts/leaderboard.py tank --min 40           # change the minimum rooms/comps
```

Speaker metrics: `career`, `last10`, `last5`, `calendar_year`, `academic_year` (May–April), `consecutive_pair`,
`any_pair`, `cv`, `cv_combined`, `cv_all_formats`, `elo`, `elo_peak`, `elo_adj`, `elo_adj_peak`, `elo_adj_blend`,
`glicko`, `glicko_peak`, `combined`.
Judge metrics: `fairy`, `tank`, `calibrated`, `uncalibrated`, `uncalibrated_teams`, `partner_gaps`, `gap3`,
`even_partners`, `strong_fairy`, `strong_tank`, `strong_calibrated`.

## 3. Custom questions

For anything else, load the CSVs in `data/` with pandas or `csv`, using the same name matching
(`words`, `keys`, `matches` in `scripts/lookup.py`; `people.csv` maps every tab name to a person id).

## Definitions

- **Speaker averages** are per speech over prelims (no reply or iron/ghost speeches), BP tabs only by default.
  Minimums: career and last-10 need 10 comps; single years need 5 comps; two-year pairs need 8.
  Comps count in the year in their name (Vietnam WUDC 2024 is 2024).
- **Auto-CV** follows Andrew Chen's "Auto Debating CVs: How It Works" v1.8 (BP defaults). Each tab gives up to
  3 speaking achievements: outround, team tab and speaker tab. Each also gives up to 2 judging achievements:
  furthest judged and furthest chaired. These include pro-am, premier-major (+0.4) and category adjustments.
  Ghost and cross-category ghost copies are added, then the score averages the top 10 (speaking or judging) or the
  top 15 (combined). Tournament classes come from Chen's list.
- **Elo / Glicko-2**: every pair of speakers in a prelim room is a game, and the higher speaks wins (equal speaks
  draw). BP tabs only. Elo uses K = 4 per game, so a result's weight halves every ~3–4 tabs. Glicko-2 uses
  monthly rating periods. "Peak" Elo ignores the first 15 rounds; peak Glicko needs RD ≤ 50.
- **Adjusted Elo** (`elo_adj*`) is Elo minus the mean of that calendar year's top-50 active ratings. This removes
  rating inflation, which grew about 280 points from 2020 to 2026. `elo_adj` (current) is one-sided: it's the
  higher of the latest value and the median of the last 5 tabs, so hot streaks count and one bad last tab
  doesn't. `elo_adj_peak` is the best end-of-year value.
- **combined** is the mean percentile of BP speaking CV and adjusted current Elo, over people with 5+ BP comps.
- **Judge metrics** cover prelim chairs on BP tabs (consensus ballots), for chairs with 25+ rooms.
  - `lean`: the average of (speaks given − the speaker's average in their other rounds at that tab). Positive
    means fairy, negative means tank.
  - `error`: the typical size of that gap (root-mean-square).
  - `error_team_level`: the same, but on team averages, so partner splits are removed.
  - Partner gaps: `partner_gap_excess` is how much wider than expected the chair splits partners;
    `gap3_share` is the share of 3+ point splits.
  - `strong_*`: the same measures, but only for speeches by people with BP speaking CV ≥ 8.5 (40+ such speeches).

## Caveats to mention when relevant

- **The dataset is a subset of Chen's list:** 2020+, S-B and above, no WSDC or NorthAms. Auto-CV scores here are
  usually at or below the official app's, especially for people whose best results are pre-2020 or at smaller
  tournaments.
- **Redacted and placeholder names** ("Speaker 1", "Redacted", "Swing") are excluded.
  `build/name_overrides.csv` in the source repo credits known redacted speakers.
- **Rating and judge uncertainties are optimistic,** because games and speeches within one room aren't
  independent. Treat small differences (about 30 Elo, or about 0.1 in judge error) as ties.
- **Dates come from each tab's rounds.** A few old tabs use approximate or placeholder dates (`date_source` in
  `tournaments.csv`).
