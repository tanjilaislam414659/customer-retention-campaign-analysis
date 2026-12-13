"""Train and evaluate the 90-day repeat-purchase models on chronological splits."""

from pathlib import Path
from tempfile import TemporaryDirectory

import joblib
import pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, brier_score_loss, roc_auc_score
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler


ROOT = Path(__file__).resolve().parents[1]
SNAPSHOTS = ROOT / "data/processed/customer_snapshots.csv"
ARTIFACT = ROOT / "models/repeat_purchase.joblib"
REPORT = ROOT / "reports/repeat_purchase_evaluation.md"
TARGET = "repeat_purchase_90d"
FEATURES = [
    "recency_days",
    "orders_30d",
    "orders_180d",
    "gross_spend_180d",
    "average_order_value_180d",
]
SPLIT_COUNTS = {"train": 12_328, "validation": 2_659, "test": 2_772}
SPLIT_DATES = {
    "train": ["2010-06-01", "2010-09-01", "2010-12-01", "2011-03-01"],
    "validation": ["2011-06-01"],
    "test": ["2011-09-01"],
}
SEED = 42
BASELINE = "Recency baseline"


def load_splits():
    columns = ["split", "prediction_date", *FEATURES, TARGET]
    snapshots = pd.read_csv(SNAPSHOTS, usecols=columns, dtype={"prediction_date": "string"})
    counts = snapshots["split"].value_counts(dropna=False).to_dict()
    if counts != SPLIT_COUNTS:
        raise ValueError(f"Expected split counts {SPLIT_COUNTS}, found {counts}")
    splits = {name: snapshots.loc[snapshots["split"].eq(name)] for name in SPLIT_COUNTS}
    for name, rows in splits.items():
        dates = sorted(rows["prediction_date"].dropna().unique())
        if dates != SPLIT_DATES[name] or rows["prediction_date"].isna().any():
            raise ValueError(f"Unexpected prediction dates in {name}: {dates}")
    return splits


def logistic_model():
    return make_pipeline(StandardScaler(), LogisticRegression(max_iter=1000, random_state=SEED))


def evaluate(model, features, rows):
    label = rows[TARGET]
    probabilities = model.predict_proba(rows[features])[:, 1]
    return {
        "Average precision": average_precision_score(label, probabilities),
        "ROC AUC": roc_auc_score(label, probabilities),
        "Brier score": brier_score_loss(label, probabilities),
    }


def save_and_verify(name, model, features, sample):
    bundle = {"model_name": name, "model": model, "feature_names": features}
    expected = model.predict_proba(sample[features])
    ARTIFACT.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=ARTIFACT.parent) as temp_dir:
        pending = Path(temp_dir) / ARTIFACT.name
        joblib.dump(bundle, pending)
        pending.replace(ARTIFACT)
    saved = joblib.load(ARTIFACT)
    actual = saved["model"].predict_proba(sample[saved["feature_names"]])
    if saved["feature_names"] != features or not (actual == expected).all():
        raise RuntimeError("The reloaded artifact did not reproduce the selected model's predictions")


def metrics_table(metrics):
    lines = [
        "| Model | Average precision | ROC AUC | Brier score |",
        "| --- | ---: | ---: | ---: |",
    ]
    for name, scores in metrics.items():
        values = " | ".join(f"{score:.4f}" for score in scores.values())
        lines.append(f"| {name} | {values} |")
    return "\n".join(lines)


def cohort_table(splits):
    lines = [
        "| Split | Prediction date | Rows | Repeat purchases | Positive rate (no-skill AP) |",
        "| --- | --- | ---: | ---: | ---: |",
    ]
    for name, rows in splits.items():
        for date, cohort in rows.groupby("prediction_date"):
            labels = cohort[TARGET]
            lines.append(f"| {name} | {date} | {len(labels):,} | {labels.sum():,} | {labels.mean():.2%} |")
    return "\n".join(lines)


def main():
    splits = load_splits()
    training = splits["train"]
    validation = splits["validation"]

    # Keep the simplest candidate first so max() preserves that order on an exact tie.
    candidates = {
        BASELINE: (logistic_model(), ["recency_days"]),
        "Five-feature logistic regression": (logistic_model(), FEATURES),
        "Histogram gradient boosting": (
            HistGradientBoostingClassifier(early_stopping=False, random_state=SEED), FEATURES
        ),
    }
    validation_metrics = {}
    for name, (model, features) in candidates.items():
        model.fit(training[features], training[TARGET])
        validation_metrics[name] = evaluate(model, features, validation)
    selected = max(validation_metrics, key=lambda name: validation_metrics[name]["Average precision"])

    test = splits["test"]
    test_metrics = {}
    for name in dict.fromkeys((BASELINE, selected)):
        model, features = candidates[name]
        test_metrics[name] = evaluate(model, features, test)

    model, features = candidates[selected]
    sample = validation.sample(n=16, random_state=SEED)
    save_and_verify(selected, model, features, sample)

    if selected == BASELINE:
        comparison = "Validation selected the recency baseline, so it is the only model in the test table."
    else:
        delta = {metric: score - test_metrics[BASELINE][metric] for metric, score in test_metrics[selected].items()}
        comparison = (
            f"On the September test cohort, the selected model changed average precision by {delta['Average precision']:+.4f}, "
            f"ROC AUC by {delta['ROC AUC']:+.4f}, and Brier score by {delta['Brier score']:+.4f} relative to recency."
        )

    report = "\n\n".join([
        "# 90-day repeat-purchase evaluation",
        "All candidates were fitted on 12,328 training rows across four dates. The two logistic models learned scaling "
        "inside their pipelines. Histogram gradient boosting used a fixed seed and disabled internal early stopping.",
        "## Cohort purchase rates",
        cohort_table(splits),
        "The positive-label rate is the no-skill average precision (AP) reference for each cohort. "
        "[Scikit-learn precision and recall metrics](https://scikit-learn.org/stable/modules/model_evaluation.html#precision-recall-f-measure-metrics)",
        "## Validation on June 2011",
        metrics_table(validation_metrics),
        f"**{selected}** was selected using the highest validation AP at full precision. "
        "Exact ties favor recency, then five-feature logistic regression, then histogram gradient boosting.",
        "## Held-out test on September 2011",
        metrics_table(test_metrics),
        comparison + " Higher AP and ROC AUC are better. Lower Brier score is better.",
        f"The June positive rate was {validation[TARGET].mean():.2%} and the September rate was {test[TARGET].mean():.2%}. "
        "The higher September purchase rate raises its no-skill AP reference. Compare models against recency "
        "and the no-skill reference within each cohort when interpreting AP.",
        "## Saved model",
        f"`{ARTIFACT.relative_to(ROOT).as_posix()}` contains the trained model and feature list. "
        f"The reloaded artifact exactly reproduced probabilities on {len(sample)} validation rows.",
    ]) + "\n"
    REPORT.parent.mkdir(parents=True, exist_ok=True)
    REPORT.write_text(report, encoding="utf-8")
    print(report)
    print(f"Report written to {REPORT.relative_to(ROOT).as_posix()}")


if __name__ == "__main__":
    main()
