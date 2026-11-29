"""Climatologie SAFRAN-SIM2 (2000-…) sur toute la grille 8 km, pour l'enveloppe climatique.

python -m mycoscope_pipeline.calib.climgrid climat.npz --work work/
Sortie : lat, lon, x, y et normales P_an, P_ete, P_aut (mm), T_ete, TN_hiv (°C), BH_ete (mm).
"""
from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np
import pandas as pd

from .sim2 import TO_WGS, _col, resources, stream

NAMES = ["P_an", "P_ete", "P_aut", "T_ete", "TN_hiv", "BH_ete"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("out")
    ap.add_argument("--work", type=Path, default=Path("work"))
    a = ap.parse_args()
    a.work.mkdir(parents=True, exist_ok=True)
    acc: dict[tuple[float, float], np.ndarray] = {}
    # sommes : P, n ; P_jja, n_jja ; P_son, n_son ; T_jja, nT_jja ; TN_djf, n_djf ; ETP_jja, nE_jja
    for (y0, y1, url) in sorted(resources()):
        if y1 < 2000:
            continue
        fh, path = stream(url, a.work)
        try:
            with fh:
                for chunk in pd.read_csv(fh, sep=";", chunksize=2_000_000, low_memory=False):
                    chunk.columns = [c.strip().upper() for c in chunk.columns]
                    cx = _col(chunk.columns, r"LAMBX", r"X", r"LAMB_X")
                    cy = _col(chunk.columns, r"LAMBY", r"Y", r"LAMB_Y")
                    cd = _col(chunk.columns, r"DATE", r"DATE_Q", r"AAAAMMJJ")
                    cpl = _col(chunk.columns, r"PRELIQ_Q", r"PRELIQ", r"PRELIQ.*")
                    cps = _col(chunk.columns, r"PRENEI_Q", r"PRENEI", r"PRENEI.*")
                    ct = _col(chunk.columns, r"T_Q", r"T", r"TMOY.*", r"T_MOY.*")
                    ctn = _col(chunk.columns, r"TINF_H_Q", r"TINF_H", r"TINF.*", r"TN.*")
                    ce = _col(chunk.columns, r"ETP_Q", r"ETP", r"ETP.*")
                    s = chunk[cd].astype(str).str.replace("-", "").str[:8]
                    yr = s.str[:4].astype(int).to_numpy()
                    mo = s.str[4:6].astype(int).to_numpy()
                    keep = yr >= 2000
                    if not keep.any():
                        continue
                    df = pd.DataFrame({
                        "x": chunk[cx].to_numpy(float)[keep], "y": chunk[cy].to_numpy(float)[keep],
                        "P": (chunk[cpl].to_numpy(float) + chunk[cps].to_numpy(float))[keep],
                        "T": chunk[ct].to_numpy(float)[keep], "TN": chunk[ctn].to_numpy(float)[keep],
                        "E": chunk[ce].to_numpy(float)[keep], "m": mo[keep]})
                    jja = df.m.isin([6, 7, 8]); son = df.m.isin([9, 10, 11]); djf = df.m.isin([12, 1, 2])
                    parts = pd.DataFrame({
                        "x": df.x, "y": df.y, "P": df.P, "n": 1.0,
                        "Pj": df.P.where(jja, 0), "nj": jja.astype(float),
                        "Ps": df.P.where(son, 0), "ns": son.astype(float),
                        "Tj": df["T"].where(jja, 0), "Tn": df.TN.where(djf, 0), "nd": djf.astype(float),
                        "Ej": df.E.where(jja, 0)})
                    g = parts.groupby(["x", "y"]).sum()
                    for (x, y), v in zip(g.index, g.to_numpy()):
                        acc[(x, y)] = acc.get((x, y), 0) + v
        except Exception as e:  # noqa: BLE001
            print(f"::warning title=SIM2 {path.name}::{type(e).__name__} {e}"[:700])
        finally:
            path.unlink(missing_ok=True)
        print(f"::notice title=Climat {y0}-{y1}::{len(acc)} mailles")
    keys = np.array(list(acc.keys()))
    S = np.array(list(acc.values()))
    P, n, Pj, nj, Ps, ns, Tj, Tn, nd, Ej = S.T
    clim = np.c_[P / n * 365.25, Pj / nj * 92, Ps / ns * 91, Tj / nj, Tn / nd, (Pj - Ej) / nj * 92]
    lon, lat = TO_WGS.transform(keys[:, 0] * 100, keys[:, 1] * 100)
    np.savez_compressed(a.out, x=keys[:, 0], y=keys[:, 1], lat=lat, lon=lon, clim=clim.astype(np.float32),
                        names=np.array(NAMES))
    print(f"::notice title=Climat::{len(keys)} mailles ; P_an {np.nanpercentile(clim[:, 0], [5, 50, 95]).round()}")


if __name__ == "__main__":
    import sys
    import traceback
    try:
        main()
    except Exception as e:  # noqa: BLE001
        print(f"::error title=Climat::{type(e).__name__}: " + " | ".join(traceback.format_exc().splitlines()[-6:])[:1700])
        sys.exit(1)
