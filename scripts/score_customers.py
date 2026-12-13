"""Score one customer snapshot date with the saved repeat-purchase model."""

import argparse
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory

import joblib
import pandas as pd


ROOT = Path(__file__).resolve().parents[1]
MODEL_PATH = ROOT / "models/repeat_purchase.joblib"
PROBABILITY_COLUMN = "repeat_purchase_probability_90d"


def score_customers(input_path, prediction_date):
    artifact = joblib.load(MODEL_PATH)
    model = artifact["model"]
    feature_names = artifact["feature_names"]
    required = ["customer_id", "prediction_date", *feature_names]
    rows = pd.read_csv(input_path, usecols=lambda name: name in required, dtype="string", keep_default_na=False)
    missing_columns = [name for name in required if name not in rows.columns]
    if missing_columns:
        raise ValueError(f"Missing required input columns: {', '.join(missing_columns)}")

    cohort = rows.loc[rows["prediction_date"].str.strip().eq(prediction_date)]
    if cohort.empty:
        raise ValueError(f"No customer rows found for prediction date {prediction_date}")
    customer_ids = cohort["customer_id"].fillna("").str.strip()
    if customer_ids.eq("").any():
        raise ValueError(f"Missing customer IDs for prediction date {prediction_date}")
    duplicates = customer_ids[customer_ids.duplicated()].unique()
    if len(duplicates):
        raise ValueError(f"Duplicate customer IDs for prediction date {prediction_date}: {', '.join(duplicates[:5])}")

    features = cohort[feature_names].apply(pd.to_numeric, errors="coerce")
    invalid = features.isna() | features.isin([float("-inf"), float("inf")])
    invalid_columns = invalid.columns[invalid.any()].tolist()
    if invalid_columns:
        raise ValueError(
            f"Missing or invalid feature values for prediction date {prediction_date} in: {', '.join(invalid_columns)}. "
            "Features must be finite numbers."
        )

    classes = list(model.classes_)
    if 1 not in classes:
        raise ValueError("The saved model does not have a probability column for class 1")
    probabilities = model.predict_proba(features)[:, classes.index(1)]
    return pd.DataFrame({
        "customer_id": customer_ids,
        "prediction_date": prediction_date,
        PROBABILITY_COLUMN: probabilities,
    })


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True, help="Customer feature CSV")
    parser.add_argument("--prediction-date", type=date.fromisoformat, metavar="YYYY-MM-DD", required=True)
    parser.add_argument("--output", type=Path, required=True, help="Destination CSV")
    args = parser.parse_args()
    try:
        if args.output.resolve() in {args.input.resolve(), MODEL_PATH.resolve()}:
            raise ValueError("The output path must differ from the input CSV and saved model paths")
        prediction_date = args.prediction_date.isoformat()
        scores = score_customers(args.input, prediction_date)
        args.output.parent.mkdir(parents=True, exist_ok=True)
        with TemporaryDirectory(dir=args.output.parent) as folder:
            pending = Path(folder) / args.output.name
            scores.to_csv(pending, index=False)
            pending.replace(args.output)
    except (OSError, ValueError) as error:
        parser.error(str(error))
    print(f"Scored {len(scores):,} customers for {prediction_date}. Wrote {args.output.as_posix()}")


if __name__ == "__main__":
    main()
