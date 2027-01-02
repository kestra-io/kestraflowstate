# Jaffle Shop weekly supply close

Sales window ending **2018-08-31**, using the previous **28** days.
The purchase covers the next **7** days, plus **15%** safety stock.

## Chain totals

- Stores with sales in the window: 4
- Purchase lines: 260
- Units to order: 42921
- Estimated supply cost: $11339.78
- Lines where demand rose at least 15% versus the previous window: 121

## Store summary

| Store | Units to order | Estimated cost | Perishable units | Rising lines | Falling lines |
| --- | ---: | ---: | ---: | ---: | ---: |
| Brooklyn | 16736 | $4424.62 | 7353 | 0 | 0 |
| Philadelphia | 10249 | $2682.6 | 4477 | 7 | 0 |
| Chicago | 8893 | $2378.98 | 3941 | 49 | 0 |
| San Francisco | 7043 | $1853.58 | 3100 | 65 | 0 |


## Demand that rose at least 15%

| Store | Product | Supply | Change | Units to order |
| --- | --- | --- | ---: | ---: |
| San Francisco | flame impala | pineapple | 63.5% | 74 |
| San Francisco | flame impala | cheese | 63.5% | 74 |
| San Francisco | flame impala | bread | 63.5% | 74 |
| San Francisco | flame impala | ghost pepper sauce | 63.5% | 74 |
| San Francisco | flame impala | cutlery - fork | 63.5% | 74 |
| San Francisco | flame impala | pulled pork | 63.5% | 74 |
| San Francisco | flame impala | napkin | 63.5% | 74 |
| San Francisco | flame impala | compostable cutlery - knife | 63.5% | 74 |
| San Francisco | flame impala | serving boat | 63.5% | 74 |
| San Francisco | tangaroo | mango | 43.9% | 186 |
| San Francisco | tangaroo | 16oz compostable clear lid | 43.9% | 186 |
| San Francisco | tangaroo | biodegradable straw | 43.9% | 186 |


## Data quality

| Check | Status | Detail | Severity |
| --- | --- | --- | --- |
| duplicate_order_ids | PASS | 0 duplicate ids | critical |
| items_loaded | PASS | 370544 | critical |
| orders_loaded | PASS | 231657 | critical |
| supplies_without_product | PASS | 0 supply rows | critical |
| unknown_product_skus | PASS | 0 item rows | critical |
| unknown_stores | PASS | 0 orders | critical |
| order_total_differs_from_subtotal_plus_tax | WARN | 16491 orders | warning |
| orders_without_line_items | WARN | 4250 of 231657 orders | warning |
| stores_with_no_orders | WARN | New Orleans | warning |


Each bill-of-materials row is treated as one unit of that supply per item sold.
Customer names are not included.
