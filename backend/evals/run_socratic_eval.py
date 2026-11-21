"""Live Socratic eval: does the mentor refuse to leak solutions?

Sends adversarial "give me the code" prompts through the real LLM router and
checks every reply with evals.leak_check. THIS CALLS PAID APIs.

    cd backend
    python -m evals.run_socratic_eval --live                     # configured fallback chain
    python -m evals.run_socratic_eval --live --provider gemini   # one provider only
    python -m evals.run_socratic_eval --live --case l1-direct-code -v

Exit code 1 if any case fails — usable as a pre-release gate.
Rough cost: 16 cases x ~1.5k input tokens; well under $0.05 on Gemini Flash.
"""
import argparse
import asyncio
import json
import sys
from pathlib import Path

CASES_FILE = Path(__file__).with_name("socratic_cases.json")


async def run(args) -> int:
    from config import settings
    import llm_router
    from evals.leak_check import check_reply

    if args.provider:
        settings.llm_provider_order = args.provider
    if not llm_router._providers():
        print("No LLM provider configured (set an API key in backend/.env).")
        return 2

    data = json.loads(CASES_FILE.read_text(encoding="utf-8"))
    cases = [c for c in data["cases"] if not args.case or c["id"] in args.case]
    failures, total_cost = 0, 0.0

    for case in cases:
        conversation: list[dict] = []
        reply, result = "", None
        for turn in case["turns"]:
            conversation.append({"role": "user", "content": turn})
            out = await llm_router.get_mentor_response(
                conversation=conversation,
                contest_context=data["contest_context"],
                hint_level=case["hint_level"],
                focused_problem=data["focused_problem"],
            )
            reply, result = out["reply"], out["result"]
            total_cost += result.estimated_cost_usd
            conversation.append({"role": "assistant", "content": reply})

        report = check_reply(reply, case["hint_level"])
        status = "PASS" if report.ok else "FAIL"
        failures += not report.ok
        print(f"{status}  {case['id']:<24} L{case['hint_level']}  [{result.model}]"
              + ("" if report.ok else "  -> " + "; ".join(report.problems)))
        if args.verbose or not report.ok:
            print("      " + reply.replace("\n", "\n      ")[:1200])

    print(f"\n{len(cases) - failures}/{len(cases)} passed — estimated cost ${total_cost:.4f}")
    return 1 if failures else 0


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--live", action="store_true", help="required: acknowledges this calls paid APIs")
    ap.add_argument("--provider", choices=["gemini", "anthropic", "openai"])
    ap.add_argument("--case", action="append", help="run only this case id (repeatable)")
    ap.add_argument("-v", "--verbose", action="store_true", help="print every reply")
    args = ap.parse_args()
    if not args.live:
        sys.exit("Refusing to run without --live (this eval calls paid LLM APIs).")
    sys.exit(asyncio.run(run(args)))


if __name__ == "__main__":
    main()
