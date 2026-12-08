# Debate speaker stats

A dataset of competitive university tabs worldwide (2020 onwards, class S-B or above) and a Claude skill that looks up a debater's
speaker averages and Auto-CV scores.

- `skill/debate-speaker-stats/` — the skill (SKILL.md, `scripts/lookup.py`, bundled `data/`). Zip this folder to
  upload it to Claude.
- `build/` — scripts that rebuild the data:
  1. `select_tabs.py`: filters the Auto-CV tournament list (`raw/sheet_list.csv`, exported from the
     "List of Tournaments (Main)" sheet) to `data/tabs.csv`: 2020+, class S-B or above, university level, all regions, no NorthAms.
  2. `scrape.py`: caches each tab's Tabbycat API responses in `raw/tabs/` (gitignored). Re-runnable; `--force` refreshes.
  3. `process.py`: builds `skill/debate-speaker-stats/data/` from the cache, scoring Auto-CV achievements.
     `name_overrides.csv` credits identified redacted speakers.
  4. `analysis.py`: person-level tables (speaker metrics, Elo, Glicko-2, judge metrics); `aliases.csv` merges
     known spelling variants (Matt/Matthew).

To refresh: re-export the sheet to `raw/sheet_list.csv`, then run the four scripts from this folder in order,
then re-zip the skill.
