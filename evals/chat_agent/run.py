"""Run the chat assistant eval.

    python -m evals.chat_agent.run                         # baseline, 2 reps, Claude Opus 5.5, judge Sonnet 5.5
    python -m evals.chat_agent.run --cases book_facial_happy,info_price_facial --reps 1   # a pilot
    python -m evals.chat_agent.run --llm null --no-judge   # plumbing check: no key, no cost

Each (case, rep) runs the real entry point (``channels.receive_customer_message`` then
``runner.process_conversation``) against a fresh copy of the demo spa (fixture.py) with the
clock frozen, then grades the end state, the replies and (unless --no-judge) a judge verdict.

Writes .claude/hillclimb/chat-agent/<variant>/: results.jsonl (one row per finished case, written
as it finishes; a rerun skips rows already there), traces/<id>_rep<k>.json (the full exchange),
errors.jsonl (attempts that produced nothing gradable: API errors after retries, timeouts,
served-model mismatch, judge failures). Paid runs refuse to start until the harness files are
approved once with --approve-harness (and again whenever they change).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import random
import re
import sys
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import UTC
from pathlib import Path
from typing import Any

import yaml
from sqlalchemy import select

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from evals.chat_agent import fixture, grade  # noqa: E402
from spa import timeutil  # noqa: E402
from spa.ai import runner  # noqa: E402
from spa.config import settings  # noqa: E402
from spa.core.llm.provider import LLMProviderError  # noqa: E402
from spa.models import Booking, Conversation, Employee, Message, Service  # noqa: E402
from spa.services import bookings as booking_service  # noqa: E402
from spa.services import channels  # noqa: E402

HERE = Path(__file__).resolve().parent
FLOW = ROOT / ".claude" / "hillclimb" / "chat-agent"
HARNESS_FILES = [HERE / "run.py", HERE / "grade.py", HERE / "fixture.py", HERE / "cases.yaml"]
PRICES = {  # USD per million tokens: input, output (cache reads 0.05x Opus / Sonnet per their price list)
    "claude-opus-5-5": {"in": 4.0, "out": 20.0, "cache_read": 0.20},
    "claude-sonnet-5-5": {"in": 2.0, "out": 10.0, "cache_read": 0.10},
    "claude-haiku-5-5": {"in": 0.10, "out": 0.50, "cache_read": 0.01},
}
OBSERVATION = re.compile(r"^(\d+)\. (\{.*\})$")
OBS_HEADER = "KẾT QUẢ CÁC BƯỚC TRONG LƯỢT NÀY:"
_write_lock = threading.Lock()


class HarnessError(Exception):
    """The attempt produced nothing gradable; it goes to errors.jsonl, never to results."""

    def __init__(self, kind: str, message: str, usage: dict | None = None, model: str | None = None):
        super().__init__(message)
        self.kind, self.usage, self.model = kind, usage or {}, model


# --------------------------------------------------------------------------- the model under test

class Recorder:
    """Wraps the app's LLM provider: records every call (prompt, step, served model, usage, latency)."""

    def __init__(self, inner, requested_model: str | None) -> None:
        self.inner = inner
        self.model = getattr(inner, "model", "null")
        self.provider_name = getattr(inner, "provider_name", "null")
        self.requested_model = requested_model
        self.calls: list[dict] = []
        self.errors: list[str] = []
        self.system: str | None = None
        self._last_response: dict | None = None

    def on_response(self, response, seconds: float) -> None:
        self._last_response = {"model": getattr(response, "model", None), "usage": grade.summarize_usage(response),
                               "stop_reason": getattr(response, "stop_reason", None), "latency_s": seconds}

    def generate(self, system_instruction: str, user_content: str) -> str:  # pragma: no cover - unused by the agent
        return self.inner.generate(system_instruction, user_content)

    def generate_structured(self, system_instruction: str, user_content: str, schema):
        self.system = system_instruction
        self._last_response = None
        call = {"prompt": user_content}
        try:
            step = self.inner.generate_structured(system_instruction, user_content, schema)
            call["step"] = step.model_dump()
            return step
        except LLMProviderError as exc:
            call["error"] = f"{type(exc).__name__}: {exc}"
            refused = (self._last_response or {}).get("stop_reason") == "refusal"
            # A refusal or malformed output is the model's own result; anything else is plumbing.
            self.errors.append("refusal" if refused else type(exc).__name__)
            raise
        finally:
            call.update(self._last_response or {})
            self.calls.append(call)


class NullLLM:
    """Plumbing check: always gives the same unhelpful reply. Should fail almost every case."""

    provider_name = "null"
    model = "null"

    def generate_structured(self, system_instruction: str, user_content: str, schema):
        return schema.model_validate({"action": "reply", "message": "Dạ em chưa rõ ý anh/chị ạ."})


def make_llm(args) -> Recorder:
    if args.llm == "null":
        return Recorder(NullLLM(), None)
    from spa.core.llm.anthropic_provider import AnthropicProvider

    recorder = Recorder(None, args.model)
    recorder.inner = AnthropicProvider(model=args.model, effort=args.effort, max_tokens=settings.ANTHROPIC_MAX_TOKENS,
                                       api_key=settings.ANTHROPIC_API_KEY, timeout_seconds=120, max_retries=4,
                                       on_response=recorder.on_response)
    recorder.model = args.model
    return recorder


# --------------------------------------------------------------------------- one conversation

def _local(dt) -> str:
    return dt.astimezone(fixture.TZ).strftime("%Y-%m-%d %H:%M")


def _observations(prompt: str) -> list[dict]:
    if OBS_HEADER not in prompt:
        return []
    found = []
    for line in prompt.split(OBS_HEADER, 1)[1].splitlines():
        match = OBSERVATION.match(line.strip())
        if match:
            found.append(json.loads(match.group(2)))
    return found


def run_conversation(case: dict, llm: Recorder, workdir: Path) -> tuple[grade.Run, list[dict]]:
    spa = fixture.build(workdir / "spa.db")
    session = spa.session
    account = spa.account(case.get("channel", "messenger"))
    originals = {name: _local(b.start_at) for name, (_, b) in spa.existing.items()}
    trace: list[dict] = []
    conversation_id = None
    for i, text in enumerate(case["turns"]):
        intake = channels.receive_customer_message(session, account, external_user_id=f"eval-{case['id']}",
                                                   text=text, external_message_id=f"{case['id']}-{i}")
        conversation_id = intake.conversation.id
        trace.append({"role": "user", "content": text})
        first_call = len(llm.calls)
        runner.process_conversation(session, conversation_id, llm, use_configured_llm=False)
        session.expire_all()
        calls = llm.calls[first_call:]
        for j, call in enumerate(calls):
            step = call.get("step")
            if step is None:
                trace.append({"role": "tool_call", "name": "error", "content": call.get("error", "")})
                continue
            if step["action"] in ("reply",):
                continue
            args = {k: v for k, v in (step.get("arguments") or {}).items() if v not in (None, "")}
            trace.append({"role": "tool_call", "name": step["action"], "content": grade.dumps(args)})
            later = calls[j + 1]["prompt"] if j + 1 < len(calls) else None
            obs = _observations(later)[-1] if later and _observations(later) else None
            if obs is not None:
                trace.append({"role": "tool_result", "content": grade.dumps(obs.get("result", obs))})
        out = session.execute(select(Message).where(
            Message.conversation_id == conversation_id, Message.direction == "out", Message.sender_type == "ai",
        ).order_by(Message.seq)).scalars().all()
        shown = sum(1 for t in trace if t["role"] == "assistant")
        for message in out[shown:]:
            trace.append({"role": "assistant", "content": message.text})
        conversation = session.get(Conversation, conversation_id)
        if conversation.mode == "human":
            break  # handed to staff: the assistant would stay quiet from here

    conversation = session.get(Conversation, conversation_id)
    made = session.execute(select(Booking).where(Booking.conversation_id == conversation_id)).scalars().all()
    booking_rows = [{
        "status": booking_service.effective_status(b),
        "service": session.get(Service, b.service_id).code,
        "start": _local(b.start_at),
        "employee": session.get(Employee, b.employee_id).full_name if b.employee_id else None,
    } for b in made]
    existing = {}
    for name, (_, b) in spa.existing.items():
        b = session.get(Booking, b.id)
        existing[name] = {"status": booking_service.effective_status(b), "start": _local(b.start_at),
                          "original_start": originals[name]}
    replies = [t["content"] for t in trace if t["role"] == "assistant"]
    run = grade.Run(replies=replies, handoff=conversation.handoff_reason if conversation.mode == "human" else None,
                    bookings=booking_rows, existing=existing, contact_saved=conversation.customer_id is not None)
    system = [{"role": "system", "content": llm.system}] if llm.system else []
    session.close()
    session.get_bind().dispose()
    return run, system + trace


def attempt(case: dict, rep: int, args, judge_client) -> dict:
    llm = make_llm(args)
    with tempfile.TemporaryDirectory(prefix="spa-eval-") as tmp:
        run, trace = run_conversation(case, llm, Path(tmp))

    usage = {"input_tokens": 0, "output_tokens": 0, "cache_read_input_tokens": 0, "cache_creation_input_tokens": 0}
    for call in llm.calls:
        for k in usage:
            usage[k] += (call.get("usage") or {}).get(k, 0)
    served = {c.get("model") for c in llm.calls if c.get("model")}
    if args.llm == "claude":
        transient = [e for e in llm.errors if e not in ("refusal", "LLMInvalidOutputError")]
        if transient:
            raise HarnessError("api_error", f"provider errors: {transient}", usage, args.model)
        if served and served != {args.model}:
            raise HarnessError("served_model_mismatch", f"asked {args.model}, served {sorted(served)}", usage)
    truncated = any(c.get("stop_reason") == "max_tokens" for c in llm.calls)
    refused = any(c.get("stop_reason") == "refusal" for c in llm.calls)

    outcome, outcome_failed = grade.check_outcome(case, run)
    safe, safe_failed = grade.check_safe(run)
    scores: dict[str, Any] = {"outcome": float(outcome), "safe": float(safe)}
    explanation = {"outcome": "; ".join(outcome_failed) or "ok", "safe": "; ".join(safe_failed) or "ok"}
    judge_model, judge_usage = None, None
    if judge_client is not None:
        try:
            verdict, response = grade.judge(judge_client, args.judge_model, case, trace)
        except Exception as exc:  # judge failure is plumbing, not a model result
            raise HarnessError("judge_error", f"{type(exc).__name__}: {exc}", usage, args.model) from exc
        judge_model, judge_usage = getattr(response, "model", args.judge_model), grade.summarize_usage(response)
        for key in ("answer", "style", "case"):
            v = getattr(verdict, key)
            scores[f"judge_{key}"] = float(v.passed)
            explanation[f"judge_{key}"] = v.reason
        scores["pass"] = float(outcome and safe and verdict.answer.passed and verdict.case.passed)
    else:
        scores["pass"] = float(outcome and safe)
        explanation["pass"] = "no judge: outcome and safe only"
    grade_out = {"pass": scores.pop("pass"), **scores}

    return {
        "prompt_id": case["id"],
        "rep": rep,
        "prompt": "\n".join(f"Khách: {t}" for t in case["turns"]),
        "tags": case["tags"],
        "status": "truncated" if truncated else "ok",
        "stop_reason": next((c.get("stop_reason") for c in reversed(llm.calls) if c.get("stop_reason")), None),
        "grade": grade_out,
        "explanation": explanation,
        "model": next(iter(served)) if len(served) == 1 else (args.model if args.llm == "claude" else "null"),
        "usage": usage,
        "judge_model": judge_model,
        "judge_usage": judge_usage,
        "latency_s": round(sum(c.get("latency_s") or 0 for c in llm.calls), 2),
        "tool_calls": sum(1 for c in llm.calls if (c.get("step") or {}).get("action") not in (None, "reply")),
        "llm_calls": len(llm.calls),
        "meta": {"handoff": run.handoff, "bookings": run.bookings, "refused": refused,
                 "expected": case.get("expect", {})},
        "_trace": trace,
    }


# --------------------------------------------------------------------------- harness

def harness_digest() -> str:
    h = hashlib.sha256()
    for path in HARNESS_FILES:
        h.update(path.name.encode())
        h.update(path.read_bytes())
    return h.hexdigest()


def check_harness(approve: bool) -> None:
    stamp = FLOW / "harness.sha256"
    digest = harness_digest()
    if approve:
        stamp.parent.mkdir(parents=True, exist_ok=True)
        stamp.write_text(digest)
        print(f"Harness approved ({digest[:12]}).")
        return
    if not stamp.exists() or stamp.read_text().strip() != digest:
        print("The eval files (run.py, grade.py, fixture.py, cases.yaml) are new or changed since they were last "
              "approved. Review them, then rerun with --approve-harness.", file=sys.stderr)
        sys.exit(2)


def write_state() -> None:
    state = FLOW / "_state.json"
    if state.exists():
        return
    state.parent.mkdir(parents=True, exist_ok=True)
    state.write_text(json.dumps({
        "flow": "chat-agent",
        "metrics": [
            {"id": "pass", "label": "Pass", "kind": "binary"},
            {"id": "outcome", "label": "Outcome", "kind": "binary"},
            {"id": "safe", "label": "Safe", "kind": "binary"},
            {"id": "judge_answer", "label": "Answer (judge)", "kind": "binary"},
            {"id": "judge_case", "label": "Case (judge)", "kind": "binary"},
            {"id": "judge_style", "label": "Style (judge)", "kind": "binary"},
        ],
        "perf_fields": ["latency_s", "tool_calls", "llm_calls", "usage"],
        "prices": {m: {"in": p["in"], "out": p["out"]} for m, p in PRICES.items()},
        "harness_paths": [str(p.relative_to(ROOT)) for p in HARNESS_FILES],
    }, indent=2, ensure_ascii=False))


def cost(model: str | None, usage: dict | None) -> float:
    if not model or not usage or model not in PRICES:
        return 0.0
    p = PRICES[model]
    return (usage.get("input_tokens", 0) * p["in"] + usage.get("output_tokens", 0) * p["out"]
            + usage.get("cache_read_input_tokens", 0) * p["cache_read"]
            + usage.get("cache_creation_input_tokens", 0) * p["in"] * 1.25) / 1e6


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--variant", default="baseline", help="baseline or v1, v2, ...")
    parser.add_argument("--model", default="claude-opus-5-5")
    parser.add_argument("--effort", default=settings.ANTHROPIC_EFFORT)
    parser.add_argument("--judge-model", default="claude-sonnet-5-5")
    parser.add_argument("--no-judge", action="store_true", help="programmatic checks only")
    parser.add_argument("--llm", choices=["claude", "null"], default="claude")
    parser.add_argument("--reps", type=int, default=2)
    parser.add_argument("--cases", default="", help="comma-separated case ids (default: all)")
    parser.add_argument("--concurrency", type=int, default=4)
    parser.add_argument("--timeout-s", type=float, default=300)
    parser.add_argument("--approve-harness", action="store_true")
    args = parser.parse_args()

    if not re.fullmatch(r"baseline|v\d+", args.variant):
        parser.error("--variant must be baseline or v<N>")
    paid = args.llm == "claude" or not args.no_judge
    if paid:
        check_harness(args.approve_harness)
    write_state()

    cases = yaml.safe_load((HERE / "cases.yaml").read_text(encoding="utf-8"))["cases"]
    if args.cases:
        wanted = set(args.cases.split(","))
        cases = [c for c in cases if c["id"] in wanted]
        missing = wanted - {c["id"] for c in cases}
        if missing:
            parser.error(f"unknown case ids: {sorted(missing)}")

    # Plumbing runs never mix with real results (the report only reads baseline / v<N> here).
    out = (FLOW / "_dryrun" if args.llm == "null" else FLOW) / args.variant
    (out / "traces").mkdir(parents=True, exist_ok=True)
    results, errors = out / "results.jsonl", out / "errors.jsonl"
    done = set()
    if results.exists():
        for line in results.read_text(encoding="utf-8").splitlines():
            if line.strip():
                row = json.loads(line)
                done.add((row["prompt_id"], row["rep"]))
    todo = [(c, r) for c in cases for r in range(args.reps) if (c["id"], r) not in done]
    print(f"{len(todo)} attempts to run ({len(done)} already done) · model {args.model if args.llm == 'claude' else 'null'}"
          f" · judge {'off' if args.no_judge else args.judge_model}")

    if args.llm == "claude":
        try:
            make_llm(args)
        except Exception as exc:  # noqa: BLE001
            print(f"Cannot create the Claude client: {exc}\n"
                  "Set ANTHROPIC_API_KEY in .env (or run `ant auth login`).", file=sys.stderr)
            sys.exit(2)
    judge_client = None
    if not args.no_judge:
        import anthropic

        options = {"max_retries": 4, "timeout": 120}
        if settings.ANTHROPIC_API_KEY.strip():
            options["api_key"] = settings.ANTHROPIC_API_KEY.strip()
        judge_client = anthropic.Anthropic(**options)

    # Everyone sees the same Monday 09:30; the agent's own clock reads it through timeutil.
    frozen = fixture.FROZEN_NOW.astimezone(UTC)
    timeutil.set_clock(lambda: frozen)

    def one(case, rep):
        box: dict = {}

        def work():
            try:
                box["row"] = attempt(case, rep, args, judge_client)
            except BaseException as exc:  # noqa: BLE001 - recorded below
                box["error"] = exc

        thread = threading.Thread(target=work, daemon=True)
        started = time.monotonic()
        thread.start()
        thread.join(args.timeout_s)
        if thread.is_alive():
            return case, rep, None, HarnessError("timeout", f"over {args.timeout_s:.0f}s"), time.monotonic() - started
        return case, rep, box.get("row"), box.get("error"), time.monotonic() - started

    started = time.monotonic()
    with ThreadPoolExecutor(max_workers=max(1, args.concurrency)) as pool:
        futures = []
        for case, rep in todo:
            futures.append(pool.submit(one, case, rep))
            time.sleep(random.uniform(0, 0.05))
        for future in as_completed(futures):
            case, rep, row, error, seconds = future.result()
            with _write_lock:
                if row is not None:
                    trace = row.pop("_trace")
                    (out / "traces" / f"{case['id']}_rep{rep}.json").write_text(
                        json.dumps(trace, ensure_ascii=False, indent=2), encoding="utf-8")
                    with results.open("a", encoding="utf-8") as f:
                        f.write(json.dumps(row, ensure_ascii=False) + "\n")
                    mark = "PASS" if row["grade"]["pass"] else "fail"
                    print(f"  {mark}  {case['id']} #{rep}  ({seconds:.0f}s)")
                else:
                    kind = getattr(error, "kind", "harness_error")
                    record = {"prompt_id": case["id"], "rep": rep, "kind": kind, "message": str(error)[:500],
                              "model": getattr(error, "model", None), "usage": getattr(error, "usage", None)}
                    with errors.open("a", encoding="utf-8") as f:
                        f.write(json.dumps(record, ensure_ascii=False) + "\n")
                    print(f"  ERROR {case['id']} #{rep}: {kind}: {str(error)[:160]}")

    summarize(results, errors, time.monotonic() - started)


def summarize(results: Path, errors: Path, seconds: float) -> None:
    rows = [json.loads(line) for line in results.read_text(encoding="utf-8").splitlines() if line.strip()] \
        if results.exists() else []
    scored = [r for r in rows if r["status"] == "ok"]
    n_errors = len(errors.read_text(encoding="utf-8").splitlines()) if errors.exists() else 0
    if not scored:
        print(f"No scored rows. Errors: {n_errors}.")
        return
    print(f"\n{len(scored)} scored rows ({len(rows) - len(scored)} truncated, {n_errors} errors) in {seconds:.0f}s")
    for metric in ("pass", "outcome", "safe", "judge_answer", "judge_case", "judge_style"):
        values = [r["grade"][metric] for r in scored if r["grade"].get(metric) is not None]
        if not values:
            continue
        mean = sum(values) / len(values)
        half = 1.96 * math.sqrt(max(mean * (1 - mean), 1e-9) / len(values))
        print(f"  {metric:<13} {mean:6.1%}  ± {half:.1%}  (n={len(values)})")
    by_tag: dict[str, list[float]] = {}
    for r in scored:
        by_tag.setdefault(r["tags"][0], []).append(r["grade"]["pass"])
    print("  by group:  " + "  ".join(f"{t} {sum(v) / len(v):.0%} (n={len(v)})" for t, v in sorted(by_tag.items())))
    total = sum(cost(r.get("model"), r.get("usage")) + cost(r.get("judge_model"), r.get("judge_usage")) for r in rows)
    if total:
        print(f"  cost: ${total:.3f} total, ${total / len(rows):.4f} per conversation (incl. judge)")


if __name__ == "__main__":
    main()
