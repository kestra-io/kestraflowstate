# Jaffle Shop weekly supply close

A Kestra data pipeline that turns the provided Jaffle Shop dataset into a weekly purchasing pack.

Store teams should not have to rebuild ingredient and packaging orders by hand from POS exports. This flow downloads the six source files in parallel, checks whether the data is usable, and, only if the critical checks pass, estimates what each store should order for the next cover period.

## What it produces

From a successful run:

- quality_report.csv: nine checks, each marked PASS, WARN, or FAIL
- purchase_order.csv: chain purchase lines by store, supply, and product
- store_summary.csv: units, estimated cost, perishable units, and demand movement by store
- one purchase list per store that sold items in the window
- operations report as Markdown, HTML, and a letter-size PDF

Customer names are in the provided dataset and are downloaded with it. They are not written to any report or purchase list.

## How the plan is calculated

- The sales window ends on as_of_date, or on the latest order date when that input is blank. The default window is the 28 days ending 2018-08-31.
- Demand is item sales in that window, compared with the previous window of the same length.
- Each bill-of-materials row is treated as one unit of that supply per item sold.
- Units to order = ceil(units sold / lookback days * cover days * (1 + safety stock percent / 100)).
- Supply costs are stored in cents and reported in dollars.
- A line is rising when sales rose at least 15% versus the previous window, and falling when they fell at least 15%.

Default result for the 28 days ending 2018-08-31, covering the next 7 days with 15% safety stock:

- 4 stores with sales
- 260 purchase lines
- 42,921 units
- estimated supply cost $11,339.78

New Orleans is in the store list but has no orders, so it is reported as a quality warning and does not get a purchase list.

## Kestra features used

| Requirement | How this flow meets it |
| --- | --- |
| At least 3 runnable tasks | Downloads, DuckDB checks, planning queries, report writers, HTML, and PDF |
| At least 1 flowable task | Parallel downloads, an If quality gate, and a Loop that writes one purchase list per store |
| At least 1 trigger | Schedule monday_supply_close, Mondays at 06:00 America/New_York, disabled by default so a demo run stays manual |
| At least 1 non-core plugin | DuckDB JDBC queries and the PDFBox plugin |

The flow uses plugin tasks only. It does not run shell scripts or extra containers.

If any critical quality check fails, the If branch fails the execution and does not build a purchase plan. Warnings do not stop the plan.

## Run it with Docker

Requirements: Docker.

    docker run --rm -d --name kestra-flowstate \
      -p 8080:8080 \
      -v /var/run/docker.sock:/var/run/docker.sock \
      kestra/kestra:v2.1.3 server local

Or, from this folder:

    docker compose up -d

Open http://localhost:8080. On a fresh local instance, create the first basic-auth user when Kestra asks.

Import the flow:

    curl -u "$KESTRA_USER:$KESTRA_PASSWORD" \
      -X POST http://localhost:8080/api/v1/main/flows \
      -H "Content-Type: application/x-yaml" \
      --data-binary @"Flow Submissions/jaffle-weekly-supply-close/jaffle_weekly_supply_close.yaml"

If the flow already exists, use PUT on /api/v1/main/flows/flowstate.jaffle/jaffle_weekly_supply_close.

Run it:

    curl -u "$KESTRA_USER:$KESTRA_PASSWORD" \
      -X POST http://localhost:8080/api/v1/main/executions/flowstate.jaffle/jaffle_weekly_supply_close

Or open the flow in the UI and click Execute. Leave the inputs at their defaults for the result shown in the sample outputs.

The flow downloads the dataset from Hugging Face at run time, so the machine needs outbound HTTPS.

## Inputs

| Input | Default | Meaning |
| --- | --- | --- |
| lookback_days | 28 | Days of sales used to estimate demand |
| cover_days | 7 | Days the purchase should cover |
| safety_stock_pct | 15 | Percent added on top of expected use |
| as_of_date | blank | Last day of the sales window, YYYY-MM-DD. Blank means the latest order date |
| max_missing_item_rate | 0.03 | Present as an input, but the missing-line-item check currently reports a warning without applying this cutoff |

## Sample outputs

See Flow Submissions/jaffle-weekly-supply-close/sample-outputs/.

## Screenshots

- screenshots/kestra_flow_source.png
- screenshots/kestra_execution.png
- screenshots/operations_report-1.png

## Dataset

Kestra-provided Jaffle Shop dataset:

https://huggingface.co/datasets/annageller/kestra/resolve/main/jaffle-data

This entry is in the Kestra dataset category, data-pipelines track.

## License

Apache License 2.0. See LICENSE.

## AI use

This project was built during the submission period with an AI coding assistant. No other pre-existing project code was incorporated. The Apache 2.0 license text is the standard license required for the submission.
