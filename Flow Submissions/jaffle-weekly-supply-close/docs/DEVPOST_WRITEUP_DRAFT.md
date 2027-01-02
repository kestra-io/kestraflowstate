# Devpost write-up draft

Status: draft only. Not submitted.

## Project name

Jaffle Shop weekly supply close

## Tagline

A Monday supply close that checks the Jaffle Shop exports, plans the next order, and publishes a store-by-store purchasing pack.

## Dataset category

Kestra dataset: Jaffle Shop.

## Track

Data pipelines.

## Inspiration

A multi-store food business does not need another dashboard. It needs a repeatable close: confirm the exports are usable, estimate the next order from recent sales and the bill of materials, and hand each store a list it can buy from.

## What it does

The flow downloads the six Jaffle Shop source files in parallel. It runs nine data-quality checks and writes a quality report. If a critical check fails, an If branch stops the run before any purchase plan is built. Warnings are kept in the report and do not block the plan.

When the data is usable, DuckDB joins orders, line items, products, stores, and supplies. It compares the latest lookback window with the previous window of the same length, applies cover days and safety stock, and builds a chain purchase order plus a store summary.

A loop writes one purchase list for each store that sold items in the window. The flow then writes a Markdown operations report, an HTML pack, and a PDF of that pack, and logs the chain totals.

A schedule trigger is set for Mondays at 06:00 America/New_York and is disabled by default.

## How it was built

- Kestra 2.1.3 in Docker
- Core tasks: Parallel, If, Loop, Download, Write, Log, Fail, Schedule
- DuckDB plugin for the quality checks and the purchase plan
- PDFBox plugin to render the HTML pack as a PDF

No script tasks and no extra containers.

## Results from the default run

Sales window: 28 days ending 2018-08-31. Cover: 7 days. Safety stock: 15%.

- 4 stores with sales
- 260 purchase lines
- 42,921 units to order
- estimated supply cost $11,339.78

Quality warnings that remain visible:

- 16,491 orders where the order total differs from subtotal plus tax
- 4,250 of 231,657 orders have no line items
- New Orleans has no orders

Customer names are downloaded with the dataset and are not included in the reports.

## Challenges

DuckDB can run several statements in one Queries task, but a fetched result is addressed through the statement result list. Also, declaring outputFiles on these DuckDB tasks captured an empty temporary file. The working version lets Kestra capture the finished CSV automatically, and reads the quality counts in a following query.

The loop receives each store as a JSON string, so the flow extracts the store name before filtering that store's purchase list.

The Markdown-to-HTML conversion left tables as plain text and produced an HTML fragment that the PDF task rejected. The HTML pack is written directly as well-formed XHTML instead.

## AI use

An AI coding assistant was used to draft and debug this project during the submission period. No other pre-existing project code was incorporated.

## Links to add after approval

- Public pull request: not opened
- Demo video: rendered locally, not uploaded
- Social post: not published
