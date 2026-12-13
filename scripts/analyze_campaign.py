"""Estimate two-week campaign effects in the randomized Hillstrom experiment."""

from hashlib import file_digest
from math import isclose, isfinite
from pathlib import Path

import pandas as pd
from statsmodels.regression.linear_model import OLS
from statsmodels.stats.multitest import multipletests
from statsmodels.stats.proportion import confint_proportions_2indep, proportions_ztest


ROOT = Path(__file__).resolve().parents[1]
DATASET = Path("data/raw/hillstrom.csv")
REPORT = ROOT / "reports/campaign_experiment.md"
ARM_SUMMARY_CSV = REPORT.with_name("campaign_arm_summary.csv")
COMPARISONS_CSV = REPORT.with_name("campaign_treatment_comparisons.csv")
SOURCE_URL = (
    "http://www.minethatdata.com/"
    "Kevin_Hillstrom_MineThatData_E-MailAnalytics_DataMiningChallenge_2008.03.20.csv"
)
CHALLENGE_URL = "https://blog.minethatdata.com/2008/03/minethatdata-e-mail-analytics-and-data.html"
CONTROL = "No E-Mail"
CAMPAIGNS = ("Mens E-Mail", "Womens E-Mail")
ARMS = (CONTROL, *CAMPAIGNS)
ALPHA = 0.05


def load_experiment(path):
    data = pd.read_csv(path, usecols=["segment", "conversion", "spend"])
    missing = data.isna().sum()
    if len(data) != 64_000 or missing.any():
        raise ValueError(f"Expected 64,000 complete records. Found {len(data):,} rows and missing counts {missing.to_dict()}")
    if set(data["segment"]) != set(ARMS):
        raise ValueError(f"Unexpected assignment arms: {data['segment'].unique().tolist()}")
    data["conversion"] = pd.to_numeric(data["conversion"], errors="raise")
    data["spend"] = pd.to_numeric(data["spend"], errors="raise")
    if not data["conversion"].isin([0, 1]).all() or not data["spend"].map(isfinite).all():
        raise ValueError("Expected binary conversion and finite numeric spending")
    return data


def compare_conversion(summary):
    control_count = int(summary.at[CONTROL, "purchases"])
    control_size = int(summary.at[CONTROL, "customers"])
    estimates = {}
    for arm in CAMPAIGNS:
        purchases = int(summary.at[arm, "purchases"])
        customers = int(summary.at[arm, "customers"])
        lower, upper = confint_proportions_2indep(
            purchases, customers, control_count, control_size, method="newcomb", compare="diff", alpha=ALPHA
        )
        _, p_value = proportions_ztest((purchases, control_count), (customers, control_size), alternative="two-sided")
        estimates[arm] = {
            "lift": purchases / customers - control_count / control_size,
            "lower": lower,
            "upper": upper,
            "p_value": p_value,
        }
    _, adjusted, _, _ = multipletests([item["p_value"] for item in estimates.values()], alpha=ALPHA, method="holm")
    for estimate, adjusted_p in zip(estimates.values(), adjusted):
        estimate["adjusted_p"] = adjusted_p
    return estimates


def compare_spending(data, arm):
    comparison = data.loc[data["segment"].isin([arm, CONTROL])]
    design = pd.DataFrame({"intercept": 1.0, "assigned_email": comparison["segment"].eq(arm).astype(float)})
    fit = OLS(comparison["spend"], design, missing="raise").fit(cov_type="HC3", use_t=False)
    lower, upper = fit.conf_int(alpha=ALPHA).loc["assigned_email"]
    return fit.params["assigned_email"], lower, upper


def arm_table(summary):
    lines = [
        "| Assignment | Customers | Purchases | Conversion rate | Mean spend per customer (USD) |",
        "| --- | ---: | ---: | ---: | ---: |",
    ]
    for arm, row in summary.iterrows():
        lines.append(
            f"| {arm} | {row['customers']:,.0f} | {row['purchases']:,.0f} | "
            f"{row['conversion_rate']:.3%} | {row['mean_spend']:.4f} |"
        )
    return "\n".join(lines)


def conversion_table(estimates):
    lines = [
        "| Campaign vs. No E-Mail | Lift (pp) | 95% Newcombe CI (pp, unadjusted) | Two-sided p | Holm-adjusted p |",
        "| --- | ---: | ---: | ---: | ---: |",
    ]
    for arm, row in estimates.items():
        lines.append(
            f"| {arm} | {100 * row['lift']:+.3f} | [{100 * row['lower']:+.3f}, {100 * row['upper']:+.3f}] | "
            f"{row['p_value']:.4g} | {row['adjusted_p']:.4g} |"
        )
    return "\n".join(lines)


def spending_table(estimates):
    lines = [
        "| Campaign vs. No E-Mail | Difference (USD per customer) | 95% HC3 CI (USD, unadjusted) |",
        "| --- | ---: | ---: |",
    ]
    for arm, (difference, lower, upper) in estimates.items():
        lines.append(f"| {arm} | {difference:+.4f} | [{lower:+.4f}, {upper:+.4f}] |")
    return "\n".join(lines)


def export_aggregates(summary, conversion, spending):
    arms = summary.rename_axis("assignment_arm").reset_index().rename(columns={
        "customers": "customer_count",
        "purchases": "purchase_count",
        "mean_spend": "mean_spend_usd_per_customer",
    })
    comparisons = []
    for arm, estimate in conversion.items():
        spend_difference, spend_lower, spend_upper = spending[arm]
        comparisons.append({
            "treatment_arm": arm,
            "control_arm": CONTROL,
            "conversion_lift_pp": 100 * estimate["lift"],
            "conversion_ci95_lower_pp_unadjusted": 100 * estimate["lower"],
            "conversion_ci95_upper_pp_unadjusted": 100 * estimate["upper"],
            "conversion_p_value_two_sided": estimate["p_value"],
            "conversion_p_value_holm": estimate["adjusted_p"],
            "spend_difference_usd_per_customer": spend_difference,
            "spend_ci95_lower_usd_per_customer_unadjusted": spend_lower,
            "spend_ci95_upper_usd_per_customer_unadjusted": spend_upper,
        })
    arms.to_csv(ARM_SUMMARY_CSV, index=False, encoding="utf-8", decimal=".")
    pd.DataFrame(comparisons).to_csv(COMPARISONS_CSV, index=False, encoding="utf-8", decimal=".")


def main():
    path = ROOT / DATASET
    data = load_experiment(path)
    with path.open("rb") as source:
        sha256 = file_digest(source, "sha256").hexdigest()

    summary = data.groupby("segment").agg(
        customers=("conversion", "size"),
        purchases=("conversion", "sum"),
        conversion_rate=("conversion", "mean"),
        mean_spend=("spend", "mean"),
    ).reindex(ARMS)
    conversion = compare_conversion(summary)
    spending = {arm: compare_spending(data, arm) for arm in CAMPAIGNS}
    if summary["customers"].sum() != 64_000:
        raise ValueError("Assignment arm counts do not sum to 64,000")
    for arm in CAMPAIGNS:
        conversion_difference = summary.at[arm, "conversion_rate"] - summary.at[CONTROL, "conversion_rate"]
        spending_difference = summary.at[arm, "mean_spend"] - summary.at[CONTROL, "mean_spend"]
        if not isclose(conversion[arm]["lift"], conversion_difference, abs_tol=1e-12):
            raise ValueError(f"Conversion lift does not match the arm-rate difference for {arm}")
        if not isclose(spending[arm][0], spending_difference, abs_tol=1e-12):
            raise ValueError(f"OLS spending effect does not match the arm-mean difference for {arm}")

    conclusions = []
    for arm, row in conversion.items():
        evidence = (
            "showed evidence of a conversion effect"
            if row["adjusted_p"] < ALPHA
            else "showed insufficient evidence of a conversion effect at the 5% threshold"
        )
        conclusions.append(
            f"{arm} {evidence} versus No E-Mail "
            f"(lift {100 * row['lift']:+.3f} percentage points, adjusted p = {row['adjusted_p']:.4g})."
        )

    report = "\n\n".join([
        "# Hillstrom randomized email experiment",
        "Customers were analyzed as assigned in the Mens E-Mail, Womens E-Mail, and No E-Mail arms. "
        "The outcomes cover the two weeks after the campaign. [Original MineThatData challenge](" + CHALLENGE_URL + ")",
        "## Dataset verification",
        f"- Raw file `{DATASET.as_posix()}` from the [download URL]({SOURCE_URL})\n"
        f"- SHA-256 `{sha256}`\n"
        "- 64,000 records across three arms, binary conversion, finite numeric spending, and zero missing assignments or outcomes.",
        "## Assignment arm outcomes",
        arm_table(summary),
        "## Two-week purchase conversion",
        "Purchase conversion is the primary outcome. Lift is the conversion-rate difference in percentage points. "
        "The two-sided two-proportion z-tests use "
        "Holm correction across both conversion comparisons. Newcombe intervals are unadjusted.",
        conversion_table(conversion),
        " ".join(conclusions),
        "## Exploratory two-week spending",
        f"Mean spending uses all assigned customers, including {data['spend'].eq(0).sum():,} with zero spend. "
        "Each estimate comes from OLS with HC3 robust standard errors and an unadjusted 95% normal-based confidence interval.",
        spending_table(spending),
        "Spending lift estimates incremental revenue per assigned customer over two weeks. Estimating profit or ROI also requires margins and incremental costs.",
        "The arm counts sum to 64,000. The estimated effects match the differences between the corresponding arm rates and means.",
    ]) + "\n"
    REPORT.parent.mkdir(parents=True, exist_ok=True)
    REPORT.write_text(report, encoding="utf-8")
    export_aggregates(summary, conversion, spending)
    print(report)
    print(f"Report written to {REPORT.relative_to(ROOT).as_posix()}")
    print(f"Aggregate CSVs written to {ARM_SUMMARY_CSV.relative_to(ROOT).as_posix()} and {COMPARISONS_CSV.relative_to(ROOT).as_posix()}")


if __name__ == "__main__":
    main()
