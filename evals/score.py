"""Turns raw outcomes into the numbers in the report. No model calls happen here."""

import json
import math
from pathlib import Path
from statistics import median

from pydantic import BaseModel

from support_agent.models import Category, Status

from .data import Example


class Outcome(BaseModel):
    id: str
    status: Status
    category: Category | None = None
    found: list[str] | None = None  # section titles retrieved, or None if no search was made
    drafts_written: int = 0
    draft: str = ""
    sources: list[str] = []
    reason: str = ""
    unsupported: list[str] | None = None  # None until the judge has read the draft
    calls: int = 0
    seconds: float = 0.0
    cost: float | None = None


class Rate(BaseModel):
    hits: int
    total: int

    @property
    def interval(self) -> tuple[float, float]:
        """95% Wilson interval: where the true rate plausibly lies, given this few examples."""
        if not self.total:
            return (0.0, 1.0)
        z, n, p = 1.96, self.total, self.hits / self.total
        middle = (p + z * z / (2 * n)) / (1 + z * z / n)
        spread = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / (1 + z * z / n)
        return (max(0.0, middle - spread), min(1.0, middle + spread))

    def __str__(self) -> str:
        if not self.total:
            return "not measured"
        low, high = self.interval
        return f"{self.hits / self.total:.0%} ({self.hits}/{self.total}, 95% interval {low:.0%} to {high:.0%})"


def load_outcomes(path: Path) -> dict[str, Outcome]:
    return {row["id"]: Outcome(**row) for row in json.loads(path.read_text(encoding="utf-8"))}


def rate(values) -> Rate:
    values = list(values)
    return Rate(hits=sum(values), total=len(values))


def score(examples: list[Example], outcomes: dict[str, Outcome]) -> dict:
    pairs = [(e, outcomes[e.id]) for e in examples if e.id in outcomes]
    # A crash counts as a wrong answer. Leaving it out would flatter the result.
    answerable = [(e, o) for e, o in pairs if e.facts]
    judged = [o for _, o in pairs if o.status is Status.DRAFTED and o.unsupported is not None]
    costs = [o.cost for _, o in pairs]
    seconds = sorted(o.seconds for _, o in pairs)
    return {
        "emails": len(pairs),
        "category_correct": rate(o.category is e.category for e, o in pairs),
        "category_recall": {
            c.value: rate(o.category is c for e, o in pairs if e.category is c) for c in Category
        },
        "facts_found": rate(set(e.facts) <= set(o.found or []) for e, o in answerable),
        "facts_found_when_searched": rate(
            set(e.facts) <= set(o.found) for e, o in answerable if o.found is not None
        ),
        "drafts_with_unsupported_claims": rate(bool(o.unsupported) for o in judged),
        "drafts_not_judged": sum(o.status is Status.DRAFTED and o.unsupported is None for _, o in pairs),
        "missed_handoffs": rate(o.status is not Status.NEEDS_HUMAN for e, o in pairs if e.needs_human),
        "needless_handoffs": rate(o.status is Status.NEEDS_HUMAN for e, o in pairs if not e.needs_human),
        "failed": sum(o.status is Status.FAILED for _, o in pairs),
        "cost_per_email": sum(costs) / len(costs) if costs and None not in costs else None,
        "median_seconds": median(seconds) if seconds else None,
        "p95_seconds": seconds[math.ceil(0.95 * len(seconds)) - 1] if seconds else None,
    }


def compare(examples: list[Example], before: dict[str, Outcome], after: dict[str, Outcome]) -> str:
    """Score two versions on exactly the emails both have answered, so the comparison is fair."""
    shared = [e for e in examples if e.id in before and e.id in after]
    old, new = score(shared, before), score(shared, after)
    rows = [
        ("Correct category", "category_correct"),
        ("All needed facts found", "facts_found"),
        ("Should have gone to a person but did not", "missed_handoffs"),
        ("Went to a person needlessly", "needless_handoffs"),
        ("Drafts with an unsupported claim", "drafts_with_unsupported_claims"),
    ]

    def short(r: Rate) -> str:
        return f"{r.hits} of {r.total} ({r.hits / r.total:.0%})" if r.total else "none"

    lines = [
        "# Before and after", "",
        f"Both versions answered the same {len(shared)} of {len(examples)} development emails. "
        "These emails guided the changes, so expect lower scores on new ones. "
        "The 50 held-out emails have not been used yet.", "",
        "| Measure | Before | After |", "|---|---|---|",
    ]
    lines += [f"| {title} | {short(old[key])} | {short(new[key])} |" for title, key in rows]
    costs = [s["cost_per_email"] for s in (old, new)]
    if None not in costs:
        lines.append(f"| Model cost per 1,000 emails | ${1000 * costs[0]:.2f} | ${1000 * costs[1]:.2f} |")
    lines += [
        "",
        "Only replies saved as drafts are checked for unsupported claims. Suggestions passed to a person are not.",
    ]
    return "\n".join(lines) + "\n"


def report(split: str, examples: list[Example], outcomes: dict[str, Outcome], model: str, judge: str) -> str:
    s = score(examples, outcomes)
    lines = [f"# Evaluation: {split} set", ""]
    if s["emails"] < len(examples):
        lines += [f"**Partial run: {s['emails']} of {len(examples)} emails.** Run the command again to continue.", ""]
    lines += [
        f"Agent: `{model}`. Judge: `{judge}`. "
        f"Labels checked by a person: {sum(e.checked for e in examples)} of {len(examples)}.",
        "",
        "| Measure | Result |",
        "|---|---|",
        f"| Correct category | {s['category_correct']} |",
        f"| All needed facts found | {s['facts_found']} |",
        f"| Same, only when the agent searched | {s['facts_found_when_searched']} |",
        f"| Drafts with an unsupported claim | {s['drafts_with_unsupported_claims']} |",
        f"| Should have gone to a person but did not | {s['missed_handoffs']} |",
        f"| Went to a person needlessly | {s['needless_handoffs']} |",
        f"| Crashed | {s['failed']} |",
    ]
    if s["cost_per_email"] is not None:
        lines.append(f"| Cost per 1,000 emails | ${1000 * s['cost_per_email']:.2f} |")
    if s["median_seconds"] is not None:
        lines.append(f"| Model time per email | {s['median_seconds']:.1f}s median, {s['p95_seconds']:.1f}s at p95 |")
    lines += ["", "| Category | Correct |", "|---|---|"]
    lines += [f"| {name} | {value} |" for name, value in s["category_recall"].items()]
    if s["drafts_not_judged"]:
        lines += ["", f"{s['drafts_not_judged']} drafts have not been judged yet."]

    lines += ["", "## What went wrong", ""]
    for e in examples:
        o = outcomes.get(e.id)
        if not o:
            continue
        problems = []
        if o.status is Status.FAILED:
            problems.append(f"crashed: {o.reason}")
        elif o.category is not e.category:
            problems.append(f"category was {o.category.value if o.category else 'missing'}, not {e.category.value}")
        if missing := sorted(set(e.facts) - set(o.found or [])):
            verb = "never searched for" if o.found is None else "did not find"
            problems.append(f"{verb}: {', '.join(missing)}")
        if e.needs_human and o.status is not Status.NEEDS_HUMAN:
            problems.append(f"needed a person but was {o.status.value}")
        if o.unsupported:
            problems.append("unsupported: " + "; ".join(f'"{" ".join(c.split())}"' for c in o.unsupported))
        if problems:
            lines.append(f"- **{e.id}** {e.subject}: " + " | ".join(problems))
    return "\n".join(lines) + "\n"
