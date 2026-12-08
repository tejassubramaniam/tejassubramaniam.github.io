"""Person-level analysis for the skill. Reads the skill's data (built by process.py) and the raw draws
(raw/tabs/*/pairings) and writes three tables to skill/debate-speaker-stats/data/:

  people.csv           every tab name -> person id (spelling variants merged) and display name
  speaker_metrics.csv  per person: speaker averages, best periods, Auto-CV, Elo, Glicko-2, combined score
  judge_metrics.csv    per chair: lean, calibration, partner gaps, scoring of strong speakers

Speaker averages, Elo and Glicko-2 use BP tabs only. Elo/Glicko games: every pair of speakers in a prelim
room, higher speaks wins, equal speaks draw.
"""
import gzip, itertools, json, math, re, sys
from collections import Counter, defaultdict
from pathlib import Path
import numpy as np, pandas as pd

DATA = Path("skill/debate-speaker-stats/data")
sys.path.insert(0, "skill/debate-speaker-stats/scripts")
import lookup as L  # noqa: E402  (name matching and CV scoring)

ELO_K = 4.0                 # per pairwise game; each speaker plays 7 games a round
ELO_PEAK_MIN_ROUNDS = 15    # ignore peaks from someone's first few tabs
REF_TOP = 50                # year reference: mean Elo of that year's top-50 active speakers
GLICKO_TAU, GLICKO_SCALE = 0.5, 173.7178
STRONG_CV = 8.5             # "strong speaker" cutoff for judges' top-end stats


# ---------- people ---------------------------------------------------------------------------
def person_ids(names):
    """Union-find over name keys: full key, plus first+last for names of 3+ words, plus build/aliases.csv."""
    par = {}

    def find(x):
        while par.setdefault(x, x) != x:
            par[x] = par[par[x]]
            x = par[x]
        return x

    def ks(n):
        w = L.words(n)
        return (["".join(w)] + ([w[0] + w[-1]] if len(w) > 2 else [])) if w else []

    for n in names:
        k = ks(n)
        for x in k[1:]:
            par[find(x)] = find(k[0])
    alias = Path(__file__).with_name("aliases.csv")
    if alias.exists():
        for line in alias.read_text().splitlines()[1:]:
            group = [ks(x)[0] for x in line.split("|") if ks(x)]
            for x in group[1:]:
                par[find(x)] = find(group[0])
    return {n: find(ks(n)[0]) for n in names if ks(n)}


# ---------- rooms (from the cached draws) ----------------------------------------------------
def rooms_for(tournaments):
    rows = []
    key = lambda n: re.sub(r"[^a-z0-9]+", "_", n.lower()).strip("_")
    for tn in tournaments:
        d = Path("raw/tabs") / key(tn)
        try:
            rounds = json.load(gzip.open(d / "rounds.json.gz", "rt")) or []
            pair = json.load(gzip.open(d / "pairings.json.gz", "rt")) or {}
            adjs = json.load(gzip.open(d / "adjudicators.json.gz", "rt")) or []
        except FileNotFoundError:
            continue
        names = {a["url"]: a["name"] for a in adjs if not a.get("anonymous")}
        for r in rounds:
            if r.get("stage") != "P":
                continue
            for p in pair.get(r["url"]) or []:
                a = p.get("adjudicators") or {}
                chair = names.get(a.get("chair"))
                for tm in p.get("teams", []):
                    rows.append((tn, r["seq"], tm["team"], p["id"], chair))
    return pd.DataFrame(rows, columns=["tournament", "round", "team", "room", "chair"])


# ---------- ratings ---------------------------------------------------------------------------
def elo_run(m):
    """m: BP speeches with room, person p, date. Returns current, peak and per-tab snapshots."""
    elo = defaultdict(lambda: 1500.0)
    peak, rounds_played, seen, snaps = defaultdict(lambda: np.nan), defaultdict(int), defaultdict(set), []
    for (t, _), g in m.groupby(["tournament", "round"], sort=False):
        delta = defaultdict(float)
        for _, room in g.groupby("room"):
            ps, sc = room.p.values, room.speaks.values
            for i, j in itertools.combinations(range(len(ps)), 2):
                e = 1 / (1 + 10 ** ((elo[ps[j]] - elo[ps[i]]) / 400))
                s = 1.0 if sc[i] > sc[j] else 0.0 if sc[i] < sc[j] else 0.5
                delta[ps[i]] += ELO_K * (s - e)
                delta[ps[j]] -= ELO_K * (s - e)
        for p, dv in delta.items():
            elo[p] += dv
            rounds_played[p] += 1
            seen[p].add(t)
            if rounds_played[p] >= ELO_PEAK_MIN_ROUNDS:
                peak[p] = np.nanmax([peak[p], elo[p]])
            snaps.append((p, t, int(t[-4:]), elo[p], len(seen[p])))
    snaps = pd.DataFrame(snaps, columns=["p", "tournament", "year", "elo", "n"]).drop_duplicates(["p", "tournament"], keep="last")
    return dict(elo), dict(peak), snaps


def glicko_run(m):
    sc_ = GLICKO_SCALE
    mu, phi, sig, last = defaultdict(float), defaultdict(lambda: 350 / sc_), defaultdict(lambda: 0.06), {}
    peak = defaultdict(lambda: np.nan)
    gf = lambda p: 1 / math.sqrt(1 + 3 * p * p / math.pi ** 2)

    def new_sigma(sg, ph, v, dl):
        a = math.log(sg * sg)
        f = lambda x: math.exp(x) * (dl**2 - ph**2 - v - math.exp(x)) / (2 * (ph**2 + v + math.exp(x)) ** 2) - (x - a) / GLICKO_TAU**2
        A = a
        if dl**2 > ph**2 + v:
            B = math.log(dl**2 - ph**2 - v)
        else:
            k = 1
            while f(a - k * GLICKO_TAU) < 0:
                k += 1
            B = a - k * GLICKO_TAU
        fA, fB = f(A), f(B)
        while abs(B - A) > 1e-6:
            C = A + (A - B) * fA / (fB - fA)
            fC = f(C)
            if fC * fB <= 0:
                A, fA = B, fB
            else:
                fA /= 2
            B, fB = C, fC
        return math.exp(A / 2)

    for per, pg in m.groupby("period", sort=True):
        opp = defaultdict(list)
        for _, room in pg.groupby(["tournament", "round", "room"]):
            ps, sc = room.p.values, room.speaks.values
            for i, j in itertools.combinations(range(len(ps)), 2):
                s = 1.0 if sc[i] > sc[j] else 0.0 if sc[i] < sc[j] else 0.5
                opp[ps[i]].append((ps[j], s))
                opp[ps[j]].append((ps[i], 1 - s))
        for p in opp:  # rating deviation grows with months away
            k = per - last.get(p, per)
            phi[p] = min(math.sqrt(phi[p] ** 2 + k * sig[p] ** 2), 350 / sc_)
        snap = {p: (mu[p], phi[p]) for p in opp}
        upd = {}
        for p, lst in opp.items():
            mm, ph = snap[p]
            vi = ds = 0.0
            for o, s in lst:
                mo, po = snap[o]
                g_ = gf(po)
                E = 1 / (1 + math.exp(-g_ * (mm - mo)))
                vi += g_ * g_ * E * (1 - E)
                ds += g_ * (s - E)
            v = 1 / vi
            sn = new_sigma(sig[p], ph, v, v * ds)
            phn = 1 / math.sqrt(1 / (ph**2 + sn**2) + 1 / v)
            upd[p] = (mm + phn**2 * ds, phn, sn)
        for p, (a, b, c) in upd.items():
            mu[p], phi[p], sig[p], last[p] = a, b, c, per
            if sc_ * b <= 50:
                peak[p] = np.nanmax([peak[p], 1500 + sc_ * a])
    cur = {p: 1500 + sc_ * mu[p] for p in mu}
    rd = {p: sc_ * phi[p] for p in mu}
    return cur, rd, dict(peak)


# ---------- main ------------------------------------------------------------------------------
def main():
    tours = pd.read_csv(DATA / "tournaments.csv")
    sp = pd.read_csv(DATA / "speeches.csv.gz")
    sa = pd.read_csv(DATA / "speaking_achievements.csv.gz")
    ja = pd.read_csv(DATA / "judging_achievements.csv.gz")
    tours["date"] = pd.to_datetime(tours.date)
    fmt = tours.set_index("tournament").format
    date = tours.set_index("tournament").date

    rooms = rooms_for(tours[tours.scraped & (tours.format == "BP")].tournament)
    names = set(sp.name.dropna()) | set(sa.name.dropna()) | set(ja.name.dropna()) | set(rooms.chair.dropna())
    pid = person_ids(names)
    disp = defaultdict(Counter)
    for n in sp.name.dropna():
        if n in pid:
            disp[pid[n]][n] += 1
    for n in list(sa.name.dropna()) + list(ja.name.dropna()) + list(rooms.chair.dropna()):
        if n in pid and not disp[pid[n]]:
            disp[pid[n]][n] += 0
    display = {p: c.most_common(1)[0][0] for p, c in disp.items() if c}
    pd.DataFrame({"name": list(pid), "person": [pid[n] for n in pid]}).assign(
        display=lambda d: d.person.map(display)).to_csv(DATA / "people.csv", index=False)

    # ---- per-person tab averages (BP) ----
    bp = sp[sp.tournament.map(fmt) == "BP"].copy()
    bp["p"] = bp.name.map(pid)
    bp = bp[bp.p.notna()]
    per = bp.groupby(["p", "tournament", "team"]).speaks.agg(["sum", "size"]).reset_index()
    per["date"] = per.tournament.map(date)
    per["year"] = per.tournament.str[-4:].astype(int)
    per["acad"] = per.date.apply(lambda d: d.year if d.month >= 5 else d.year - 1)   # May-April years
    per = per.sort_values(["p", "date", "tournament"])
    avg = lambda g: g["sum"].sum() / g["size"].sum()
    rows = {}
    for p, g in per.groupby("p"):
        r = {"comps_bp": len(g), "career_avg": avg(g), "last5_avg": avg(g.tail(5)), "last10_avg": avg(g.tail(10))}
        for col, label, mn in (("year", "best_cal_year", 5), ("acad", "best_acad_year", 5)):
            yy = g.groupby(col).agg(s=("sum", "sum"), n=("size", "sum"), c=("tournament", "size"))
            yy = yy[yy.c >= mn]
            if len(yy):
                v = (yy.s / yy.n)
                r[label] = v.max(); r[label + "_when"] = int(v.idxmax()); r[label + "_comps"] = int(yy.c[v.idxmax()])
        yy = g.groupby("year").agg(s=("sum", "sum"), n=("size", "sum"), c=("tournament", "size"))
        pairs = [((yy.s[a] + yy.s[b]) / (yy.n[a] + yy.n[b]), a, b, yy.c[a] + yy.c[b]) for a, b in itertools.combinations(yy.index, 2)]
        pairs = [x for x in pairs if x[3] >= 8]
        cons = [x for x in pairs if x[2] - x[1] == 1]
        if cons:
            b_ = max(cons); r.update(best_consec_pair=b_[0], best_consec_pair_when=f"{b_[1]}-{b_[2]}")
        if pairs:
            b_ = max(pairs); r.update(best_any_pair=b_[0], best_any_pair_when=f"{b_[1]}+{b_[2]}")
        rows[p] = r
    met = pd.DataFrame.from_dict(rows, orient="index")

    # ---- Auto-CV (BP only and all formats) ----
    for suffix, keep in (("_bp", lambda t: fmt.get(t) == "BP"), ("_all", lambda t: True)):
        s_pts, j_pts = defaultdict(list), defaultdict(list)
        for r in sa.itertuples():
            if r.name in pid and r.points > 0 and keep(r.tournament):
                s_pts[pid[r.name]].append(r.points)
        for r in ja.itertuples():
            if r.name in pid and r.points > 0 and keep(r.tournament):
                j_pts[pid[r.name]].append((r.points, r.kind == "adjcore"))
        cv = {p: L.cv_scores(s_pts.get(p, []), j_pts.get(p, [])) for p in set(s_pts) | set(j_pts)}
        cvdf = pd.DataFrame.from_dict(cv, orient="index", columns=["cv_speaking" + suffix, "cv_judging" + suffix, "cv_combined" + suffix])
        met = met.join(cvdf, how="outer")

    # ---- ratings ----
    m = bp.merge(rooms, on=["tournament", "round", "team"], how="inner")
    m["date"] = m.tournament.map(date)
    m["period"] = m.date.dt.year * 12 + m.date.dt.month
    m = m.sort_values(["date", "tournament", "round"])
    print(f"rating games from {len(m)} speeches in {m.tournament.nunique()} BP tabs", flush=True)
    elo, elo_peak, snaps = elo_run(m)
    year_end = snaps[snaps.n >= 5].sort_values("n").groupby(["p", "year"]).elo.last().reset_index()
    ref = year_end.groupby("year").elo.apply(lambda s: s.nlargest(REF_TOP).mean())  # one rating per person per year
    print("year reference (top-50 mean Elo):", ref.round(0).to_dict(), flush=True)
    snaps["rel"] = snaps.elo - snaps.year.map(ref)
    sg = snaps.sort_values("n").groupby("p")
    rel = pd.DataFrame({"elo_adj_last": sg.rel.last(), "elo_adj_median5": sg.rel.apply(lambda s: s.tail(5).median())})
    rel["elo_adj_current"] = rel.max(axis=1)        # one-sided: hot streaks count, one bad last tab doesn't
    ye = snaps[snaps.n >= 5].sort_values("n").groupby(["p", "year"]).rel.last().reset_index()
    rel["elo_adj_peak"] = ye.groupby("p").rel.max()
    rel["elo_adj_peak_year"] = ye.loc[ye.groupby("p").rel.idxmax()].set_index("p").year
    rel["elo_adj_blend"] = (rel.elo_adj_current + rel.elo_adj_peak) / 2
    met = met.join(pd.DataFrame({"elo": pd.Series(elo), "elo_peak": pd.Series(elo_peak)}), how="outer").join(rel, how="left")
    print("Elo done", flush=True)
    gl, rd, gpeak = glicko_run(m)
    met = met.join(pd.DataFrame({"glicko": pd.Series(gl), "glicko_rd": pd.Series(rd), "glicko_peak": pd.Series(gpeak)}), how="left")
    print("Glicko-2 done", flush=True)

    # ---- combined: mean percentile of BP speaking CV and adjusted current Elo ----
    pool = met[(met.comps_bp >= 5) & met.cv_speaking_bp.notna() & met.elo_adj_current.notna()]
    met["combined_pct"] = ((pool.cv_speaking_bp.rank(pct=True) + pool.elo_adj_current.rank(pct=True)) / 2 * 100).reindex(met.index)
    met.insert(0, "name", met.index.map(lambda p: display.get(p, p)))
    met.index.name = "person"
    met.round(3).to_csv(DATA / "speaker_metrics.csv")

    # ---- judges (chairs, BP prelims) ----
    m["n_tab"] = m.groupby(["tournament", "p", "team"]).speaks.transform("size")
    m["tot"] = m.groupby(["tournament", "p", "team"]).speaks.transform("sum")
    j = m[(m.n_tab >= 4) & m.chair.notna()].copy()
    j["resid"] = j.speaks - (j.tot - j.speaks) / (j.n_tab - 1)
    j["exp"] = (j.tot - j.speaks) / (j.n_tab - 1)
    j["judge"] = j.chair.map(pid)
    j = j[j.judge.notna()]
    j["strong"] = j.p.map(met.cv_speaking_bp).fillna(0) >= STRONG_CV
    team = j.groupby(["tournament", "round", "team"]).filter(lambda x: len(x) == 2).groupby(["tournament", "round", "team"]).agg(
        judge=("judge", "first"), tres=("resid", "mean"),
        gap=("speaks", lambda s: abs(s.iloc[0] - s.iloc[1])), egap=("exp", lambda s: abs(s.iloc[0] - s.iloc[1])))
    rms = lambda x: float(np.sqrt((x ** 2).mean()))
    g = j.groupby("judge")
    jm = pd.DataFrame({
        "rooms": g.apply(lambda x: x[["tournament", "room"]].drop_duplicates().shape[0]), "tabs": g.tournament.nunique(),
        "lean": g.resid.mean(), "error": g.resid.apply(rms)})
    tg = team.groupby("judge")
    jm["error_team_level"] = tg.tres.apply(rms)
    jm["partner_gap"] = tg.gap.mean()
    jm["partner_gap_excess"] = (team.gap - team.egap).groupby(team.judge).mean()
    jm["same_score_share"] = tg.gap.apply(lambda s: (s == 0).mean())
    jm["gap3_share"] = tg.gap.apply(lambda s: (s >= 3).mean())
    jm["gap3_share_even_partners"] = team[team.egap < 1].groupby("judge").gap.apply(lambda s: (s >= 3).mean())
    st = j[j.strong].groupby("judge")
    jm["strong_speeches"] = st.size()
    jm["strong_lean"] = st.resid.mean()
    jm["strong_error"] = st.resid.apply(rms)
    jm = jm.join(met[["cv_speaking_bp", "cv_combined_bp"]], how="left")
    jm.insert(0, "name", jm.index.map(lambda p: display.get(p, p)))
    jm.index.name = "person"
    jm.round(3).to_csv(DATA / "judge_metrics.csv")
    print(f"{len(met)} people, {len(jm)} chairs", flush=True)


if __name__ == "__main__":
    main()
