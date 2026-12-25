"""Create the national panel from official QCL yields and matched covariates."""
import calendar
import hashlib
import json
from zipfile import ZipFile

import numpy as np
import pandas as pd
from .preprocessing import ROOT, KEY, NUM, TARGET, FEATURES, validate_verified
from .download_climate import CACHE, points

ALIASES = {
    "Türkiye":"Turkey", "Netherlands (Kingdom of the)":"Netherlands",
    "United Kingdom of Great Britain and Northern Ireland":"United Kingdom",
    "United States of America":"United States", "Bolivia (Plurinational State of)":"Bolivia",
    "Venezuela, RB":"Venezuela", "Venezuela (Bolivarian Republic of)":"Venezuela",
    "Iran (Islamic Republic of)":"Iran", "Russian Federation":"Russia",
    "Czechia":"Czech Republic", "Republic of Moldova":"Moldova",
    "Republic of Korea":"South Korea", "Syrian Arab Republic":"Syria",
    "Slovak Republic":"Slovakia", "Viet Nam":"Vietnam", "Lao PDR":"Laos",
    "Lao People's Democratic Republic":"Laos", "Guinea Bissau":"Guinea-Bissau",
    "China, mainland":"China", "Côte D'Ivoire":"Cote d'Ivoire", "Côte d'Ivoire":"Cote d'Ivoire",
    "The former Yugoslav Republic of Macedonia":"Macedonia", "North Macedonia":"Macedonia"
}




def climate():
    rows = []
    for code, c in points().items():
        path = CACHE / f"{code}.json"
        if not path.exists():
            continue
        doc = json.loads(path.read_bytes())
        lon, lat = float(c["longitude"]), float(c["latitude"])
        if not np.allclose(doc["geometry"]["coordinates"][:2], [lon, lat], atol=.001):
            raise ValueError(code)
        if [doc["parameters"][k]["units"] for k in ["T2M","PRECTOTCORR"]] != ["C","mm/day"]:
            raise ValueError("Unexpected POWER units")
        params = doc["properties"]["parameter"]
        for year in range(1990, 2024):
            months = [f"{year}{m:02}" for m in range(1,13)]
            days = [calendar.monthrange(year,m)[1] for m in range(1,13)]
            t, r = [np.array([params[k].get(m,np.nan) for m in months]) for k in ("T2M","PRECTOTCORR")]
            if not (np.isfinite([t,r]).all() and (abs(t)<100).all() and (r>=0).all()):
                continue
            rows.append([code,year,lat,lon,np.dot(r,days),np.average(t,weights=days)])
    return pd.DataFrame(rows, columns=["iso3","Year","latitude","longitude",NUM[1],NUM[3]])


def records(file, item):
    parts = []
    with ZipFile(CACHE / file) as z, z.open(next(n for n in z.namelist() if "Normalized" in n)) as f:
        for x in pd.read_csv(f, chunksize=200000, low_memory=False):
            use = x.Year.between(1990,2023) & x.Value.ge(0) & np.isfinite(x.Value)
            if item == "yield":
                use &= (x["Element Code"]==5412) & (x.Unit=="kg/ha") & (x.Flag=="A") & (x["Item Code"]<1700)
            else:
                use &= (x["Element Code"]==5157) & (x.Unit=="t") & (x["Item Code"]==1357) & x.Flag.isin(["A","X"])
            parts.append(x[use])
    return pd.concat(parts,ignore_index=True)


def build():
    codes = json.loads((ROOT/"assets/areas.json").read_bytes())
    y = records("qcl.zip","yield")
    y = y[y.Area!="China"].copy()
    y["Area"] = y.Area.str.strip().replace(ALIASES)
    y["iso3"] = y.Area.map(codes)
    y = y.dropna(subset=["iso3"]).copy()
    y["Item"] = y.Item.str.strip().replace({"Maize (corn)":"Maize","Rice":"Rice, paddy"})
    y[TARGET] = (y.Value * 10).round(6)
    y["country"] = y.Area
    y["geography_level"] = "country"
    y["data_source"] = "FAOSTAT QCL"
    y["climate_source"] = "NASA POWER MERRA-2"
    y["pesticide_source"] = "FAOSTAT RP"
    y["synthetic"] = False
    y = y.rename(columns={"Item Code":"crop_code","Area Code":"area_code","Flag":"yield_flag"})
    keys = ["area_code","Year"]
    p = records("use.zip","use").rename(columns={"Value":NUM[2],"Flag":"pesticide_flag","Area Code":"area_code"})
    report = {"eligible_yields":len(y)}
    joined = y.merge(p[keys+[NUM[2],"pesticide_flag"]],on=keys,validate="m:1")
    report["excluded_no_eligible_pesticides"] = len(y)-len(joined)
    d = joined.merge(climate(),on=["iso3","Year"],validate="m:1")
    report["excluded_no_complete_climate"] = len(joined)-len(d)
    cols = FEATURES+[TARGET,"country","iso3","geography_level","area_code","crop_code","data_source","yield_flag",
                     "climate_source","latitude","longitude","pesticide_source","pesticide_flag","synthetic"]
    d = d[cols].drop_duplicates().sort_values(KEY)
    report["duplicates_removed"] = len(joined)-report["excluded_no_complete_climate"]-len(d)
    validate_verified(d)
    if not (d.iso3=="IND").any():
        raise ValueError("Missing India")
    report.update(records=len(d),india=int((d.iso3=="IND").sum()),other=int((d.iso3!="IND").sum()),
                  countries=d.iso3.nunique(),crops=d.Item.nunique(),years=sorted(d.Year.unique().tolist()),
                  missing=d.isna().sum().to_dict(),sources=d.data_source.value_counts().to_dict(),
                  pesticide_flags=d.pesticide_flag.value_counts().to_dict())
    print(report)
    if set(points()) - {p.stem for p in CACHE.glob("*.json")}:
        raise ValueError("Incomplete climate download")
    report["sha256"] = {p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(CACHE.iterdir()) if p.is_file()}
    tmp = ROOT/"harvests.tmp"
    d.to_csv(tmp,index=False)
    validate_verified(pd.read_csv(tmp))
    report["dataset_sha256"] = hashlib.sha256(tmp.read_bytes()).hexdigest()
    tmp.replace(ROOT/"harvests.csv")
    (ROOT/"reports/validation.json").write_text(json.dumps(report,indent=2))


if __name__ == "__main__":
    build()
