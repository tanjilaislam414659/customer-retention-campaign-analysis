"""Build customer purchase features and 90-day repeat-purchase labels."""

from pathlib import Path
from tempfile import TemporaryDirectory

import pandas as pd

from transactions import ROOT, WORKBOOK, check_transactions, load_transaction_sheets


OUTPUT = ROOT / "data/processed/customer_snapshots.csv"
FEATURE_WINDOW = pd.Timedelta(days=180)
RECENT_ORDER_WINDOW = pd.Timedelta(days=30)
LABEL_WINDOW = pd.Timedelta(days=90)
VALIDATION_DATE = pd.Timestamp("2011-06-01")
TEST_DATE = pd.Timestamp("2011-09-01")
SCHEDULE = {
    pd.Timestamp("2010-06-01"): "train",
    pd.Timestamp("2010-09-01"): "train",
    pd.Timestamp("2010-12-01"): "train",
    pd.Timestamp("2011-03-01"): "train",
    VALIDATION_DATE: "validation",
    TEST_DATE: "test",
}
OUTPUT_COLUMNS = [
    "customer_id",
    "prediction_date",
    "split",
    "recency_days",
    "orders_30d",
    "orders_180d",
    "gross_spend_180d",
    "average_order_value_180d",
    "repeat_purchase_90d",
]


def verify_windows(source_start, source_end):
    if pd.isna(source_start) or pd.isna(source_end):
        raise ValueError("The workbook has no valid transaction dates")

    next_split_date = {"train": VALIDATION_DATE, "validation": TEST_DATE}
    for prediction_date, split in SCHEDULE.items():
        feature_start = prediction_date - FEATURE_WINDOW
        label_end = prediction_date + LABEL_WINDOW
        if source_start > feature_start or source_end < label_end:
            raise ValueError(f"Workbook does not cover both full windows for {prediction_date:%Y-%m-%d}")
        if split in next_split_date and label_end > next_split_date[split]:
            raise ValueError(f"The {split} label window for {prediction_date:%Y-%m-%d} crosses the next split")


def build_snapshot(purchases, prediction_date, split):
    timestamps = purchases["transaction_at"]
    history = purchases.loc[
        timestamps.ge(prediction_date - FEATURE_WINDOW) & timestamps.lt(prediction_date)
    ]
    snapshot = history.groupby("customer_id").agg(
        last_purchase=("transaction_at", "max"),
        orders_180d=("invoice_id", "nunique"),
        gross_spend_180d=("line_spend", "sum"),
    )
    last_purchase_day = snapshot.pop("last_purchase").dt.normalize()
    snapshot["recency_days"] = (prediction_date - last_purchase_day).dt.days
    recent = history.loc[history["transaction_at"].ge(prediction_date - RECENT_ORDER_WINDOW)]
    recent_orders = recent.groupby("customer_id")["invoice_id"].nunique()
    snapshot["orders_30d"] = recent_orders.reindex(snapshot.index, fill_value=0)
    snapshot["average_order_value_180d"] = snapshot["gross_spend_180d"] / snapshot["orders_180d"]

    future_customers = purchases.loc[
        timestamps.ge(prediction_date) & timestamps.lt(prediction_date + LABEL_WINDOW), "customer_id"
    ]
    snapshot["repeat_purchase_90d"] = snapshot.index.isin(future_customers).astype("int8")
    snapshot["prediction_date"] = prediction_date
    snapshot["split"] = split
    return snapshot.reset_index()[OUTPUT_COLUMNS]


def main():
    rows = pd.concat(load_transaction_sheets(ROOT / WORKBOOK).values(), ignore_index=True)
    transactions, _, eligible = check_transactions(rows)
    source_start = transactions["transaction_at"].min()
    source_end = transactions["transaction_at"].max()
    verify_windows(source_start, source_end)

    purchases = transactions.loc[eligible].copy()
    purchases["line_spend"] = purchases["quantity"] * purchases["unit_price"]
    snapshots = pd.concat(
        [build_snapshot(purchases, prediction_date, split) for prediction_date, split in SCHEDULE.items()],
        ignore_index=True,
    )
    if snapshots.duplicated(["customer_id", "prediction_date"]).any():
        raise ValueError("Duplicate customer and prediction date pair in snapshots")

    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=OUTPUT.parent) as temp_dir:
        temporary_csv = Path(temp_dir) / OUTPUT.name
        snapshots.to_csv(temporary_csv, index=False, date_format="%Y-%m-%d")
        temporary_csv.replace(OUTPUT)

    summary = snapshots.groupby(["prediction_date", "split"], as_index=False).agg(
        customers=("customer_id", "size"),
        positive_labels=("repeat_purchase_90d", "sum"),
        repeat_purchase_rate=("repeat_purchase_90d", "mean"),
    )
    print(summary.to_string(index=False, formatters={"repeat_purchase_rate": "{:.2%}".format}))
    print(f"\nWorkbook coverage verified for all windows from {source_start} to {source_end}.")
    print("Training labels close by validation, and validation labels close by test.")
    print(f"Wrote {len(snapshots):,} unique customer and prediction date pairs to {OUTPUT.relative_to(ROOT).as_posix()}")


if __name__ == "__main__":
    main()
