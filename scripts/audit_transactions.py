"""Summarize the unmodified UCI Online Retail II workbook."""

import pandas as pd

from transactions import ROOT, WORKBOOK, check_transactions, load_transaction_sheets


REPORT = ROOT / "reports/transaction_audit.md"
SOURCE_URL = "https://archive.ics.uci.edu/dataset/502/online%2Bretail%2Bii"


def date_range(dates):
    first, last = dates.min(), dates.max()
    if pd.isna(first):
        return "No valid dates"
    return f"{first.isoformat(sep=' ')} to {last.isoformat(sep=' ')}"


def summarize(rows):
    transactions, exclusions, eligible = check_transactions(rows)
    customers = transactions["customer_id"]
    invoices = transactions["invoice_id"]
    dates = transactions["transaction_at"]
    cancellations = exclusions["Cancellation rows"]

    coverage = {
        "Transaction rows": f"{len(rows):,}",
        "Transaction date range": date_range(dates),
        "Eligible rows": f"{eligible.sum():,}",
        "Excluded rows": f"{(~eligible).sum():,}",
        "Distinct eligible customers": f"{customers[eligible].nunique():,}",
        "Eligible transaction date range": date_range(dates[eligible]),
    }
    quality = {label: f"{count:,}" for label, count in exclusions.sum().items()}
    quality["Distinct cancellation invoice IDs"] = f"{invoices[cancellations].nunique():,}"
    return coverage, quality


def markdown_table(headers, rows):
    lines = ["| " + " | ".join(headers) + " |", "| " + " | ".join(["---"] * len(headers)) + " |"]
    lines.extend("| " + " | ".join(row) + " |" for row in rows)
    return "\n".join(lines)


def metrics_table(metrics_by_sheet):
    labels = metrics_by_sheet["Combined"].keys()
    rows = ([label, *(metrics[label] for metrics in metrics_by_sheet.values())] for label in labels)
    return markdown_table(["Metric", *metrics_by_sheet], rows)


def main():
    sheets = load_transaction_sheets(ROOT / WORKBOOK)
    # Combining rows before counting distinct IDs deduplicates customers across sheets.
    sheets["Combined"] = pd.concat(sheets.values(), ignore_index=True)
    columns = []
    coverage_by_sheet = {}
    quality_by_sheet = {}
    for name, frame in sheets.items():
        columns.append([name, ", ".join(f"`{column}`" for column in frame.columns)])
        coverage_by_sheet[name], quality_by_sheet[name] = summarize(frame)

    report = "\n\n".join([
        "# Transaction audit",
        f"Workbook `{WORKBOOK.as_posix()}`. [UCI Online Retail II (dataset 502)]({SOURCE_URL})",
        "## Row counts and date ranges",
        metrics_table(coverage_by_sheet),
        "Date ranges use valid timestamps. The combined customer count counts each eligible customer once across both sheets.",
        "## Data quality",
        metrics_table(quality_by_sheet),
        "Each count is a count of rows unless labeled distinct. Exclusion counts can overlap because a row can fail multiple checks.",
        "## Eligibility rules",
        "An eligible row has a nonblank customer ID and a nonblank invoice ID after trimming whitespace, "
        "a valid transaction date, and finite positive quantity and price. An invoice ID starting with `C` "
        "in either case indicates a cancellation and excludes the row.",
        "Missing values include empty or whitespace-only cells. Invalid numeric values are populated cells "
        "that cannot be parsed as finite numbers. Nonpositive counts refer to finite values at or below zero.",
        "## Worksheet columns",
        markdown_table(["Worksheet", "Columns in workbook order"], columns),
    ]) + "\n"
    REPORT.parent.mkdir(parents=True, exist_ok=True)
    REPORT.write_text(report, encoding="utf-8")
    print(metrics_table(coverage_by_sheet))
    print(f"\nReport written to {REPORT.relative_to(ROOT).as_posix()}")


if __name__ == "__main__":
    main()
