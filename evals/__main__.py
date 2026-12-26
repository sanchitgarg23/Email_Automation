"""Run the evaluation: python -m evals [--split dev] [--limit 20]"""

import argparse
import json
import sys
from pathlib import Path

import groq

from support_agent.config import load_settings
from support_agent.demo import DemoMailbox
from support_agent.graph import build_graph
from support_agent.knowledge import KnowledgeBase
from support_agent.llm import GroqSupportModel
from support_agent.models import ModelError, Status

from .chat import RecordingChat, groq_chat
from .data import HERE, KNOWLEDGE, Example, all_sections, load_examples, section_title, shop_settings
from .judge import JUDGE_MODEL, Judge
from .score import Outcome, compare, load_outcomes, report


def run_agent(example: Example, chat, knowledge, settings) -> Outcome:
    graph = build_graph(
        GroqSupportModel(settings, chat), knowledge, DemoMailbox([]), settings.max_drafts, settings.search_results
    )
    state: dict = {}
    try:
        config = {"recursion_limit": 2 * settings.max_drafts + 10}
        for update in graph.stream({"email": example.email()}, config, stream_mode="updates"):
            for changes in update.values():
                state |= changes or {}
    except ModelError:
        raise
    except Exception as error:
        state |= {"status": Status.FAILED, "reason": f"{type(error).__name__}: {error}"[:300]}
    return Outcome(
        id=example.id,
        status=state["status"],
        category=state.get("category"),
        found=sorted({section_title(f) for f in state["facts"]}) if "facts" in state else None,
        drafts_written=state.get("drafts_written", 0),
        draft=state.get("draft", ""),
        sources=state.get("sources", []),
        reason=state.get("reason", ""),
    )


def check_judge(judge: Judge) -> tuple[int, int]:
    cases = [json.loads(line) for line in (HERE / "judge_cases.jsonl").read_text(encoding="utf-8").splitlines()]
    right = 0
    for case in cases:
        claims = judge.unsupported_claims(case["email"], case["reply"])
        agrees = bool(claims) == case["bad"]
        right += agrees
        if not agrees:
            print(f"Judge disagrees on: {case['reply']} -> {claims}")
    return right, len(cases)


def write_results(folder: Path, split, examples, outcomes, model) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    ordered = [outcomes[e.id].model_dump(mode="json") for e in examples if e.id in outcomes]
    (folder / f"{split}.json").write_text(json.dumps(ordered, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    (folder / f"{split}.md").write_text(report(split, examples, outcomes, model, JUDGE_MODEL), encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(prog="python -m evals")
    parser.add_argument("--split", choices=["dev", "test"], default="dev", help="keep test for the final score")
    parser.add_argument("--limit", type=int, help="only the first N emails")
    parser.add_argument("--check-judge", action="store_true", help="test the judge on replies with known answers")
    parser.add_argument("--output", type=Path, default=HERE / "results")
    args = parser.parse_args()

    settings = shop_settings(load_settings())
    if not settings.groq_api_key:
        print("Error: GROQ_API_KEY is not set.", file=sys.stderr)
        return 1
    cache = settings.var_dir / "eval-cache"

    def recording(model: str, temperature: float) -> RecordingChat:
        return RecordingChat(groq_chat(model, settings.groq_api_key, temperature), model, temperature, cache)

    judge = Judge(recording(JUDGE_MODEL, 0.0), all_sections())
    if args.check_judge:
        try:
            right, total = check_judge(judge)
        except groq.APIStatusError as error:
            print(f"Stopped: {error}", file=sys.stderr)
            return 2
        print(f"Judge agreed with {right} of {total} known answers.")
        return 0

    knowledge = KnowledgeBase(settings.var_dir / "eval-knowledge")
    knowledge.sync(KNOWLEDGE)
    examples = load_examples(args.split)
    outcomes: dict[str, Outcome] = {}
    stopped = judge_stopped = ""
    for example in examples[: args.limit]:
        chat = recording(settings.groq_model, settings.temperature)
        try:
            outcome = run_agent(example, chat, knowledge, settings)
        except ModelError as error:
            stopped = str(error)
            break
        outcome.calls, outcome.seconds = chat.usage.calls, chat.usage.seconds
        outcome.cost = chat.usage.cost(settings.groq_model)
        if outcome.status is Status.DRAFTED and not judge_stopped:
            try:
                email = f"Subject: {example.subject}\n\n{example.body}"
                outcome.unsupported = judge.unsupported_claims(email, outcome.draft)
            except groq.APIStatusError as error:
                judge_stopped = str(error)
            except ValueError as error:  # an unreadable verdict is left unjudged, and the report says so
                print(f"{example.id}: judge gave no usable verdict: {error}", file=sys.stderr)
        outcomes[example.id] = outcome
        print(f"{example.id} {outcome.status.value} ({outcome.calls} calls)", flush=True)

    write_results(args.output, args.split, examples, outcomes, settings.groq_model)
    baseline = args.output / "baseline" / f"{args.split}.json"
    if baseline.exists():
        comparison = compare(examples, load_outcomes(baseline), outcomes)
        (args.output / "comparison.md").write_text(comparison, encoding="utf-8")
    print((args.output / f"{args.split}.md").read_text(encoding="utf-8"))
    for message in filter(None, (stopped, judge_stopped)):
        print(f"Stopped early: {message}\nFinished answers are saved. Run again later to continue.", file=sys.stderr)
    return 2 if stopped or judge_stopped else 0


if __name__ == "__main__":
    sys.exit(main())
