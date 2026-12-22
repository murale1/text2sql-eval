# Evaluation summary

**Model:** groq:qwen/qwen3.8-27b  |  **Questions:** 60  |  **Run:** 20261220-172738

| Variant | Answered | Execution accuracy | Easy | Medium | Hard | Avg attempts | Avg latency (s) | Input tokens | Output tokens |
|---|---|---|---|---|---|---|---|---|---|
| baseline | 60/60 | 56.7% (34/60) | 88.9% (16/18) | 59.1% (13/22) | 25.0% (5/20) | 1.00 | 0.48 | 40,109 | 4,554 |
| context | 60/60 | 96.7% (58/60) | 100.0% (18/18) | 100.0% (22/22) | 90.0% (18/20) | 1.00 | 0.72 | 79,589 | 4,860 |
| fewshot | 60/60 | 98.3% (59/60) | 100.0% (18/18) | 100.0% (22/22) | 95.0% (19/20) | 1.00 | 4.18 | 111,569 | 4,175 |
| selfcorrect | 55/60 | 100.0% (55/55) | 100.0% (18/18) | 100.0% (22/22) | 100.0% (15/15) | 1.00 | 2.60 | 102,237 | 3,559 |

**Partial run:** accuracy is over answered questions only, and later questions are harder, so these numbers will move. Finish it with `--resume`.

### Failure breakdown

- **baseline** - wrong_result: 26
- **context** - wrong_result: 2
- **fewshot** - wrong_result: 1
- **selfcorrect** - none (plus 5 not answered: API error, retried on --resume)

## Failed questions

### baseline (26 failed)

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
- `q36` [medium] What was the total gross margin in 2025?  
  status: **wrong_result**
- `q37` [medium] What was the net revenue for each sales channel in 2025?  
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
- `q49` [hard] Which 5 suppliers generated the most net revenue? Return the supplier name and net revenue, highest first.  
  status: **wrong_result**
- `q50` [hard] For each customer segment, what percentage of its orders were returned? Round to 2 decimals.  
  status: **wrong_result**
- `q51` [hard] How many customers have total net revenue above the average total net revenue per customer?  
  status: **wrong_result**
- `q54` [hard] Which sales rep generated the highest gross margin in 2025? Return the rep name and the gross margin.  
  status: **wrong_result**
- `q56` [hard] Who are the top 3 customers in the South region by net revenue in 2025? Return the customer name and net revenue, highest first.  
  status: **wrong_result**
- `q58` [hard] How many customers placed orders in both 2024 and 2025?  
  status: **wrong_result**
- `q59` [hard] How many products had lower net revenue in 2025 than in 2024, considering only products with revenue in both years?  
  status: **wrong_result**
- `q60` [hard] Which customer segment had the highest average order value in 2025? Return the segment and the average order value.  
  status: **wrong_result**

### context (2 failed)

- `q49` [hard] Which 5 suppliers generated the most net revenue? Return the supplier name and net revenue, highest first.  
  status: **wrong_result**
- `q58` [hard] How many customers placed orders in both 2024 and 2025?  
  status: **wrong_result**

### fewshot (1 failed)

- `q58` [hard] How many customers placed orders in both 2024 and 2025?  
  status: **wrong_result**

### selfcorrect (5 failed)

- `q56` [hard] Who are the top 3 customers in the South region by net revenue in 2025? Return the customer name and net revenue, highest first.  
  status: **generation_error** - Error code: 429 - {'error': {'message': 'Rate limit reached for model `qwen/qwen3.8-27b` in organization `org_REDACTED` service tier `on_demand` on requests per day (RPD): Limit 100, Used 100, Requested 1. Please try again in 14m24s. Need more tokens? Upgrade to Dev Tier today at https://console.gro
- `q57` [hard] What percentage of order line items had any discount? Round to 2 decimals.  
  status: **generation_error** - Error code: 429 - {'error': {'message': 'Rate limit reached for model `qwen/qwen3.8-27b` in organization `org_REDACTED` service tier `on_demand` on requests per day (RPD): Limit 100, Used 100, Requested 1. Please try again in 14m24s. Need more tokens? Upgrade to Dev Tier today at https://console.gro
- `q58` [hard] How many customers placed orders in both 2024 and 2025?  
  status: **generation_error** - Error code: 429 - {'error': {'message': 'Rate limit reached for model `qwen/qwen3.8-27b` in organization `org_REDACTED` service tier `on_demand` on requests per day (RPD): Limit 100, Used 100, Requested 1. Please try again in 14m24s. Need more tokens? Upgrade to Dev Tier today at https://console.gro
- `q59` [hard] How many products had lower net revenue in 2025 than in 2024, considering only products with revenue in both years?  
  status: **generation_error** - Error code: 429 - {'error': {'message': 'Rate limit reached for model `qwen/qwen3.8-27b` in organization `org_REDACTED` service tier `on_demand` on requests per day (RPD): Limit 100, Used 100, Requested 1. Please try again in 14m24s. Need more tokens? Upgrade to Dev Tier today at https://console.gro
- `q60` [hard] Which customer segment had the highest average order value in 2025? Return the segment and the average order value.  
  status: **generation_error** - Error code: 429 - {'error': {'message': 'Rate limit reached for model `qwen/qwen3.8-27b` in organization `org_REDACTED` service tier `on_demand` on requests per day (RPD): Limit 100, Used 100, Requested 1. Please try again in 14m24s. Need more tokens? Upgrade to Dev Tier today at https://console.gro
