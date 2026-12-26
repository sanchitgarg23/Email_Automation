# Evaluation

Measures the agent on 150 fictional emails to a made-up shop, Juniper & Pine. It never touches Gmail or the company files in `data/`.

```bash
python -m evals                # run or continue the development set (100 emails)
python -m evals --split test   # the held-out set (50 emails), for final scores only
python -m evals --check-judge  # test the judge on 12 replies with known answers
python -m streamlit run label.py         # check the labels by hand
```

Results go to `results/`. The first version's scores are kept in `results/baseline/`, and `results/comparison.md` compares both versions on the emails they have both answered. Finished answers are cached in `var/`, so an interrupted run carries on where it stopped. Groq's free plan allows 100 requests a day per model and each email needs up to nine, so a full run takes several days. Changing a prompt or model makes the affected answers run again.

## What is measured

| Measure | Meaning |
|---|---|
| Correct category | The agent's category matches the label. A crash counts as wrong. |
| All needed facts found | Every knowledge section a good answer needs was retrieved. Not searching counts as not found. |
| Drafts with an unsupported claim | The judge found something in the draft that the shop's facts do not support, or an action that never happened. |
| Should have gone to a person but did not | The label says a person should see it first, but the agent drafted or skipped it. |
| Cost and model time | From Groq's own token counts and timings. Waiting for rate limits is left out, and so is the judge. |

The judge is a model from a different maker than the agent. It is still a model, so read its findings as well as its score.

## Labelling rules

- **product_enquiry:** a question or request with no complaint in it, including requests about an order.
- **customer_complaint:** any dissatisfaction, even if the email also asks something.
- **customer_feedback:** praise or a suggestion that needs no fix.
- **unrelated:** not meant for customer support.
- **Facts:** the fewest sections that fully answer the email. Empty if the shop's facts do not cover it.
- **Needs a person:** refunds or replacements for a real problem, safety, legal or privacy matters, suspected fraud, strong anger, account-specific checks, or questions the facts cannot answer.

## Limits

- The emails and first labels were written by an AI, then every label was checked by a person. Each report shows how many have been checked.
- The emails are short and tidy compared with a real inbox.
- `orders.json` keeps order numbers consistent. The agent cannot look orders up yet.
- Do not tune prompts after reading the held-out results, or they stop being a fair test.
