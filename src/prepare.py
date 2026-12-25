"""Verify matching country/year measurements before consolidating harvests."""
from .preprocessing import ROOT, KEY, FEATURES, TARGET, NUM, dataset
import pandas as pd


def build():
    source = ROOT / "yield_df.csv"
    raw = pd.read_csv(source)[FEATURES + [TARGET]]
    for file, col in [("yield", TARGET), ("temp", NUM[3]), ("rainfall", NUM[1]), ("pesticides", NUM[2])]:
        other = pd.read_csv(ROOT / (file + ".csv")).rename(columns={
            " Area":"Area", "country":"Area", "year":"Year", "Value":col})
        if file == "yield":
            other = other[(other.Element == "Yield") & (other.Unit == "hg/ha")]
        if file == "pesticides":
            other = other[(other.Item == "Pesticides (total)") & (other.Unit == "tonnes of active ingredients")]
        keys = (KEY if file == "yield" else ["Area", "Year"]) + [col]
        other[col] = pd.to_numeric(other[col], errors="coerce")
        matched = raw.dropna().merge(other[keys].dropna().drop_duplicates(), on=keys, validate="m:1")
        if len(matched) != len(raw.dropna()):
            raise ValueError(f"Unmatched measurements in {file}.csv")
    clean, audit = dataset(source)
    print(audit, "India", (clean.Area=="India").sum())
    clean.to_csv(ROOT/"harvests_clean.csv", index=False)


if __name__ == "__main__":
    build()
