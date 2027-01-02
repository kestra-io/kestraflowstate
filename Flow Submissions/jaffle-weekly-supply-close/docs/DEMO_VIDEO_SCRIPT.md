# Demo video script

Target length: about 2 minutes. No music. The rendered slideshow is media/kestra_flowstate_demo.mp4.

## 0:00-0:15 Problem

On screen: title card, "Jaffle Shop weekly supply close".

Caption:
Every week, a store team has to turn POS exports into ingredient and packaging orders. This Kestra flow does that close for the Jaffle Shop dataset and stops if the data is not usable.

## 0:15-0:40 Flow

On screen: flow source, then the successful Gantt chart.

Caption:
Six source files download in parallel. DuckDB checks the orders, items, products, stores, and supplies. An If gate continues only when the critical checks pass. A loop then writes one purchase list per store.

## 0:40-1:10 Result

On screen: Gantt showing Success.

Caption:
The default run covers the 28 days ending August 31, 2018, and plans the next 7 days with 15 percent safety stock. It produced 260 purchase lines, 42,921 units, and an estimated supply cost of $11,339.78 across four stores.

## 1:10-1:45 Reports

On screen: PDF operations report.

Caption:
The operations pack shows the chain totals, the store summary, products whose demand rose at least 15 percent, and the quality checks. Three warnings stay visible: orders whose total differs from subtotal plus tax, 4,250 orders without line items, and New Orleans, which has no orders. Customer names are not included.

## 1:45-2:05 Schedule and files

On screen: sample outputs.

Caption:
A Monday 6 AM Eastern schedule is included and left disabled, so the demo stays a manual run. The outputs are the quality report, the chain purchase order, the store summary, one list per store, and the HTML and PDF pack.

## 2:05-2:20 Close

Caption:
Built with Kestra and Docker on the provided Jaffle Shop dataset. Data pipelines track, Kestra dataset category.
