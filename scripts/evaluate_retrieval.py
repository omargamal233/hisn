"""Page-aware bilingual retrieval evaluation for the Hisn project."""
import json
import sys
from pathlib import Path
from statistics import mean

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from app.db import get_conn
from app.retrieval import search

QUESTION_PATH = PROJECT_ROOT / "data" / "eval" / "retrieval_questions.json"
K = 5
TRACE_IDS = {"labor-ar-contract-end", "cyber-ar-access", "consumer-ar-invoice"}


def resolve_scope(tenant_name: str, group_name: str) -> tuple[int, int]:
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
            f"No tenant/group found for tenant={tenant_name!r}, group={group_name!r}. "
            "Check that the database is seeded and the manifest has been ingested."
        )
    return row[0], row[1]


def gold_rank(results: list[dict], gold_pages: list[dict]) -> int | None:
    gold = {(item["filename"], int(item["page"])) for item in gold_pages}
    return next(
        (
            rank
            for rank, result in enumerate(results, start=1)
            if (result["filename"], int(result["page"])) in gold
        ),
        None,
    )


def format_metrics(rows: list[dict]) -> tuple[int, int, float]:
    ranks = [row["gold_rank"] for row in rows]
    hit1 = sum(rank == 1 for rank in ranks)
    hitk = sum(rank is not None and rank <= K for rank in ranks)
    mrr = mean((1 / rank) if rank is not None else 0.0 for rank in ranks) if ranks else 0.0
    return hit1, hitk, mrr


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    questions = json.loads(QUESTION_PATH.read_text(encoding="utf-8-sig"))
    if len(questions) != 40:
        raise ValueError(f"Expected 40 questions, found {len(questions)}")
    ids = [item["id"] for item in questions]
    if len(set(ids)) != len(ids):
        raise ValueError("Question IDs must be unique.")

    scope_cache: dict[tuple[str, str], tuple[int, int]] = {}
    rows = []
    for item in questions:
        scope = (item["tenant"], item["group"])
        if scope not in scope_cache:
            scope_cache[scope] = resolve_scope(*scope)
        tenant_id, group_id = scope_cache[scope]
        results = search(item["question"], tenant_id, [group_id], K)
        trace_question = item.get("trace_question", item["question"])
        trace_results = (
            search(trace_question, tenant_id, [group_id], K)
            if item["id"] in TRACE_IDS and trace_question != item["question"]
            else results
        )
        rank = gold_rank(results, item["gold_pages"]) if item["answerable"] else None
        rows.append(
            {**item, "results": results, "trace_results": trace_results, "gold_rank": rank}
        )

    answerable = [row for row in rows if row["answerable"]]
    unanswerable = [row for row in rows if not row["answerable"]]

    print(f"Page-level retrieval | questions={len(rows)} | answerable={len(answerable)} "
          f"| unanswerable={len(unanswerable)} | k={K}")
    print("-" * 124)
    print(f"{'ID':<31} {'LANG':<5} {'TYPE':<7} {'GOLD RANK':>9} {'TOP1 SCORE':>10}  {'TOP1 DOCUMENT':<43} PAGE")
    print("-" * 124)
    for row in rows:
        top = row["results"][0] if row["results"] else None
        score = f"{float(top['score']):.4f}" if top else "-"
        gold_rank_text = str(row["gold_rank"] or "-") if row["answerable"] else "n/a"
        document = (top["filename"][:41] if top else "No results")
        page = str(top["page"]) if top else "-"
        kind = "answerable" if row["answerable"] else "no-answer"
        print(f"{row['id']:<31} {row['language']:<5} {kind:<7} "
              f"{gold_rank_text:>9} {score:>10}  {document:<43} {page}")

    print("\nANSWERABLE METRICS (gold = any listed filename/page pair)")
    for language in ("ar", "en"):
        subset = [row for row in answerable if row["language"] == language]
        hit1, hitk, mrr = format_metrics(subset)
        print(
            f"{language}: n={len(subset)} | Hit@1={hit1}/{len(subset)} "
            f"({hit1 / len(subset):.1%}) | Hit@{K}={hitk}/{len(subset)} "
            f"({hitk / len(subset):.1%}) | MRR={mrr:.4f}"
        )
    hit1, hitk, mrr = format_metrics(answerable)
    print(
        f"all answerable: n={len(answerable)} | Hit@1={hit1}/{len(answerable)} "
        f"({hit1 / len(answerable):.1%}) | Hit@{K}={hitk}/{len(answerable)} "
        f"({hitk / len(answerable):.1%}) | MRR={mrr:.4f}"
    )

    print("\nUNANSWERABLE TOP-1 SCORE DISTRIBUTION (no threshold applied)")
    for language in ("ar", "en"):
        subset = [row for row in unanswerable if row["language"] == language]
        scores = [
            float(row["results"][0]["score"])
            for row in subset
            if row["results"]
        ]
        print(
            f"{language}: n={len(scores)} | mean={mean(scores):.4f} "
            f"| min={min(scores):.4f} | max={max(scores):.4f}"
            if scores else f"{language}: n=0 results"
        )

    print("\nARABIC CASES: TOP-5 CHUNKS")
    for row in rows:
        if row["id"] not in TRACE_IDS:
            continue
        trace_question = row.get("trace_question", row["question"])
        print(f"\n{row['id']} | {trace_question}")
        for rank, result in enumerate(row["trace_results"], start=1):
            score = float(result["score"])
            print(
                f"  {rank}. {result['filename']} | lang={result['lang']} "
                f"| page={result['page']} | score={score:.4f}"
            )
            preview = " ".join(result["text"].split())[:280]
            print(f"     {preview}")

    print("\nNo similarity threshold is configured. Tune one only after reviewing "
          "answerable and unanswerable score distributions.")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        raise SystemExit(
            f"Could not run retrieval evaluation: {exc}\n"
            "Check database availability, then run from the project folder."
        ) from None
