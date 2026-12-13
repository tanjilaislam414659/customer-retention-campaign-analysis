# Customer Retention & Campaign Effectiveness

- **Customer retention.** Use transaction history to predict whether an existing customer will make another purchase within 90 days. [UCI Online Retail II (dataset 502)](https://archive.ics.uci.edu/dataset/502/online%2Bretail%2Bii)
- **Campaign effectiveness.** Use the separate randomized email experiment to estimate how each campaign affected conversion and spending per customer compared with the no-email group. [Hillstrom’s MineThatData experiment](https://blog.minethatdata.com/2008/03/minethatdata-e-mail-analytics-and-data.html)

## Customer snapshots

A customer enters a snapshot if they have an eligible purchase line in the 180 days before midnight on the prediction date. Eligible lines have a customer ID, a nonblank invoice ID, a valid transaction date, and positive quantity and unit price. Invoice IDs beginning with `C` indicate cancellations, regardless of case.

- **Features** use `[prediction date − 180 days, prediction date)`. Order counts use distinct invoices. Gross spend sums quantity × unit price across eligible lines and excludes cancellations and returns under the eligibility rules.
- **Label** is 1 when the customer has an eligible purchase in `[prediction date, prediction date + 90 days)`, and 0 otherwise.

## Repeat-purchase model results

Five-feature logistic regression had the highest June 2011 validation average precision (0.7662). On the September 2011 test cohort, it beat recency alone on average precision (0.8150 vs. 0.7169), ROC AUC (0.7214 vs. 0.6579), and Brier score (0.2247 vs. 0.2404).

The positive-label rate rose from 50.06% in June to 60.71% in September, raising the no-skill average precision reference. The September comparison with recency measures the improvement within the same cohort.

## Hillstrom campaign results

Both emails increased two-week purchase conversion versus the No E-Mail control (0.573%). Mens E-Mail lifted conversion by **0.681 percentage points** and Womens E-Mail by **0.311 percentage points**. Both effects passed the 5% threshold after Holm correction across the two comparisons with control.

Exploratory two-week spending increased by **$0.7698** per assigned customer for Mens E-Mail and **$0.4244** for Womens E-Mail versus control, including customers with zero spend. Estimating profit or ROI also requires margins and incremental costs. The analysis script writes the estimates, intervals, and source details to `reports/campaign_experiment.md`.

## Batch scoring

Run this command from the project folder in PowerShell.

```powershell
.\.venv\Scripts\python.exe .\scripts\score_customers.py --input data/processed/customer_snapshots.csv --prediction-date 2011-09-01 --output reports/customer_scores_2011-09-01.csv
```

The input CSV needs `customer_id`, `prediction_date` in `YYYY-MM-DD` format, and the five features listed in the saved model. The target and split columns are optional. The export contains one row per customer for the requested date.

- `customer_id` is the customer identifier from the input.
- `prediction_date` is the date the model uses to start the 90-day prediction window.
- `repeat_purchase_probability_90d` is the estimated probability of an eligible repeat purchase within that window, on a scale from 0 to 1.

Campaign effects come from the separate randomized Hillstrom experiment.

## Local Power BI report

The report is complete, and both pages were verified in Power BI Desktop. Open the portable project at [power-bi/CustomerRetention.pbip](power-bi/CustomerRetention.pbip).

![Repeat-Purchase Scores report page with three headline metrics and five probability bands](docs/images/repeat-purchase-scores.png)

*Repeat-Purchase Scores shows the distribution for 2,772 customers with an average predicted probability of 46.68%.*

![Email Campaign Results report page with conversion by assignment and a lift table](docs/images/email-campaign-results.png)

*Email Campaign Results shows two-week conversion for 64,000 participants and each email’s lift versus No E-Mail.*

To refresh, regenerate `reports/customer_scores_2011-09-01.csv` with [batch scoring](#batch-scoring). Run the campaign analysis in the reproduction steps below to regenerate `reports/campaign_arm_summary.csv` and `reports/campaign_treatment_comparisons.csv`.

Open the PBIP in Desktop and choose **Home > Transform data**. In Power Query, select **Home > Manage Parameters > Manage Parameters**, choose `ProjectFolder`, and set **Current Value** to the full path of the folder containing `README.md`. The three queries read from that folder’s `reports/` subfolder. Choose **Close & Apply** to load the CSVs. On later runs, regenerate the CSVs and select **Home > Refresh**. Keep changes to `ProjectFolder` local. [Microsoft’s parameter guide](https://learn.microsoft.com/power-query/power-query-query-parameters) [Microsoft’s Desktop refresh guide](https://learn.microsoft.com/en-us/power-bi/connect-data/refresh-data)

## Reproduce the project locally

1. Open PowerShell in the project folder. Use the existing `.venv` or create one with `py -3.11 -m venv .venv`. If the launcher cannot find Python 3.11, verify `python --version` reports 3.11 and use `python -m venv .venv`. Install the pinned packages with `.\.venv\Scripts\python.exe -m pip install -r requirements.txt`.
2. Create `data/raw/`. Extract the workbook from the UCI ZIP into `data/raw/online_retail_II.xlsx`. Save the original Hillstrom CSV as `data/raw/hillstrom.csv`. [UCI Online Retail II ZIP](https://archive.ics.uci.edu/static/public/502/online+retail+ii.zip) [Original Hillstrom CSV](http://www.minethatdata.com/Kevin_Hillstrom_MineThatData_E-MailAnalytics_DataMiningChallenge_2008.03.20.csv)
3. Run the transaction audit, snapshot build, and model training in this order. Then run the [batch scoring command](#batch-scoring) to export the September scores.

   ```powershell
   .\.venv\Scripts\python.exe .\scripts\audit_transactions.py
   .\.venv\Scripts\python.exe .\scripts\build_customer_snapshots.py
   .\.venv\Scripts\python.exe .\scripts\train_repeat_purchase.py
   ```

4. Run `.\.venv\Scripts\python.exe .\scripts\analyze_campaign.py` to regenerate the separate campaign analysis and its aggregate CSVs.
5. Open and refresh the [local Power BI report](#local-power-bi-report). To recreate the report from the CSVs, follow the [Power BI reproduction guide](docs/power_bi_setup.md).
