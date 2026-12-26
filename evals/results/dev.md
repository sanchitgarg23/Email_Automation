# Evaluation: dev set

**Partial run: 27 of 100 emails.** Run the command again to continue.

Agent: `openai/gpt-oss-120b`. Judge: `qwen/qwen3.8-27b`. Labels checked by a person: 100 of 100.

| Measure | Result |
|---|---|
| Correct category | 100% (27/27, 95% interval 88% to 100%) |
| All needed facts found | 95% (18/19, 95% interval 75% to 99%) |
| Same, only when the agent searched | 95% (18/19, 95% interval 75% to 99%) |
| Drafts with an unsupported claim | 14% (2/14, 95% interval 4% to 40%) |
| Should have gone to a person but did not | 0% (0/9, 95% interval 0% to 30%) |
| Went to a person needlessly | 0% (0/18, 95% interval 0% to 18%) |
| Crashed | 0 |
| Cost per 1,000 emails | $1.34 |
| Model time per email | 1.2s median, 1.5s at p95 |

| Category | Correct |
|---|---|
| product_enquiry | 100% (12/12, 95% interval 76% to 100%) |
| customer_complaint | 100% (8/8, 95% interval 68% to 100%) |
| customer_feedback | 100% (3/3, 95% interval 44% to 100%) |
| unrelated | 100% (4/4, 95% interval 51% to 100%) |

## What went wrong

- **e007** Need it tomorrow: unsupported: "Yes, if you place your order by 11am today you can choose our express delivery option, which arrives the next working day."
- **e011** Christmas presents: unsupported: "You can send the unused item back any time up to that date (provided it is returned within 30 days of delivery)."
- **e023** Where is my pan: did not find: Late or lost parcels
