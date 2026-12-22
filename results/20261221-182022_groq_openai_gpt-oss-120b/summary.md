# Evaluation summary

**Model:** groq:openai/gpt-oss-120b  |  **Questions:** 60  |  **Run:** 20261221-182022

| Variant | Answered | Execution accuracy | Easy | Medium | Hard | Avg attempts | Avg latency (s) | Input tokens | Output tokens |
|---|---|---|---|---|---|---|---|---|---|
| baseline | 60/60 | 66.7% (40/60) | 100.0% (18/18) | 63.6% (14/22) | 40.0% (8/20) | 1.00 | 0.70 | 39,579 | 12,624 |
| context | 60/60 | 98.3% (59/60) | 100.0% (18/18) | 100.0% (22/22) | 95.0% (19/20) | 1.00 | 0.87 | 76,179 | 13,990 |
| fewshot | 19/60 | 100.0% (19/19) | 100.0% (18/18) | 100.0% (1/1) | - | 1.00 | 1.00 | 33,540 | 1,460 |
| selfcorrect | 0/60 | - | - | - | - | - | - | - | - |

**Partial run:** accuracy is over answered questions only, and later questions are harder, so these numbers will move. Finish it with `--resume`.

### Failure breakdown

- **baseline** - execution_error: 1, wrong_result: 19
- **context** - wrong_result: 1
- **fewshot** - none (plus 5 not answered: API error, retried on --resume)

## Failed questions

### baseline (20 failed)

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
- `q47` [hard] Show the cumulative net revenue by month for 2024. Return the month number and the cumulative net revenue, ordered by month number.  
  status: **wrong_result**
- `q49` [hard] Which 5 suppliers generated the most net revenue? Return the supplier name and net revenue, highest first.  
  status: **wrong_result**
- `q51` [hard] How many customers have total net revenue above the average total net revenue per customer?  
  status: **wrong_result**
- `q54` [hard] Which sales rep generated the highest gross margin in 2025? Return the rep name and the gross margin.  
  status: **wrong_result**
- `q56` [hard] Who are the top 3 customers in the South region by net revenue in 2025? Return the customer name and net revenue, highest first.  
  status: **wrong_result**
- `q59` [hard] How many products had lower net revenue in 2025 than in 2024, considering only products with revenue in both years?  
  status: **execution_error** - Parser Error: syntax error at or near "AS" LINE 11: pivot AS ( ^^
- `q60` [hard] Which customer segment had the highest average order value in 2025? Return the segment and the average order value.  
  status: **wrong_result**

### context (1 failed)

- `q51` [hard] How many customers have total net revenue above the average total net revenue per customer?  
  status: **wrong_result**

### fewshot (5 failed)

- `q20` [medium] What was the net revenue in 2024 for each customer region?  
  status: **generation_error** - Error code: 429 - {'error': {'message': 'Rate limit reached for model `openai/gpt-oss-120b` in organization `org_REDACTED` service tier `on_demand` on requests per day (RPD): Limit 100, Used 100, Requested 1. Please try again in 14m24s. Need more tokens? Upgrade to Dev Tier today at https://console.
- `q21` [medium] Who are the top 5 customers by net revenue across all years? Return customer name and net revenue, highest first.  
  status: **generation_error** - Error code: 429 - {'error': {'message': 'Rate limit reached for model `openai/gpt-oss-120b` in organization `org_REDACTED` service tier `on_demand` on requests per day (RPD): Limit 100, Used 100, Requested 1. Please try again in 14m24s. Need more tokens? Upgrade to Dev Tier today at https://console.
- `q22` [medium] Which product category generated the most net revenue? Return the category and its net revenue.  
  status: **generation_error** - Error code: 429 - {'error': {'message': 'Rate limit reached for model `openai/gpt-oss-120b` in organization `org_REDACTED` service tier `on_demand` on requests per day (RPD): Limit 100, Used 100, Requested 1. Please try again in 14m24s. Need more tokens? Upgrade to Dev Tier today at https://console.
- `q23` [medium] Which sales rep handled the most orders? Return the rep name and the number of orders.  
  status: **generation_error** - Error code: 429 - {'error': {'message': 'Rate limit reached for model `openai/gpt-oss-120b` in organization `org_REDACTED` service tier `on_demand` on requests per day (RPD): Limit 100, Used 100, Requested 1. Please try again in 14m24s. Need more tokens? Upgrade to Dev Tier today at https://console.
- `q24` [medium] What is the average number of days between order date and ship date for delivered orders?  
  status: **generation_error** - Error code: 429 - {'error': {'message': 'Rate limit reached for model `openai/gpt-oss-120b` in organization `org_REDACTED` service tier `on_demand` on requests per day (RPD): Limit 100, Used 100, Requested 1. Please try again in 14m24s. Need more tokens? Upgrade to Dev Tier today at https://console.
