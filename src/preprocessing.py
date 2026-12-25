"""Shared dataset checks and transformations."""
from pathlib import Path
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
CSV = ROOT / "crop_yield.csv"
MODEL = ROOT / "models/best.joblib"
CAT = ["Area", "Item"]
NUM = ["Year", "average_rain_fall_mm_per_year", "pesticides_tonnes", "avg_temp"]
FEATURES = CAT + NUM
TARGET = "hg/ha_yield"
KEY = CAT + ["Year"]
LABELS = ["Area", "Crop", "Year", "Rainfall", "Pesticides", "Temperature"]


def dataset(path=CSV):
    columns = FEATURES + [TARGET]
    required = "Required crop_yield.csv columns: " + ", ".join(columns)
    if not path.exists():
        raise ValueError(f"Missing {path}. {required}")
    try:
        raw = pd.read_csv(path)
    except pd.errors.EmptyDataError as exc:
        raise ValueError(required) from exc
    if not set(columns).issubset(raw):
        raise ValueError(required)
    data = raw[columns].copy()
    for name in CAT:
        data[name] = data[name].astype("string").str.strip().replace("", pd.NA)
    for name in NUM + [TARGET]:
        data[name] = pd.to_numeric(data[name], errors="coerce")
    data = data.replace([np.inf, -np.inf], np.nan)
    audit = dict(records=len(raw), types=raw[columns].dtypes.astype(str).to_dict(),
                 missing_or_invalid=data.isna().sum().to_dict(),
                 duplicates=int(data.duplicated().sum()))
    # Keep complete observations only. No statistics are learned from test data.
    data = data.dropna().drop_duplicates()
    if data[TARGET].nunique() < 2 or (data[TARGET] < 0).any():
        raise ValueError("Need varied, nonnegative numeric hg/ha_yield values.")
    if ((data.Year % 1 != 0) | ~data.Year.between(1, 9999)).any() or (data[NUM[1:3]] < 0).any().any() or not data.avg_temp.between(-100, 100).all():
        raise ValueError("Check years, nonnegative rainfall and pesticides, and Celsius temperatures.")
    if data.groupby(KEY)[TARGET].nunique().max() > 1:
        raise ValueError("Conflicting yields for the same area, crop and year.")
    # Average environmental readings within one harvest to avoid repeated labels.
    harvests = data.groupby(KEY, as_index=False).mean()
    if len(harvests) < 6:
        raise ValueError("Need at least six distinct harvests for evaluation.")
    audit["harvests"] = len(harvests)
    return harvests, audit


def split_data(data):
    """Use the same rows for training and the dashboard range checks."""
    from sklearn.model_selection import train_test_split
    counts = data.Item.value_counts()
    stratify = data.Item if counts.min() >= 2 and len(counts) <= np.ceil(len(data)*.2) else None
    train, test = train_test_split(data, test_size=.2, random_state=42, stratify=stratify)
    return train, test, stratify


def transformer():
    from sklearn.compose import ColumnTransformer
    from sklearn.preprocessing import OneHotEncoder, StandardScaler
    return ColumnTransformer([
        ("category", OneHotEncoder(handle_unknown="ignore"), CAT),
        ("numeric", StandardScaler(), NUM),
    ])


EXPANDED = ROOT / "harvests.csv"
EXTRA_MODEL = ROOT / "models/verified.joblib"
EXTRA_NAME = "Random Forest · FAOSTAT POWER"


def validate_verified(frame):
    if (frame.empty or frame.duplicated(KEY).any() or frame.isna().any().any()
            or frame.duplicated(["iso3","crop_code","Year"]).any()
            or not np.isfinite(frame[NUM+[TARGET]]).all().all()
            or (frame[NUM[1:3]+[TARGET]] < 0).any().any()
            or not frame.avg_temp.between(-100,100).all()
            or not frame.Year.between(1990,2023).all() or (frame.Year%1!=0).any()
            or not frame.synthetic.eq(False).all() or not frame.yield_flag.eq("A").all()
            or not frame.pesticide_flag.isin(["A","X"]).all()
            or not frame.country.eq(frame.Area).all() or not frame.geography_level.eq("country").all()
            or not frame.data_source.eq("FAOSTAT QCL").all()):
        raise ValueError("Invalid FAOSTAT records. Rebuild with python -m src.expand.")


def expanded_data():
    import json, hashlib
    report = json.loads((ROOT/"reports/validation.json").read_bytes())
    # Git can convert Windows CRLF to LF on a Linux checkout.
    raw = EXPANDED.read_bytes()
    expected = report["dataset_sha256"]
    if hashlib.sha256(raw).hexdigest() != expected:
        lf = raw.replace(b"\r\n", b"\n")
        if expected not in (hashlib.sha256(lf).hexdigest(),
                            hashlib.sha256(lf.replace(b"\n", b"\r\n")).hexdigest()):
            raise ValueError("Dataset checksum mismatch. Rebuild the verified dataset.")
    frame = pd.read_csv(EXPANDED)
    validate_verified(frame)
    return frame, {"records":len(frame), "synthetic":0, "real":len(frame), "sha256":report["dataset_sha256"]}
