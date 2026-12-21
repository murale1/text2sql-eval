# Evaluation summary

**Model:** groq:openai/gpt-oss-20b  |  **Questions:** 60  |  **Run:** 20261220-171935

| Variant | Answered | Execution accuracy | Easy | Medium | Hard | Avg attempts | Avg latency (s) | Input tokens | Output tokens |
|---|---|---|---|---|---|---|---|---|---|
| baseline | 60/60 | 55.0% (33/60) | 88.9% (16/18) | 50.0% (11/22) | 30.0% (6/20) | 1.00 | 0.65 | 39,579 | 15,472 |
| context | 60/60 | 90.0% (54/60) | 100.0% (18/18) | 90.9% (20/22) | 80.0% (16/20) | 1.00 | 0.79 | 76,179 | 17,798 |
| fewshot | 60/60 | 95.0% (57/60) | 100.0% (18/18) | 90.9% (20/22) | 95.0% (19/20) | 1.00 | 0.62 | 106,299 | 17,435 |
| selfcorrect | 20/60 | 100.0% (20/20) | 100.0% (18/18) | 100.0% (2/2) | - | 1.00 | 0.40 | 35,309 | 2,728 |

**Partial run:** accuracy is over answered questions only, and later questions are harder, so these numbers will move. Finish it with `--resume`.

### Failure breakdown

- **baseline** - execution_error: 1, wrong_result: 26
- **context** - execution_error: 1, wrong_result: 5
- **fewshot** - wrong_result: 3
- **selfcorrect** - none (plus 5 not answered: API error, retried on --resume)

## Failed questions

### baseline (27 failed)

- `q04` [easy] How many orders were cancelled?  
  status: **wrong_result**
- `q12` [easy] How many order line items have a discount of more than 10%?  
  status: **wrong_result**
- `q19` [medium] What was the total net revenue in 2025?  
  status: **wrong_result**
- `q20` [medium] What was the net revenue in 2024 for each customer region?  
  status: **wrong_result**
- `q21` [medium] Who are the top 5 customers by net revenue across all years? Return customer name and net revenue, highest first.  
  status: **wrong_result**
- `q22` [medium] Which product category generated the most net revenue? Return the category and its net revenue.  
  status: **wrong_result**
- `q26` [medium] How many units were sold in each product category?  
  status: **wrong_result**
- `q30` [medium] What is the average discount, as a percentage rounded to 2 decimals, for each customer segment across all order line items?  
  status: **wrong_result**
- `q31` [medium] What was the average order value in 2024?  
  status: **wrong_result**
- `q34` [medium] List the names of products that ever had a single price increase of more than 10%, in alphabetical order.  
  status: **wrong_result**
- `q36` [medium] What was the total gross margin in 2025?  
  status: **wrong_result**
- `q37` [medium] What was the net revenue for each sales channel in 2025?  
  status: **wrong_result**
- `q38` [medium] Which supplier country has the most active products? Return the country and the product count.  
  status: **wrong_result**
- `q41` [hard] What are the top 3 products by net revenue in each category? Return the category, product name and net revenue.  
  status: **wrong_result**
- `q42` [hard] Show the net revenue for each month of 2025. Return the month number (1-12) and the net revenue, ordered by month number.  
  status: **wrong_result**
- `q43` [hard] Which customers had higher net revenue in 2025 than in 2024? Only include customers with revenue in both years. Return the customer names in alphabetical order.  
  status: **wrong_result**
- `q44` [hard] What share of the 2025 net revenue came from each customer segment? Give the share as a percentage rounded to 2 decimals.  
  status: **wrong_result**
- `q45` [hard] For each customer segment, which customer had the highest net revenue in 2025? Return the segment, customer name and net revenue.  
  status: **wrong_result**
- `q46` [hard] How many products have total on-hand stock (summed across warehouses) below their total reorder point (summed across warehouses) and have appeared in at least one delivered or shipped order?  
  status: **wrong_result**
- `q47` [hard] Show the cumulative net revenue by month for 2024. Return the month number and the cumulative net revenue, ordered by month number.  
  status: **wrong_result**
- `q48` [hard] What is the average number of days from order to shipment for delivered orders in each customer region? Order the result from fastest to slowest.  
  status: **wrong_result**
- `q49` [hard] Which 5 suppliers generated the most net revenue? Return the supplier name and net revenue, highest first.  
  status: **wrong_result**
- `q51` [hard] How many customers have total net revenue above the average total net revenue per customer?  
  status: **execution_error** - Parser Error: syntax error at or near "ON" LINE 14: JOIN avg_total at ON 1 = 1 ^^
- `q54` [hard] Which sales rep generated the highest gross margin in 2025? Return the rep name and the gross margin.  
  status: **wrong_result**
- `q56` [hard] Who are the top 3 customers in the South region by net revenue in 2025? Return the customer name and net revenue, highest first.  
  status: **wrong_result**
- `q59` [hard] How many products had lower net revenue in 2025 than in 2024, considering only products with revenue in both years?  
  status: **wrong_result**
- `q60` [hard] Which customer segment had the highest average order value in 2025? Return the segment and the average order value.  
  status: **wrong_result**

### context (6 failed)

- `q22` [medium] Which product category generated the most net revenue? Return the category and its net revenue.  
  status: **wrong_result**
- `q38` [medium] Which supplier country has the most active products? Return the country and the product count.  
  status: **wrong_result**
- `q43` [hard] Which customers had higher net revenue in 2025 than in 2024? Only include customers with revenue in both years. Return the customer names in alphabetical order.  
  status: **wrong_result**
- `q51` [hard] How many customers have total net revenue above the average total net revenue per customer?  
  status: **wrong_result**
- `q55` [hard] Which month of 2025 had the most orders? Return the month number and the order count.  
  status: **wrong_result**
- `q60` [hard] Which customer segment had the highest average order value in 2025? Return the segment and the average order value.  
  status: **execution_error** - Parser Error: syntax error at or near "or" LINE 13: SUM(or.net_rev) AS total_rev, ^^

### fewshot (3 failed)

- `q29` [medium] In each quarter of 2025, how many distinct customers placed an order? Return the quarter number and the customer count.  
  status: **wrong_result**
- `q38` [medium] Which supplier country has the most active products? Return the country and the product count.  
  status: **wrong_result**
- `q51` [hard] How many customers have total net revenue above the average total net revenue per customer?  
  status: **wrong_result**

### selfcorrect (5 failed)

- `q21` [medium] Who are the top 5 customers by net revenue across all years? Return customer name and net revenue, highest first.  
  status: **generation_error** - Error code: 429 - {'error': {'message': 'Rate limit reached for model `openai/gpt-oss-20b` in organization `org_REDACTED` service tier `on_demand` on requests per day (RPD): Limit 100, Used 100, Requested 1. Please try again in 14m24s. Need more tokens? Upgrade to Dev Tier today at
- `q22` [medium] Which product category generated the most net revenue? Return the category and its net revenue.  
  status: **generation_error** - Error code: 429 - {'error': {'message': 'Rate limit reached for model `openai/gpt-oss-20b` in organization `org_REDACTED` service tier `on_demand` on requests per day (RPD): Limit 100, Used 100, Requested 1. Please try again in 14m24s. Need more tokens? Upgrade to Dev Tier today at
- `q23` [medium] Which sales rep handled the most orders? Return the rep name and the number of orders.  
  status: **generation_error** - Error code: 429 - {'error': {'message': 'Rate limit reached for model `openai/gpt-oss-20b` in organization `org_REDACTED` service tier `on_demand` on requests per day (RPD): Limit 100, Used 100, Requested 1. Please try again in 14m24s. Need more tokens? Upgrade to Dev Tier today at
- `q24` [medium] What is the average number of days between order date and ship date for delivered orders?  
  status: **generation_error** - Error code: 429 - {'error': {'message': 'Rate limit reached for model `openai/gpt-oss-20b` in organization `org_REDACTED` service tier `on_demand` on requests per day (RPD): Limit 100, Used 100, Requested 1. Please try again in 14m24s. Need more tokens? Upgrade to Dev Tier today at
- `q25` [medium] How many orders were returned in each sales channel?  
  status: **generation_error** - Error code: 429 - {'error': {'message': 'Rate limit reached for model `openai/gpt-oss-20b` in organization `org_REDACTED` service tier `on_demand` on requests per day (RPD): Limit 100, Used 100, Requested 1. Please try again in 14m24s. Need more tokens? Upgrade to Dev Tier today at
