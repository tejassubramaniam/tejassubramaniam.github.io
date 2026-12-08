"""Filter the Auto-CV tournament list: 2020+, class S-B or above, university level, all regions;
no NorthAms (2v2 format). Writes data/tabs.csv."""
import re, pandas as pd
OK = ["S-WUDC", "S-AAA+", "S-AAA", "S-AA+", "S-AA", "S-A+", "S-A", "S-B"]
df = pd.read_csv("raw/sheet_list.csv")
sel = df[(df.year >= 2020) & df.speaking_class.isin(OK) & (df.level == "University") & (df.format != "NorthAms")]
cols = ["tournament", "home_url", "year", "date", "format", "region", "country", "speaking_class", "judging_class",
        "is_premier_regional_major", "no_wbr_speakers", "no_79.11plus_speakers", "no_teams2", "no_wbr_adjs", "no_adjs2"]
sel[cols].sort_values("tournament").to_csv("data/tabs.csv", index=False)
print(len(sel), "tabs;", (sel.year == 2026).sum(), "from 2026")
