"""Evaluate generated answers with RAGAS using the project's question set.

Run from the project root with the HISN database, local embedding model, and
Groq credentials configured. Scores are written without storing question text,
answers, or retrieved passages in the result files.
"""

from __future__ import annotations

import argparse
import asyncio
import csv
import json
import math
import os
import re
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from statistics import fmean
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

QUESTION_PATH = PROJECT_ROOT / "data" / "eval" / "questions.json"
DEFAULT_OUTPUT_DIR = PROJECT_ROOT / "eval" / "results"
DEFAULT_K = 5

# The answerable question pairs are scoped to their corresponding data groups.
PAIR_SCOPES: dict[str, tuple[str, str]] = {
    "la": ("A", "HR"),
    "cy": ("A", "Compliance"),
    "co": ("B", "Consumer Affairs"),
}
# No-answer probes run against the closest available topic group.
NO_ANSWER_SCOPES: dict[str, tuple[str, str]] = {
    "na1": ("A", "Compliance"),  # corporate income tax
    "na2": ("A", "Compliance"),  # GDPR
    "na3": ("A", "HR"),          # Saudi minimum wage
    "na4": ("B", "Consumer Affairs"),  # trademark registration
}


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--limit", type=int, help="Evaluate only the first N questions.")
    parser.add_argument("--k", type=int, default=DEFAULT_K, help=f"Retrieved passages per question (default: {DEFAULT_K}).")
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    return parser.parse_args()


def scope_for(item: dict[str, Any]) -> tuple[str, str]:
    pair = str(item["pair"])
    prefix = pair.split("_", 1)[0]
    scope = PAIR_SCOPES.get(prefix) or NO_ANSWER_SCOPES.get(prefix)
    if scope is None:
        raise ValueError(f"No evaluation scope configured for pair {pair!r}.")
    return scope


def resolve_scope(tenant_name: str, group_name: str) -> tuple[int, int]:
    from app.db import get_conn

    with get_conn() as conn:
        row = conn.execute(
            """
            SELECT t.id, g.id
            FROM tenants AS t
            JOIN groups AS g ON g.tenant_id = t.id
            WHERE t.name = %s AND g.name = %s
            """,
            (tenant_name, group_name),
        ).fetchone()
    if row is None:
        raise RuntimeError(
            f"No tenant/group found for tenant={tenant_name!r}, group={group_name!r}; "
            "seed the database and ingest the evaluation documents first."
        )
    return int(row[0]), int(row[1])


def _finite(value: Any) -> float | None:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def _mean(rows: list[dict[str, Any]], metric: str) -> float | None:
    values = [value for row in rows if (value := _finite(row.get(metric))) is not None]
    return fmean(values) if values else None


def _write_csv(path: Path, rows: list[dict[str, Any]], fields: list[str]) -> None:
    with path.open("w", encoding="utf-8-sig", newline="") as output:
        writer = csv.DictWriter(output, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def _exception_chain(exc: Exception) -> list[Exception]:
    """Include provider errors wrapped by Instructor or another client layer."""
    pending = [exc]
    found: list[Exception] = []
    seen: set[int] = set()
    while pending:
        current = pending.pop()
        if id(current) in seen:
            continue
        seen.add(id(current))
        found.append(current)
        pending.extend(
            child for child in (
                getattr(current, "__cause__", None),
                getattr(current, "__context__", None),
                getattr(current, "last_exception", None),
            )
            if isinstance(child, Exception)
        )
        pending.extend(
            attempt.exception
            for attempt in (getattr(current, "failed_attempts", None) or [])
            if isinstance(getattr(attempt, "exception", None), Exception)
        )
    return found


def _is_rate_limit_error(exc: Exception) -> bool:
    for candidate in _exception_chain(exc):
        response = getattr(candidate, "response", None)
        if (
            getattr(candidate, "status_code", None) == 429
            or getattr(response, "status_code", None) == 429
            or type(candidate).__name__ == "RateLimitError"
        ):
            return True
        message = str(candidate).lower()
        if "429" in message and "rate limit" in message:
            return True
    return False


def _retry_delay_seconds(exc: Exception, attempt: int) -> float:
    """Use Groq's retry hints when present; otherwise apply capped backoff."""
    candidates = _exception_chain(exc)
    for candidate in candidates:
        response = getattr(candidate, "response", None)
        headers = getattr(response, "headers", {}) or {}
        for name in ("retry-after-ms", "retry-after", "x-ratelimit-reset-tokens"):
            value = headers.get(name)
            if value is None:
                continue
            if name == "x-ratelimit-reset-tokens":
                parts = re.findall(r"(\d+(?:\.\d+)?)(ms|m|s)", str(value), re.I)
                if parts:
                    factors = {"ms": 0.001, "s": 1.0, "m": 60.0}
                    delay = sum(float(number) * factors[unit.lower()] for number, unit in parts)
                    return max(1.0, delay)
            match = re.search(r"\d+(?:\.\d+)?", str(value))
            if match:
                delay = float(match.group())
                if name == "retry-after-ms":
                    delay /= 1000
                return max(1.0, delay)

    message = "\n".join(str(candidate) for candidate in candidates)
    duration = re.search(
        r"try again in\s+((?:\d+(?:\.\d+)?(?:milliseconds|millisecond|ms|minutes|minute|mins|min|m|seconds|second|secs|sec|s|hours|hour|h)\s*)+)",
        message,
        re.I,
    )
    if duration:
        parts = re.findall(
            r"(\d+(?:\.\d+)?)(milliseconds|millisecond|ms|minutes|minute|mins|min|m|seconds|second|secs|sec|s|hours|hour|h)",
            duration.group(1),
            re.I,
        )
        factors = {"ms": 0.001, "s": 1.0, "m": 60.0, "h": 3600.0}
        delay = 0.0
        for number, unit in parts:
            unit = unit.lower()
            factor = factors[
                "ms" if unit.startswith("milli") or unit == "ms"
                else "m" if unit.startswith("m")
                else "h" if unit.startswith("h")
                else "s"
            ]
            delay += float(number) * factor
        return max(1.0, delay)

    return min(60.0, 10.0 * (2 ** attempt))


def main() -> None:
    args = parse_args()
    if args.k < 1 or args.k > 10:
        raise ValueError("--k must be between 1 and 10.")
    if args.limit is not None and args.limit < 1:
        raise ValueError("--limit must be positive.")

    questions = json.loads(QUESTION_PATH.read_text(encoding="utf-8-sig"))
    if not isinstance(questions, list) or not questions:
        raise ValueError(f"No questions found in {QUESTION_PATH}.")
    if args.limit is not None:
        questions = questions[: args.limit]

    # Import the application only after parsing arguments so --help works
    # without loading the local embedding model or requiring API credentials.
    from app.embedder import embed
    from app.pii import redact_texts
    from app.llm import MODEL, answer
    from app.retrieval import search
    from openai import AsyncOpenAI
    from ragas.embeddings.base import BaseRagasEmbedding
    from ragas.llms import llm_factory
    from ragas.metrics.collections import AnswerRelevancy, Faithfulness

    class HisnEmbeddings(BaseRagasEmbedding):
        """Adapt the same local BGE model used by retrieval for RAGAS scoring."""

        def __init__(self) -> None:
            super().__init__()

        def embed_text(self, text: str, **kwargs: Any) -> list[float]:
            return embed([text])[0]

        async def aembed_text(self, text: str, **kwargs: Any) -> list[float]:
            return (await asyncio.to_thread(embed, [text]))[0]

        def embed_texts(self, texts: list[str], **kwargs: Any) -> list[list[float]]:
            return embed(texts)

        async def aembed_texts(self, texts: list[str], **kwargs: Any) -> list[list[float]]:
            return await asyncio.to_thread(embed, texts)

    # app.llm loads .env before this point. RAGAS v0.4 collection metrics need
    # its Instructor-backed LLM interface, rather than LangChain wrappers.
    groq_api_key = os.getenv("GROQ_API_KEY") or os.getenv("LLM_API_KEY")
    if not groq_api_key:
        raise RuntimeError("Set GROQ_API_KEY in .env to run RAGAS judging.")
    evaluator_client = AsyncOpenAI(
        api_key=groq_api_key,
        base_url="https://api.groq.com/openai/v1",
        # The runner applies provider-aware backoff around each judge call.
        max_retries=0,
        timeout=180,
    )
    evaluator_model = os.getenv("RAGAS_MODEL", "openai/gpt-oss-20b")
    evaluator_llm = llm_factory(
        model=evaluator_model,
        provider="groq",
        client=evaluator_client,
        max_tokens=512,
    )
    evaluator_embeddings = HisnEmbeddings()
    faithfulness_metric = Faithfulness(llm=evaluator_llm)
    answer_relevancy_metric = AnswerRelevancy(
        llm=evaluator_llm,
        embeddings=evaluator_embeddings,
        strictness=1,
    )

    scope_cache: dict[tuple[str, str], tuple[int, int]] = {}
    eval_samples: list[dict[str, Any]] = []
    answerable_rows: list[dict[str, Any]] = []
    no_answer_rows: list[dict[str, Any]] = []

    for item in questions:
        tenant_name, group_name = scope_for(item)
        scope = (tenant_name, group_name)
        if scope not in scope_cache:
            scope_cache[scope] = resolve_scope(*scope)
        tenant_id, group_id = scope_cache[scope]

        chunks = search(item["question"], tenant_id, [group_id], args.k)
        if chunks:
            for attempt in range(9):
                try:
                    result = answer(item["question"], chunks)
                    break
                except Exception as exc:
                    if not _is_rate_limit_error(exc) or attempt == 8:
                        raise
                    delay = _retry_delay_seconds(exc, attempt)
                    print(f"Groq rate limit during answer generation; retrying in {delay:.1f}s.")
                    time.sleep(delay)
        else:
            result = {
                "found": False,
                "answer": (
                    "لم أجد هذه المعلومة في المستندات المتاحة."
                    if item["lang"] == "ar"
                    else "I couldn't find that information in the available documents."
                ),
                "citations": [],
            }
        row = {
            "id": item["id"],
            "language": item["lang"],
            "scope": f"{tenant_name}/{group_name}",
            "answerable": item["type"] == "answerable",
            "found": bool(result.get("found")),
            "citation_count": len(result.get("citations", [])),
        }

        if row["answerable"]:
            contexts = [chunk["text"] for chunk in chunks]
            evaluator_fields, _restore_map = redact_texts(
                [
                    item["question"],
                    result["answer"],
                    *contexts,
                    item["reference_answer"],
                ]
            )
            eval_samples.append(
                {
                    "user_input": evaluator_fields[0],
                    "response": evaluator_fields[1],
                    "retrieved_contexts": evaluator_fields[2:-1],
                }
            )
            answerable_rows.append(row)
        else:
            row["correct_abstention"] = not row["found"] and row["citation_count"] == 0
            no_answer_rows.append(row)

    if not eval_samples:
        raise ValueError("The selected questions contain no answerable RAGAS samples.")

    print(
        f"Preparing RAGAS: answerable={len(eval_samples)}, "
        f"no-answer probes={len(no_answer_rows)}, k={args.k}, "
        f"judge={evaluator_model}. "
        "The answerable samples require LLM-as-judge calls."
    )
    async def score_samples() -> None:
        async def score_with_backoff(metric: Any, **kwargs: Any) -> Any:
            for attempt in range(9):
                try:
                    return await metric.ascore(**kwargs)
                except Exception as exc:
                    if not _is_rate_limit_error(exc) or attempt == 8:
                        raise
                    delay = _retry_delay_seconds(exc, attempt)
                    print(f"Groq rate limit during RAGAS scoring; retrying in {delay:.1f}s.")
                    await asyncio.sleep(delay)

        # Score serially and pause on 429s so requests stay within TPM limits.
        for index, (row, sample) in enumerate(
            zip(answerable_rows, eval_samples, strict=True),
            start=1,
        ):
            print(f"Scoring RAGAS sample {index}/{len(eval_samples)}: {row['id']}")
            if sample["retrieved_contexts"]:
                faithfulness = await score_with_backoff(
                    faithfulness_metric,
                    user_input=sample["user_input"],
                    response=sample["response"],
                    retrieved_contexts=sample["retrieved_contexts"],
                )
                row["faithfulness"] = _finite(faithfulness.value)
            else:
                row["faithfulness"] = None

            relevancy = await score_with_backoff(
                answer_relevancy_metric,
                user_input=sample["user_input"],
                response=sample["response"],
            )
            row["answer_relevancy"] = _finite(relevancy.value)

    asyncio.run(score_samples())

    metrics_by_language = {}
    for language in ("ar", "en"):
        subset = [row for row in answerable_rows if row["language"] == language]
        metrics_by_language[language] = {
            "n": len(subset),
            "faithfulness": _mean(subset, "faithfulness"),
            "answer_relevancy": _mean(subset, "answer_relevancy"),
        }

    run_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    args.output_dir.mkdir(parents=True, exist_ok=True)
    report = {
        "run_id": run_id,
        "dataset": str(QUESTION_PATH.relative_to(PROJECT_ROOT)),
        "answer_model": MODEL,
        "judge_model": evaluator_model,
        "k": args.k,
        "answerable_count": len(answerable_rows),
        "no_answer_count": len(no_answer_rows),
        "correct_abstentions": sum(row["correct_abstention"] for row in no_answer_rows),
        "abstention_rate": (
            sum(row["correct_abstention"] for row in no_answer_rows) / len(no_answer_rows)
            if no_answer_rows else None
        ),
        "metrics": {
            "all_answerable": {
                "faithfulness": _mean(answerable_rows, "faithfulness"),
                "answer_relevancy": _mean(answerable_rows, "answer_relevancy"),
            },
            "by_language": metrics_by_language,
        },
        "limitations": [
            "RAGAS scores are LLM-judge estimates, not human labels.",
            "No-answer probes are reported as abstention accuracy, not included in answer-quality averages.",
            "Evaluation uses the application's configured answer model and local BGE embeddings.",
        ],
    }
    report_path = args.output_dir / f"ragas-{run_id}.json"
    rows_path = args.output_dir / f"ragas-{run_id}-scores.csv"
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False), encoding="utf-8")
    _write_csv(
        rows_path,
        answerable_rows + no_answer_rows,
        ["id", "language", "scope", "answerable", "found", "citation_count",
         "correct_abstention", "faithfulness", "answer_relevancy"],
    )

    print(f"faithfulness={report['metrics']['all_answerable']['faithfulness']}")
    print(f"answer_relevancy={report['metrics']['all_answerable']['answer_relevancy']}")
    if no_answer_rows:
        print(
            f"correct abstentions={report['correct_abstentions']}/{len(no_answer_rows)} "
            f"({report['abstention_rate']:.1%})"
        )
    print(f"Saved summary: {report_path}")
    print(f"Saved per-question scores: {rows_path}")


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        main()
    except Exception as exc:
        raise SystemExit(f"RAGAS evaluation failed: {exc}") from None
