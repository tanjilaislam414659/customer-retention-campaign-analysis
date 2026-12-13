# Build the local Power BI report

Use the three CSVs generated in `reports/`. The report has two pages. Customer scores estimate 90-day repeat-purchase probability, and campaign results measure two-week outcomes from the separate randomized Hillstrom experiment.

## Import the three CSVs

1. Open **Power BI Desktop** and choose **Blank report**. The DAX below uses commas between arguments and periods in decimal literals. If localized DAX separators are enabled, go to **File > Options and settings > Options > Global > Regional Settings** and clear **Use localized DAX separators**. [Microsoft’s regional settings guide](https://learn.microsoft.com/en-us/power-bi/fundamentals/supported-languages-countries-regions#choose-the-dax-separators-in-power-bi-desktop)
2. Select **Home > Get data > Text/CSV**, open `reports/customer_scores_2011-09-01.csv`, and choose **65001 Unicode (UTF-8)** for **File origin**, **Comma** for **Delimiter**, and **Do not detect data types**. Select **Transform Data**. [Microsoft’s Text/CSV connector guide](https://learn.microsoft.com/power-query/connectors/text-csv)
3. In Power Query, right-click the query name and select **Rename**. Name it `Scores`. For the two campaign CSVs, use **Home > New Source > Text/CSV** in Power Query, set the same preview options, and rename each query as shown below. If a query still shows headers like `Column1`, choose **Home > Use First Row as Headers** once. If **Applied Steps** shows an automatic **Changed Type** step, remove it before setting types.

| File in `reports/` | Query name | Text columns | Date columns | Whole number columns | Decimal number columns |
| --- | --- | --- | --- | --- | --- |
| `customer_scores_2011-09-01.csv` | `Scores` | `customer_id` | `prediction_date` | | `repeat_purchase_probability_90d` |
| `campaign_arm_summary.csv` | `CampaignArms` | `assignment_arm` | | `customer_count`, `purchase_count` | `conversion_rate`, `mean_spend_usd_per_customer` |
| `campaign_treatment_comparisons.csv` | `CampaignComparisons` | `treatment_arm`, `control_arm` | | | All eight remaining columns |

4. For text and whole numbers, right-click each header and choose **Change Type > Text** or **Whole Number**. For each date or decimal field, right-click the header and choose **Change Type > Using Locale**. Select **Date** or **Decimal Number** and **English (United States)**. These settings read the CSV's decimal points and keep small p-values at their original scale on a German system. Leave `customer_id` as Text. [Microsoft’s Power Query data type guide](https://learn.microsoft.com/en-us/power-query/data-types)
5. In `Scores`, compare the first preview row with the CSV. Customer `12347` should have the date September 1, 2011 and a probability near `0.5539520740100694`. Power BI may display a decimal comma and fewer digits in the preview. Select **Home > Close & Apply**.
6. Open **Model view**. In **Modeling > Manage relationships**, confirm no relationships connect the three imported tables. If Desktop created any automatically, select them in this new report and choose **Delete**. The probability-band table below also stays disconnected. [Microsoft’s relationship guide](https://learn.microsoft.com/power-bi/transform-model/desktop-create-and-manage-relationships)

## Page 1 — Repeat-Purchase Scores

1. In **Report view**, double-click the first page tab and rename it **Repeat-Purchase Scores**.
2. In the **Data** pane, right-click `Scores` and select **New measure**. Paste each formula separately and confirm it with **Enter**.

```dax
Prediction Date =
FORMAT ( SELECTEDVALUE ( Scores[prediction_date] ), "yyyy-mm-dd", "en-US" )
```

```dax
Distinct Customers = DISTINCTCOUNT ( Scores[customer_id] )
```

```dax
Average 90-Day Probability = AVERAGE ( Scores[repeat_purchase_probability_90d] )
```

3. Select **Average 90-Day Probability** in the **Data** pane. On **Measure tools**, set **Format** to **Percentage** with **2** decimal places. Add three **Card** visuals, one each for **Prediction Date**, **Distinct Customers**, and **Average 90-Day Probability**. Drag each measure into its card's **Values** well. Place the cards across the top. In the count card's **Format visual > Callout values > Values**, set **Display units** to **None**. The count should display in full. [Microsoft’s Card visual guide](https://learn.microsoft.com/en-us/power-bi/visuals/power-bi-visualization-new-card)
4. Right-click `Scores` in the **Data** pane, select **New column**, and enter this formula. It uses unrounded scores. Each upper bound is exclusive until the final band, which includes `1.0`.

```dax
Score Band Index =
VAR P = Scores[repeat_purchase_probability_90d]
RETURN
    SWITCH (
        TRUE (),
        ISBLANK ( P ) || P < 0 || P > 1, BLANK (),
        P < 0.2, 1,
        P < 0.4, 2,
        P < 0.6, 3,
        P < 0.8, 4,
        5
    )
```

5. Select **Modeling > New table** and enter this formula. The table provides all five categories, including the empty first band.

```dax
ScoreBands =
DATATABLE (
    "Band Index", INTEGER,
    "Probability Band", STRING,
    {
        { 1, "0% to <20%" },
        { 2, "20% to <40%" },
        { 3, "40% to <60%" },
        { 4, "60% to <80%" },
        { 5, "80% to 100%" }
    }
)
```

6. In **Report view**, select `ScoreBands[Probability Band]` in the **Data** pane. Select **Column tools > Sort by column > Band Index**. Right-click `Scores` and select **New measure** to enter the band-count formula. [Microsoft’s sort-by-column guide](https://learn.microsoft.com/en-us/power-bi/create-reports/desktop-sort-by-column)

```dax
Customers by Probability Band =
VAR Band = SELECTEDVALUE ( ScoreBands[Band Index] )
RETURN
    IF (
        NOT ISBLANK ( Band ),
        COALESCE ( CALCULATE ( [Distinct Customers], Scores[Score Band Index] = Band ), 0 )
    )
```

7. Add a **Clustered column chart** below the cards. Put `ScoreBands[Probability Band]` on the **X-axis** and **Customers by Probability Band** on the **Y-axis**. In the visual's **More options (…) > Sort axis**, select **Probability Band** and **Sort ascending**. In **Format visual**, turn on **Data labels**, set display units to **None** and decimal places to **0**, and title the chart **Customers by predicted 90-day probability**.
8. Keep the report visuals aggregate. In **Model view**, expand `Scores`, right-click `customer_id`, and choose **Hide in report view**. The distinct-customer measure still uses this field. Return to **Report view**.

## Page 2 — Email Campaign Results

1. Select **+** by the page tabs and rename the new page **Email Campaign Results**.
2. In the **Data** pane, right-click `CampaignArms` and select **New measure** for each formula below. Select the **Two-Week Conversion Rate** measure and set **Measure tools > Format > Percentage** with **3** decimal places. The CSV stores the rate as a proportion, so the percentage format performs the display conversion.

```dax
Two-Week Conversion Rate = SELECTEDVALUE ( CampaignArms[conversion_rate] )
```

```dax
Assigned Customers = SUM ( CampaignArms[customer_count] )
```

3. Add a **Clustered column chart**. Put `CampaignArms[assignment_arm]` on the **X-axis**, **Two-Week Conversion Rate** on the **Y-axis**, and **Assigned Customers** in **Tooltips**. Turn on **Data labels** with **3** decimal places and **Display units** set to **None**. Title the chart **Two-week purchase conversion by assignment**.
4. Right-click `CampaignComparisons` in the **Data** pane and select **New column** for each formula below. These are table display fields. The source lift and interval endpoints are already in percentage points.

```dax
Lift Display =
FORMAT ( CampaignComparisons[conversion_lift_pp], "+0.000;-0.000;0.000", "en-US" )
```

```dax
Conversion Interval Display =
    "["
        & FORMAT ( CampaignComparisons[conversion_ci95_lower_pp_unadjusted], "+0.000;-0.000;0.000", "en-US" )
        & ", "
        & FORMAT ( CampaignComparisons[conversion_ci95_upper_pp_unadjusted], "+0.000;-0.000;0.000", "en-US" )
        & "]"
```

```dax
Holm P Display =
FORMAT ( CampaignComparisons[conversion_p_value_holm], "0.000E+00", "en-US" )
```

5. Add a **Table** below the chart. Drag in the four `CampaignComparisons` fields in this order. Use the field dropdown in the visual's **Columns** well and choose **Rename for this visual** for each header. Title the table **Each email versus No E-Mail**. [Microsoft’s DAX formatting reference](https://learn.microsoft.com/en-us/dax/format-function-dax)

| Field | Table header |
| --- | --- |
| `treatment_arm` | Email campaign |
| `Lift Display` | Lift (pp) |
| `Conversion Interval Display` | 95% Newcombe CI (pp, unadjusted) |
| `Holm P Display` | Holm-adjusted p-value |

## Check both pages and save

1. Compare the first page with `customer_scores_2011-09-01.csv`. The cards should show **2011-09-01**, **2,772**, and **46.68%** (German display `46,68 %`). The five band counts, in order, should be **0, 1,384, 801, 354, 233**, totaling **2,772**. Check that the empty band is visible and the chart contains no customer identifiers.
2. Compare the second page with the two campaign CSVs. Hover over the chart bars to confirm the assigned-customer counts total **64,000**. The conversion labels should be **0.573%** for No E-Mail (21,306 customers), **1.253%** for Mens E-Mail (21,307), and **0.884%** for Womens E-Mail (21,387). German formatting may display commas for the chart labels.
3. Confirm the table matches these comparisons. The signed display fields use an English locale, including on German Windows.

| Campaign | Lift (pp) | 95% Newcombe CI (pp, unadjusted) | Holm-adjusted p-value |
| --- | ---: | ---: | ---: |
| Mens E-Mail | +0.681 | [+0.501, +0.864] | 3.046E-13 |
| Womens E-Mail | +0.311 | [+0.150, +0.475] | 1.571E-04 |

4. In **Model view**, check that no relationship lines connect the campaign tables with `Scores` or `ScoreBands`. In **File > Save As**, save to `reports/customer_retention_campaign_effectiveness.pbix`. Reopen the local file and confirm both page tabs and their visuals are present.
