"""Validate one scenario before sending it through the saved pipeline."""
import joblib
import numpy as np
import pandas as pd
from .preprocessing import FEATURES, MODEL, EXTRA_MODEL, ROOT


def load_model(path=MODEL):
    try:
        model = joblib.load(path)
        if path == EXTRA_MODEL:
            import json
            if model.dataset_sha256 != json.loads((ROOT/"reports/validation.json").read_bytes())["dataset_sha256"]:
                raise ValueError("Model is outdated")
        if list(model.feature_names_in_) != FEATURES:
            raise ValueError("Unexpected model inputs")
        return model
    except Exception as exc:
        raise ValueError(f"Cannot load {path.name}. Check the saved pipeline.") from exc


def predict_crops(model, area, items, numbers):
    year, rain, pesticides, temp = numbers
    categories = model[0].named_transformers_["category"].categories_
    if area not in categories[0] or not items or any(item not in categories[1] for item in items):
        raise ValueError("Choose an area and crop seen during training.")
    if not all(isinstance(v, (int, float, np.number)) and not isinstance(v, bool)
               and np.isfinite(v) for v in numbers):
        raise ValueError("Enter finite numeric values.")
    if year % 1 or not 1 <= year <= 9999 or rain < 0 or pesticides < 0 or not -100 <= temp <= 100:
        raise ValueError("Check year, rainfall, pesticide usage and temperature.")
    rows = pd.DataFrame([[area, item, *numbers] for item in items], columns=FEATURES)
    values = model.predict(rows)
    if not np.isfinite(values).all() or (values < 0).any():
        raise ValueError("The model produced an invalid yield. Check your inputs.")
    return dict(zip(items, map(float, values), strict=True))


def predict(model, area, item, year, rain, pesticides, temp):
    value = predict_crops(model, area, [item], [year, rain, pesticides, temp])[item]
    return value, value / 10000
