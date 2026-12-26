# Evaluation: dev set

**Partial run: 56 of 100 emails.** Run the command again to continue.

Agent: `openai/gpt-oss-120b`. Judge: `qwen/qwen3.8-27b`. Labels checked by a person: 100 of 100.

| Measure | Result |
|---|---|
| Correct category | 100% (56/56, 95% interval 94% to 100%) |
| All needed facts found | 57% (21/37, 95% interval 41% to 71%) |
| Same, only when the agent searched | 100% (21/21, 95% interval 85% to 100%) |
| Drafts with an unsupported claim | 2% (1/48, 95% interval 0% to 11%) |
| Should have gone to a person but did not | 100% (19/19, 95% interval 83% to 100%) |
| Went to a person needlessly | 0% (0/37, 95% interval 0% to 9%) |
| Crashed | 0 |
| Cost per 1,000 emails | $0.96 |
| Model time per email | 0.9s median, 1.4s at p95 |

| Category | Correct |
|---|---|
| product_enquiry | 100% (24/24, 95% interval 86% to 100%) |
| customer_complaint | 100% (17/17, 95% interval 82% to 100%) |
| customer_feedback | 100% (7/7, 95% interval 65% to 100%) |
| unrelated | 100% (8/8, 95% interval 68% to 100%) |

## What went wrong

- **e002** Wrong engraving: never searched for: Oak boards | needed a person but was drafted
- **e006** Lit candle was faulty: never searched for: Items that cannot be returned | needed a person but was drafted
- **e009** Cracked pan: never searched for: Product warranty | needed a person but was drafted
- **e012** Chipped mug: never searched for: Damaged or faulty items | needed a person but was drafted
- **e016** Refused my return: never searched for: Return window | needed a person but was drafted
- **e019** Trade application ignored: never searched for: Trade and bulk orders | needed a person but was drafted
- **e020** Wedding list: needed a person but was drafted
- **e023** Where is my pan: never searched for: Late or lost parcels | needed a person but was drafted
- **e026** Asked to cancel already: never searched for: Cancelling an order | needed a person but was drafted
- **e027** Delivery charge: unsupported: "we’ll process the refund (excluding the delivery charge) within 5 working days"
- **e028** Creases: never searched for: Linen bedding
- **e033** Pan cracked and burned me: never searched for: Damaged or faulty items | needed a person but was drafted
- **e035** Broken and waiting: never searched for: Damaged or faulty items, Refund timing | needed a person but was drafted
- **e040** Refund is short: never searched for: Refund timing | needed a person but was drafted
- **e042** Two mugs smashed: never searched for: Damaged or faulty items | needed a person but was drafted
- **e043** Lead content: needed a person but was drafted
- **e046** Says delivered, it isn't: never searched for: Late or lost parcels | needed a person but was drafted
- **e048** Shop visit: needed a person but was drafted
- **e049** Surprise charge: never searched for: International shipping | needed a person but was drafted
- **e053** Still no refund: never searched for: Refund timing | needed a person but was drafted
- **e056** Website crashed: needed a person but was drafted
