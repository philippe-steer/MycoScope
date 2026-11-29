"""Calage phénologique « honnête » : gain de log-vraisemblance au-delà de l'effort d'observation.

Pour chaque observation datée : témoins au même endroit ±1-3 semaines (le bon moment dans la
saison) et à la même date ±1-10 ans (la bonne année), pondérés par l'effort (traceurs : polypores
pérennes à < 100 km, ±2 j). Fenêtres météo de 75 j comme dans l'appli. Le score d'une espèce est
la moyenne des deux gains ; validation croisée par blocs d'années, toujours évaluée sur la France.

Sources météo : SAFRAN-SIM2 (France, 8 km) et E-OBS (Europe, 0,25°, ETP d'Oudin recalée).

python -m mycoscope_pipeline.calib.honest --species girolle --occ occurrences.csv --sim2 sim2.npz \
    --pmtiles france.pmtiles [--eu-occ occ_europe.csv --eobs eobs_europe.npz] --out fit_girolle.json
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import math
import time
from collections import defaultdict

import numpy as np
import pandas as pd
from numba import njit, prange
from scipy.optimize import minimize

from ..model import ASPECT_DZ, TWI_MIN, load_species, moisture_offset
from .fastmodel import EPS, PNAMES, fruiting_one, params_from_species

WITHIN = np.array([-21, -14, -7, 7, 14, 21])
YEARS_ACROSS = 10
WIN = 75
# rapport ETP SAFRAN / ETP d'Oudin, par mois (calé sur 500 mailles SIM2, 1999-2025)
OUDIN_SCALE = np.array([1.44, 1.47, 1.38, 1.24, 1.07, 1.04, 1.06, 1.06, 1.09, 1.06, 1.15, 1.38])
FREE = ["t0", "t1", "t2", "t3", "lag_days", "lag_sd", "rain_ref_mm", "m0", "m1", "frost_c", "cold_shock",
        "persistence_days"]
SCALE = dict(t0=2, t1=2, t2=2, t3=2, lag_days=3, lag_sd=1.5, rain_ref_mm=10, m0=0.1, m1=0.1, frost_c=1.5,
             cold_shock=0.2, persistence_days=3)
LAM = 0.002


# ----------------------------------------------------------------------------- météo
class Source:
    """Séries quotidiennes [maille, jour] : P, T, TN, ETP ; doy par jour ; altitude des mailles."""

    def __init__(self, name, P, T, TN, E, day0, zc, lat, lon):
        self.name = name
        self.P, self.T, self.TN, self.E = (np.ascontiguousarray(a, np.float64) for a in (P, T, TN, E))
        self.day0 = day0
        nd = P.shape[1]
        self.doy = np.array([(day0 + dt.timedelta(days=k)).timetuple().tm_yday for k in range(nd)], np.int64)
        self.zc, self.lat, self.lon = zc.astype(float), lat, lon


def load_sim2(path, pmtiles):
    from .sample import habitat_pixels
    d = np.load(path, allow_pickle=False)
    X = d["data"]
    lat, lon = d["lat"], d["lon"]
    g = np.linspace(-1, 1, 5)
    LA = (lat[:, None, None] + g[None, :, None] * 4000 / 111000).repeat(5, 2).ravel()
    LO = (lon[:, None, None] + g[None, None, :] * 4000 / (111000 * np.cos(np.radians(lat)))[:, None, None]).repeat(5, 1).ravel()
    pz = habitat_pixels(pmtiles, LA, LO)
    ez = np.where(pz[:, 3] > 0, (pz[:, 3].astype(float) - 1) * 20, np.nan).reshape(len(lat), 25)
    with np.errstate(all="ignore"):
        zc = np.nanmean(ez, 1)
    return Source("SIM2", X[:, :, 0], X[:, :, 1], X[:, :, 2], X[:, :, 3], dt.date.fromisoformat(str(d["day0"])),
                  zc, lat, lon)


def load_eobs(path):
    d = np.load(path, allow_pickle=False)
    q = d["q"].astype(np.float32)
    q[d["q"] == -32768] = np.nan
    day0 = dt.date.fromisoformat(str(d["day0"]))
    nd = q.shape[1]
    mon = np.array([(day0 + dt.timedelta(days=k)).month for k in range(nd)])
    E = q[:, :, 3] / 100 * OUDIN_SCALE[mon - 1][None, :]
    zc = d["elev"].astype(float)
    return Source("E-OBS", q[:, :, 0] / 10, q[:, :, 1] / 100, q[:, :, 2] / 100, E, day0, zc, d["lat"], d["lon"]), d


# ----------------------------------------------------------------------------- cas / témoins
def clean(o: pd.DataFrame) -> pd.DataFrame:
    o = o.copy()
    o["date"] = pd.to_datetime(o["date"], errors="coerce").dt.date
    o = o.dropna(subset=["date", "lat", "lon"])
    o = o[[d.year >= 2000 and not (d.month == 1 and d.day == 1) for d in o.date]]
    o["k"] = o.lat.round(3).astype(str) + o.lon.round(3).astype(str)
    o = o.drop_duplicates(["species", "date", "k"]).drop(columns="k")
    d1 = o.date.map(lambda d: d.day == 1)
    share = d1.groupby(o.dataset).transform("mean")
    return o[~(d1 & (share > 0.2))].reset_index(drop=True)


class Effort:
    def __init__(self, lat, lon, days):
        self.by = defaultdict(list)
        for a, b, d in zip(lat, lon, days):
            self.by[int(d)].append((a, b))
        self.by = {k: np.array(v) for k, v in self.by.items()}

    def __call__(self, la, lo, days, half=2, R=100.0):
        kx = 111 * math.cos(math.radians(la))
        out = np.zeros(len(days))
        for j, d0 in enumerate(days):
            c = 0
            for dd in range(int(d0) - half, int(d0) + half + 1):
                p = self.by.get(dd)
                if p is not None:
                    c += np.count_nonzero(((p[:, 0] - la) * 111) ** 2 + ((p[:, 1] - lo) * kx) ** 2 < R * R)
            out[j] = c
        return out


class Cases:
    """Cas d'une source météo : jours à évaluer (cas, témoins), poids d'effort, groupes."""

    def __init__(self, src: Source, cell, day, elev, dm, lat, lon, year, effort: Effort):
        nd = src.P.shape[1]
        days, W, g, seg, keep = [], [], [], [], []
        for i in range(len(cell)):
            d0 = int(day[i])
            if d0 - 21 < WIN or d0 + 21 >= nd or cell[i] < 0 or not np.isfinite(src.zc[cell[i]]):
                continue
            wd = d0 + WITHIN
            ad = d0 + 364 * np.array([k for k in range(-YEARS_ACROSS, YEARS_ACROSS + 1) if k])
            ad = ad[(ad >= WIN) & (ad < nd)]
            dd = np.r_[d0, wd, ad]
            ok = np.isfinite(src.T[cell[i], dd]).all()
            if not ok:
                good = np.isfinite(src.T[cell[i], dd])
                if not good[:len(wd) + 1].all():
                    continue
                dd = dd[good]
            ew = effort(lat[i], lon[i], dd) + 1
            k = len(keep)
            days.append(dd); W.append(ew); g.append(np.full(len(dd), k)); seg.append(len(dd)); keep.append(i)
        self.keep = np.array(keep, int)
        self.n = len(keep)
        self.src = src
        self.day = np.concatenate(days).astype(np.int64) if days else np.zeros(0, np.int64)
        self.W = np.concatenate(W) if W else np.zeros(0)
        self.g = np.concatenate(g).astype(np.int64) if g else np.zeros(0, np.int64)
        self.off = np.cumsum([0] + seg).astype(np.int64)
        self.cell = np.asarray(cell)[self.keep].astype(np.int64)
        self.elev = np.asarray(elev, float)[self.keep]
        self.dm = np.asarray(dm, float)[self.keep]
        self.year = np.asarray(year)[self.keep]

    def subset(self, m):
        c = object.__new__(Cases)
        idx = np.nonzero(m)[0]
        c.src, c.n = self.src, len(idx)
        days, W, g, seg = [], [], [], []
        for k, i in enumerate(idx):
            a, b = self.off[i], self.off[i + 1]
            days.append(self.day[a:b]); W.append(self.W[a:b]); g.append(np.full(b - a, k)); seg.append(b - a)
        c.day = np.concatenate(days) if days else np.zeros(0, np.int64)
        c.W = np.concatenate(W) if W else np.zeros(0)
        c.g = np.concatenate(g).astype(np.int64) if g else np.zeros(0, np.int64)
        c.off = np.cumsum([0] + seg).astype(np.int64)
        c.cell, c.elev, c.dm, c.year = self.cell[idx], self.elev[idx], self.dm[idx], self.year[idx]
        c.keep = self.keep[idx]
        return c


@njit(parallel=True, cache=True)
def _fwin(p, day, g, cell, elev, dm, P, T, TN, ET, DOY, ZC, win):
    out = np.empty(day.shape[0])
    for k in prange(day.shape[0]):
        c = cell[g[k]]
        a = day[k] - win + 1
        f = fruiting_one(p, P[c, a:day[k] + 1], T[c, a:day[k] + 1], TN[c, a:day[k] + 1], ET[c, a:day[k] + 1],
                         DOY[a:day[k] + 1], ZC[c], elev[g[k]], dm[g[k]])
        out[k] = f[win - 1]
    return out


NW = len(WITHIN) + 1


def gains(p, C: Cases) -> np.ndarray:
    """(n, 2) : gains intra-saison et inter-annuel par cas."""
    if C.n == 0:
        return np.zeros((0, 2))
    s = C.src
    F = _fwin(p, C.day, C.g, C.cell, C.elev, C.dm, s.P, s.T, s.TN, s.E, s.doy, s.zc, WIN)
    out = np.zeros((C.n, 2))
    for i in range(C.n):
        a, b = C.off[i], C.off[i + 1]
        f, w = F[a:b], C.W[a:b]
        for j, sl in enumerate((slice(0, NW), np.r_[0, NW:b - a])):
            ff, ww = f[sl], w[sl]
            if len(ff) < 2:
                continue
            out[i, j] = np.log((ff[0] + EPS) * ww[0] / ((ff + EPS) * ww).sum()) - np.log(ww[0] / ww.sum())
    return out


def score(p, sets):
    tot, n = 0.0, 0
    for C in sets:
        if C.n:
            tot += gains(p, C).sum(0).sum()
            n += C.n
    return tot / max(n, 1)


def _full(th, p0):
    p = p0.copy()
    for k, v in zip(FREE, th):
        p[PNAMES.index(k)] = v
    p[2:6] = np.sort(p[2:6])
    p[9:11] = np.sort(p[9:11])
    return p


def _bounds(p0):
    b = dict(t0=(p0[2] - 6, p0[2] + 6), t1=(p0[3] - 6, p0[3] + 6), t2=(p0[4] - 6, p0[4] + 6),
             t3=(p0[5] - 6, p0[5] + 6), lag_days=(2, 35), lag_sd=(1, 10), rain_ref_mm=(5, 80), m0=(0, 0.6),
             m1=(0.1, 0.85), frost_c=(-6, 3), cold_shock=(0, 0.8), persistence_days=(2, 25))
    return [b[k] for k in FREE]


def fit(p0, sets, maxfev=600):
    th0 = np.array([p0[PNAMES.index(k)] for k in FREE])

    def obj(th):
        pen = LAM * sum(((v - p0[PNAMES.index(k)]) / SCALE[k]) ** 2 for k, v in zip(FREE, th))
        return -score(_full(th, p0), sets) + pen

    r = minimize(obj, th0, method="Powell", bounds=_bounds(p0), options=dict(maxfev=maxfev, xtol=1e-2, ftol=1e-4))
    return _full(r.x, p0)


# ----------------------------------------------------------------------------- données
def france_cases(sid, occ, sim: Source, pmtiles, effort_fr):
    from pyproj import Transformer
    from scipy.spatial import cKDTree
    from .sample import habitat_pixels
    o = occ[occ.species == sid]
    px = habitat_pixels(pmtiles, o.lat.to_numpy(), o.lon.to_numpy())
    m = px[:, 3] > 0
    o, px = o[m], px[m]
    tr = Transformer.from_crs("EPSG:4326", "EPSG:27572", always_xy=True)
    sx, sy = tr.transform(sim.lon, sim.lat)
    tree = cKDTree(np.c_[sx, sy])
    ox, oy = tr.transform(o.lon.to_numpy(), o.lat.to_numpy())
    dist, ci = tree.query(np.c_[ox, oy])
    cell = np.where(dist < 6000, ci, -1)
    b = px[:, 2].astype(int)
    elev = (px[:, 3].astype(float) - 1) * 20 + np.array(ASPECT_DZ)[b & 15]
    twi = np.where((b >> 4) > 0, TWI_MIN + (b >> 4) - 0.5, 7.0)
    day = np.array([(d - sim.day0).days for d in o.date])
    return Cases(sim, cell, day, elev, moisture_offset(twi), o.lat.to_numpy(), o.lon.to_numpy(),
                 np.array([d.year for d in o.date]), effort_fr)


def europe_cases(sid, occ, src: Source, d, effort_eu, cap=6000, seed=0):
    o = occ[(occ.species == sid) & np.isfinite(occ.elev)]
    if len(o) > cap:
        o = o.sample(cap, random_state=seed)
    iy = np.floor((o.lat.to_numpy() - 25.375) / 0.25 + 0.5).astype(int)
    ix = np.floor((o.lon.to_numpy() + 40.375) / 0.25 + 0.5).astype(int)
    lut = {(a, b): k for k, (a, b) in enumerate(zip(d["iy"], d["ix"]))}
    cell = np.array([lut.get((a, b), -1) for a, b in zip(iy, ix)])
    day = np.array([(x - src.day0).days for x in o.date])
    return Cases(src, cell, day, o.elev.to_numpy(), np.zeros(len(o)), o.lat.to_numpy(), o.lon.to_numpy(),
                 np.array([x.year for x in o.date]), effort_eu)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--species", required=True)
    ap.add_argument("--occ", required=True)
    ap.add_argument("--sim2", required=True)
    ap.add_argument("--pmtiles", required=True)
    ap.add_argument("--eu-occ")
    ap.add_argument("--eobs")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    t0 = time.time()
    sp = {s["id"]: s for s in load_species()}[a.species]
    p0 = params_from_species(sp)
    occ = clean(pd.read_csv(a.occ))
    sim = load_sim2(a.sim2, a.pmtiles)
    tr = occ[occ.species == "_effort"]
    eff_fr = Effort(tr.lat, tr.lon, [(x - sim.day0).days for x in tr.date])
    FR = france_cases(a.species, occ, sim, a.pmtiles, eff_fr)
    EU = None
    if a.eobs:
        src, d = load_eobs(a.eobs)
        eo = pd.read_csv(a.eu_occ)
        # fusion GBIF : groupby.apply de pandas ≥ 2.2 a perdu les colonnes de groupement
        from .gbif import EFFORT, TAXA
        t2s = {n: k for k, v in {**TAXA, **EFFORT}.items() for n in v}
        eo["species"] = eo["species"].fillna(eo["taxon"].map(t2s))
        eo["country"] = eo["country"].fillna("?")
        eo = clean(eo)
        tre = eo[eo.species == "_effort"]
        eff_eu = Effort(tre.lat, tre.lon, [(x - src.day0).days for x in tre.date])
        EU = europe_cases(a.species, eo, src, d, eff_eu)
    print(f"::notice title={a.species}::France {FR.n} cas, Europe {EU.n if EU else 0} cas ({time.time() - t0:.0f} s)")
    res = dict(id=a.species, n_fr=FR.n, n_eu=EU.n if EU else 0, p0=p0.tolist())
    folds = FR.year % 4
    out = {"prior": [], "fr": [], "fr+eu": []}
    for f in range(4):
        te = FR.subset(folds == f)
        trn = FR.subset(folds != f)
        out["prior"].append(gains(p0, te))
        out["fr"].append(gains(fit(p0, [trn]), te))
        if EU is not None:
            eu_tr = EU.subset(EU.year % 4 != f)
            out["fr+eu"].append(gains(fit(p0, [trn, eu_tr]), te))
        print(f"::notice title={a.species} pli {f}::{time.time() - t0:.0f} s")
    for k, v in out.items():
        if v:
            res["cv_" + k] = np.concatenate(v).mean(0).round(4).tolist()
    res["p_fr"] = fit(p0, [FR], 900).tolist()
    if EU is not None:
        res["p_fr_eu"] = fit(p0, [FR, EU], 900).tolist()
        res["eu_prior"] = gains(p0, EU).mean(0).round(4).tolist()
    json.dump(res, open(a.out, "w"))
    s = {k: round(sum(v), 3) for k, v in res.items() if k.startswith("cv_")}
    print(f"::notice title={a.species} résultat::{s} ({time.time() - t0:.0f} s)")


if __name__ == "__main__":
    import sys
    import traceback
    try:
        main()
    except Exception as e:  # noqa: BLE001
        print("::error title=honest::" + f"{type(e).__name__}: " + " | ".join(traceback.format_exc().splitlines()[-8:])[:1800])
        sys.exit(1)
