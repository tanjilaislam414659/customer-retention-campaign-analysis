"""Load and validate transaction lines from UCI Online Retail II."""

from pathlib import Path

import pandas as pd


ROOT = Path(__file__).resolve().parents[1]
WORKBOOK = Path("data/raw/online_retail_II.xlsx")
REQUIRED_COLUMNS = ("Invoice", "InvoiceDate", "Customer ID", "Quantity", "Price")


def load_transaction_sheets(workbook_path):
    if not workbook_path.is_file():
        raise FileNotFoundError(f"Expected the UCI workbook at {workbook_path}")

    sheets = {}
    with pd.ExcelFile(workbook_path, engine="openpyxl") as workbook:
        if len(workbook.sheet_names) != 2:
            raise ValueError(f"Expected two worksheets, found {workbook.sheet_names}")
        for name in workbook.sheet_names:
            frame = pd.read_excel(workbook, sheet_name=name, dtype=object, keep_default_na=False)
            missing = [column for column in REQUIRED_COLUMNS if column not in frame.columns]
            if missing:
                raise ValueError(f"Sheet {name!r} is missing {missing}. Found {list(frame.columns)}")
            sheets[name] = frame
    return sheets


def trimmed_text(values):
    return values.astype("string").str.strip().replace("", pd.NA)


def parse_number(values):
    text = trimmed_text(values)
    number = pd.to_numeric(text, errors="coerce")
    missing = text.isna()
    invalid = ~missing & (number.isna() | number.isin([float("inf"), -float("inf")]))
    nonpositive = (number.le(0) & ~invalid).fillna(False)
    return number, missing, invalid, nonpositive


def check_transactions(rows):
    customers = trimmed_text(rows["Customer ID"])
    invoices = trimmed_text(rows["Invoice"]).str.upper()
    raw_dates = trimmed_text(rows["InvoiceDate"])
    dates = pd.to_datetime(raw_dates, format="mixed", errors="coerce")
    quantity, missing_quantity, invalid_quantity, nonpositive_quantity = parse_number(rows["Quantity"])
    price, missing_price, invalid_price, nonpositive_price = parse_number(rows["Price"])

    transactions = pd.DataFrame({
        "customer_id": customers,
        "invoice_id": invoices,
        "transaction_at": dates,
        "quantity": quantity,
        "unit_price": price,
    })
    exclusions = pd.DataFrame({
        "Missing customer ID": customers.isna(),
        "Missing invoice ID": invoices.isna(),
        "Missing transaction date": raw_dates.isna(),
        "Invalid transaction date": raw_dates.notna() & dates.isna(),
        "Cancellation rows": invoices.str.startswith("C", na=False),
        "Missing quantity": missing_quantity,
        "Invalid quantity": invalid_quantity,
        "Nonpositive quantity": nonpositive_quantity,
        "Missing price": missing_price,
        "Invalid price": invalid_price,
        "Nonpositive price": nonpositive_price,
    })
    eligible = ~exclusions.any(axis=1)
    return transactions, exclusions, eligible
