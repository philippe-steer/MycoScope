"""Calage européen : observations GBIF d'autres pays et météo E-OBS (0,25°) aux observations.

python -m mycoscope_pipeline.calib.europe gbif DK occ_DK.csv
python -m mycoscope_pipeline.calib.europe eobs occ.csv eobs.npz --work work/
E-OBS ne fournit pas l'évapotranspiration : ETP d'Oudin (2005), à partir de la température
moyenne et du rayonnement extraterrestre (recalée sur SAFRAN-SIM2 lors de l'analyse).
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import math
from pathlib import Path

import numpy as np
import requests

from .gbif import EFFORT, TAXA, UA, occurrences, taxon_key

EOBS = "https://knmi-ecad-assets-prd.s3.amazonaws.com/ensembles/data/Grid_0.25deg_reg_ensemble/"
VERSION = "v33.0e"
CHUNKS = ["1995-2010", "2011-2025"]
DAY0 = dt.date(2004, 6, 1)
YEARS = range(2005, 2026)
CAP = 1500          # observations max par taxon, pays et année (temps de téléchargement)


def gbif_country(country: str, out: str):
    n = 0
    keys = {}
    with open(out, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["species", "taxon", "gbif_id", "date", "lat", "lon", "uncert_m", "dataset", "basis", "country"])
        for sid, names in {**TAXA, **EFFORT}.items():
            ns = 0
            for name in names:
                if name not in keys:
                    keys[name] = taxon_key(name)
                for y in YEARS:
                    for o in occurrences(keys[name], y, country, CAP):
                        ev = o.get("eventDate") or ""
                        if len(ev) < 10 or not ev[:10].replace("-", "").isdigit():
                            continue
                        if "/" in ev and ev.split("/")[0][:10] != ev.split("/")[-1][:10]:
                            continue
                        lat, lon = o.get("decimalLatitude"), o.get("decimalLongitude")
                        if lat is None or lon is None or not (34 < lat < 72 and -25 < lon < 45):
                            continue
                        w.writerow([sid, name, o.get("key"), ev[:10], round(lat, 5), round(lon, 5),
                                    o.get("coordinateUncertaintyInMeters") or "", o.get("datasetKey"),
                                    o.get("basisOfRecord"), country])
                        ns += 1
            n += ns
            print(f"::notice title=GBIF {country} {sid}::{ns}")
    print(f"::notice title=GBIF {country}::{n} observations")


def _download(url: str, work: Path) -> Path:
    p = work / url.rsplit("/", 1)[-1]
    if not p.exists():
        with requests.get(url, headers=UA, stream=True, timeout=900) as r:
            r.raise_for_status()
            with open(p, "wb") as f:
                for c in r.iter_content(1 << 22):
                    f.write(c)
    return p


def oudin(tg: np.ndarray, lat: np.ndarray, doy: np.ndarray) -> np.ndarray:
    """ETP d'Oudin (mm/j) : Re/(λρ)·(T+5)/100 si T > -5 °C ; Re rayonnement extraterrestre."""
    phi = np.radians(lat)[:, None]
    J = doy[None, :].astype(float)
    dr = 1 + 0.033 * np.cos(2 * np.pi * J / 365)
    dec = 0.409 * np.sin(2 * np.pi * J / 365 - 1.39)
    ws = np.arccos(np.clip(-np.tan(phi) * np.tan(dec), -1, 1))
    re = 24 * 60 / np.pi * 0.0820 * dr * (ws * np.sin(phi) * np.sin(dec) + np.cos(phi) * np.cos(dec) * np.sin(ws))
    return np.where(tg > -5, re / 2.45 * (tg + 5) / 100, 0.0)


def eobs(occ_csv: str, out: str, work: Path):
    import netCDF4
    import pandas as pd
    work.mkdir(parents=True, exist_ok=True)
    occ = pd.read_csv(occ_csv)
    # mailles 0,25° utiles
    iy = np.floor((occ.lat.to_numpy() - 25.375) / 0.25 + 0.5).astype(int)
    ix = np.floor((occ.lon.to_numpy() + 40.375) / 0.25 + 0.5).astype(int)
    cells = np.unique(np.c_[iy, ix], axis=0)
    nd = (dt.date(2025, 12, 31) - DAY0).days + 1
    data = np.full((len(cells), nd, 3), np.nan, np.float32)   # P, T, TN
    lat = lon = None
    for vi, var in enumerate(["rr", "tg", "tn"]):
        for ch in CHUNKS:
            url = f"{EOBS}{var}_ens_mean_0.25deg_reg_{ch}_{VERSION}.nc"
            try:
                p = _download(url, work)
            except Exception as e:  # noqa: BLE001
                print(f"::warning title=E-OBS {var} {ch}::{e}"[:400])
                continue
            with netCDF4.Dataset(p) as ds:
                la, lo = ds["latitude"][:], ds["longitude"][:]
                if lat is None:
                    lat, lon = np.asarray(la), np.asarray(lo)
                    assert abs(lat[0] - 25.375) < 1e-3 and abs(lon[0] + 40.375) < 1e-3, (lat[0], lon[0])
                t = ds["time"]
                dates = netCDF4.num2date(t[:], t.units, only_use_cftime_datetimes=False)
                di = np.array([(dt.date(d.year, d.month, d.day) - DAY0).days for d in dates])
                v = ds[var]
                ok = np.nonzero((di >= 0) & (di < nd))[0]
                yy = np.clip(cells[:, 0], 0, len(lat) - 1)
                xx = np.clip(cells[:, 1], 0, len(lon) - 1)
                for a in range(0, len(ok), 120):
                    sl = ok[a:a + 120]
                    blk = np.ma.filled(v[sl[0]:sl[-1] + 1, :, :].astype(np.float32), np.nan)
                    data[:, di[sl], vi] = blk[:, yy, xx].T
            p.unlink(missing_ok=True)
            print(f"::notice title=E-OBS {var} {ch}::ok")
    clat = 25.375 + 0.25 * cells[:, 0]
    clon = -40.375 + 0.25 * cells[:, 1]
    # altitude des mailles (fichier E-OBS si disponible)
    elev = np.full(len(cells), np.nan)
    try:
        p = _download(f"{EOBS}elev_ens_0.25deg_reg_{VERSION}.nc", work)
        with netCDF4.Dataset(p) as ds:
            e = np.ma.filled(ds["elevation"][:].astype(float), np.nan)
            elev = e[np.clip(cells[:, 0], 0, e.shape[0] - 1), np.clip(cells[:, 1], 0, e.shape[1] - 1)]
    except Exception as ex:  # noqa: BLE001
        print(f"::warning title=E-OBS altitude::{ex}"[:300])
    doy = np.array([(DAY0 + dt.timedelta(days=k)).timetuple().tm_yday for k in range(nd)])
    etp = oudin(data[:, :, 1], clat, doy).astype(np.float32)
    # int16 : P ×10, T ×100, ETP ×100
    q = np.stack([data[:, :, 0] * 10, data[:, :, 1] * 100, data[:, :, 2] * 100, etp * 100], -1)
    q = np.where(np.isfinite(q), np.clip(np.round(q), -32000, 32000), -32768).astype(np.int16)
    np.savez_compressed(out, iy=cells[:, 0], ix=cells[:, 1], lat=clat, lon=clon, elev=elev, day0=str(DAY0), q=q)
    print(f"::notice title=E-OBS::{len(cells)} mailles, {nd} jours, couverture {np.isfinite(data[:, :, 1]).mean():.2f}")


def dem(occ_csv: str, out_csv: str):
    """Altitude Copernicus DEM des observations (colonne elev)."""
    import pandas as pd
    from .sample import dem_points
    occ = pd.read_csv(occ_csv)
    occ["elev"] = np.nan
    m = (occ.species != "_effort").to_numpy()   # traceurs : altitude inutile
    occ.loc[m, "elev"] = dem_points(occ.lat.to_numpy()[m], occ.lon.to_numpy()[m])
    occ.to_csv(out_csv, index=False)
    print(f"::notice title=DEM::{np.isfinite(occ.elev[m]).mean():.2f} des observations")


# ----------------------------------------------------------------------------- API de téléchargement GBIF
def gbif_download(countries: str, out: str):
    """Téléchargement GBIF complet (compte requis : GBIF_USER, GBIF_PWD, GBIF_EMAIL), sans limite
    de débit ; plafonné ensuite comme les autres pays (CAP par taxon, pays et année)."""
    import io
    import os
    import time
    import zipfile

    import pandas as pd
    user, pwd, mail = (os.environ[k].strip() for k in ("GBIF_USER", "GBIF_PWD", "GBIF_EMAIL"))
    login = user
    # l'identifiant peut être l'e-mail : le créateur du téléchargement doit être le nom d'utilisateur
    lg = requests.get("https://api.gbif.org/v1/user/login", auth=(user, pwd), headers=UA, timeout=60)
    if lg.ok:
        user = lg.json().get("userName", user)
    names = {**TAXA, **EFFORT}
    keys = {n: taxon_key(n) for v in names.values() for n in v}
    pred = {"type": "and", "predicates": [
        {"type": "in", "key": "COUNTRY", "values": countries.split(",")},
        {"type": "in", "key": "TAXON_KEY", "values": [str(k) for k in keys.values()]},
        {"type": "greaterThanOrEquals", "key": "YEAR", "value": str(min(YEARS))},
        {"type": "equals", "key": "HAS_COORDINATE", "value": "true"},
        {"type": "equals", "key": "HAS_GEOSPATIAL_ISSUE", "value": "false"},
        {"type": "equals", "key": "OCCURRENCE_STATUS", "value": "PRESENT"}]}
    r = requests.post("https://api.gbif.org/v1/occurrence/download/request", auth=(login, pwd), headers=UA,
                      json={"creator": user, "notificationAddresses": [mail], "sendNotification": False,
                            "format": "SIMPLE_CSV", "predicate": pred}, timeout=120)
    if not r.ok:
        raise RuntimeError(f"GBIF a refusé la demande : HTTP {r.status_code} {r.text[:500]!r} "
                           f"(identifiant de {len(user)} caractères, '@' {'présent' if '@' in user else 'absent'})")
    key = r.text.strip()
    print(f"::notice title=GBIF téléchargement::{key}")
    while True:
        s = requests.get(f"https://api.gbif.org/v1/occurrence/download/{key}", headers=UA, timeout=60).json()
        if s["status"] in ("SUCCEEDED", "FAILED", "KILLED", "CANCELLED"):
            break
        time.sleep(60)
    if s["status"] != "SUCCEEDED":
        raise RuntimeError(f"GBIF {key} : {s['status']}")
    print(f"::notice title=GBIF {key}::{s.get('totalRecords')} enregistrements, DOI {s.get('doi')}")
    z = requests.get(s["downloadLink"], headers=UA, timeout=1800).content
    by_name = {n: sid for sid, v in names.items() for n in v}
    rows = []
    with zipfile.ZipFile(io.BytesIO(z)) as zf:
        with zf.open(zf.namelist()[0]) as fh:
            for ch in pd.read_csv(fh, sep="\t", chunksize=500_000, quoting=3, low_memory=False, on_bad_lines="skip",
                                  usecols=["gbifID", "datasetKey", "species", "genus", "countryCode",
                                           "decimalLatitude", "decimalLongitude", "coordinateUncertaintyInMeters",
                                           "eventDate", "basisOfRecord", "year"]):
                sp = ch["species"].map(by_name).fillna(ch["genus"].map(by_name))
                ch = ch.assign(sid=sp, taxon=ch["species"].where(ch["species"].isin(by_name), ch["genus"]))
                ch = ch[ch.sid.notna() & ch.eventDate.astype(str).str.match(r"^\d{4}-\d\d-\d\d")]
                rows.append(ch)
    df = pd.concat(rows)
    df = df[df.year.between(min(YEARS), max(YEARS))]
    # même plafond que l'API de recherche : CAP par taxon, pays et année
    df = df.sample(frac=1, random_state=0)
    df = df[df.groupby(["taxon", "countryCode", "year"]).cumcount() < CAP]
    out_df = pd.DataFrame({"species": df.sid, "taxon": df.taxon, "gbif_id": df.gbifID,
                           "date": df.eventDate.astype(str).str[:10], "lat": df.decimalLatitude.round(5),
                           "lon": df.decimalLongitude.round(5), "uncert_m": df.coordinateUncertaintyInMeters,
                           "dataset": df.datasetKey, "basis": df.basisOfRecord, "country": df.countryCode})
    out_df.to_csv(out, index=False)
    print(f"::notice title=GBIF {countries}::{len(out_df)} observations ({out_df.species.value_counts().to_dict()})"[:900])


if __name__ == "__main__":
    import sys
    import traceback
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd")
    ap.add_argument("args", nargs="*")
    ap.add_argument("--work", type=Path, default=Path("work"))
    a = ap.parse_args()
    try:
        if a.cmd == "gbif":
            gbif_country(*a.args)
        elif a.cmd == "gbif-download":
            gbif_download(*a.args)
        elif a.cmd == "eobs":
            eobs(a.args[0], a.args[1], a.work)
        elif a.cmd == "dem":
            dem(*a.args)
    except Exception as e:  # noqa: BLE001
        print(f"::error title=Europe {a.cmd}::{type(e).__name__}: " + " | ".join(traceback.format_exc().splitlines()[-6:])[:1700])
        sys.exit(1)
