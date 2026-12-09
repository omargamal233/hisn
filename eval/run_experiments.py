"""Run safe, reproducible retrieval ablations on the page-aware eval set.

The implemented experiment compares the production query cleaner with an
identity cleaner. Both variants keep the same database, embedding model, tenant
and group filters, quarantined-chunk filter, and gold pages. It reports ranking
curves through Hit@10 and MRR; it does not disable access or prompt guards.
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from statistics import fmean
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

QUESTION_PATH = PROJECT_ROOT / "data" / "eval" / "retrieval_questions.json"
DEFAULT_OUTPUT_DIR = PROJECT_ROOT / "eval" / "results"
MAX_K = 10
HIT_CUTOFFS = (1, 5, 10)
VARIANTS = ("cleaned", "raw")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--limit", type=int, help="Evaluate only the first N questions.")
    parser.add_argument(
        "--variants",
        choices=("both", "cleaned", "raw"),
        default="both",
        help="Run both query-cleaning variants or only one (default: both).",
    )
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    return parser.parse_args()


def gold_rank(results: list[dict[str, Any]], gold_pages: list[dict[str, Any]]) -> int | None:
    gold = {
        (str(page["filename"]), int(page["page"]))
        for page in gold_pages
    }
    for rank, result in enumerate(results, start=1):
        key = (str(result["filename"]), int(result["page"]))
        if key in gold:
            return rank
    return None


def _safe_mean(values: list[float]) -> float | None:
    return fmean(values) if values else None


def metric_summary(rows: list[dict[str, Any]]) -> dict[str, Any]:
    answerable = [row for row in rows if row["answerable"]]
    ranks = [row["gold_rank"] for row in answerable]
    count = len(answerable)
    summary: dict[str, Any] = {"n_answerable": count}
    for cutoff in HIT_CUTOFFS:
        hits = sum(rank is not None and rank <= cutoff for rank in ranks)
        summary[f"hit_at_{cutoff}"] = {
            "hits": hits,
            "total": count,
            "rate": hits / count if count else None,
        }
    summary["mrr"] = _safe_mean([1 / rank if rank else 0.0 for rank in ranks])

    no_answer = [row for row in rows if not row["answerable"]]
    scores = [float(row["top1_score"]) for row in no_answer if row["top1_score"] is not None]
    summary["no_answer_top1_score"] = {
        "n_with_results": len(scores),
        "mean": _safe_mean(scores),
        "min": min(scores) if scores else None,
        "max": max(scores) if scores else None,
    }
    return summary


def retrieve(
    retrieval_module: Any,
    question: str,
    tenant_id: int,
    group_id: int,
    variant: str,
) -> list[dict[str, Any]]:
    """Run the production search, optionally bypassing query cleanup only."""
    if variant == "cleaned":
        return retrieval_module.search(question, tenant_id, [group_id], MAX_K)

    original_clean_text = retrieval_module.clean_text
    try:
        retrieval_module.clean_text = lambda text: text
        return retrieval_module.search(question, tenant_id, [group_id], MAX_K)
    finally:
        retrieval_module.clean_text = original_clean_text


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


def _write_outputs(
    output_dir: Path,
    run_id: str,
    report: dict[str, Any],
    detail_rows: list[dict[str, Any]],
) -> tuple[Path, Path]:
    output_dir.mkdir(parents=True, exist_ok=True)
    json_path = output_dir / f"retrieval-experiments-{run_id}.json"
    csv_path = output_dir / f"retrieval-experiments-{run_id}-rows.csv"
    json_path.write_text(
        json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False),
        encoding="utf-8",
    )
    fields = [
        "variant", "id", "language", "tenant", "group", "answerable",
        "gold_rank", "top1_score", "top1_filename", "top1_page",
    ]
    with csv_path.open("w", encoding="utf-8-sig", newline="") as output:
        writer = csv.DictWriter(output, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(detail_rows)
    return json_path, csv_path


def main() -> None:
    args = parse_args()
    if args.limit is not None and args.limit < 1:
        raise ValueError("--limit must be positive.")

    questions = json.loads(QUESTION_PATH.read_text(encoding="utf-8-sig"))
    if not isinstance(questions, list) or not questions:
        raise ValueError(f"No questions found in {QUESTION_PATH}.")
    if args.limit is not None:
        questions = questions[: args.limit]
    ids = [item["id"] for item in questions]
    if len(ids) != len(set(ids)):
        raise ValueError("Question IDs must be unique.")
    for item in questions:
        for required in ("tenant", "group", "language", "question", "answerable", "gold_pages"):
            if required not in item:
                raise ValueError(f"Question {item.get('id', '<unknown>')} is missing {required!r}.")

    from app import retrieval as retrieval_module

    selected_variants = VARIANTS if args.variants == "both" else (args.variants,)
    scope_cache: dict[tuple[str, str], tuple[int, int]] = {}
    rows_by_variant: dict[str, list[dict[str, Any]]] = {}
    detail_rows: list[dict[str, Any]] = []

    for variant in selected_variants:
        variant_rows = []
        for item in questions:
            scope = (item["tenant"], item["group"])
            if scope not in scope_cache:
                scope_cache[scope] = resolve_scope(*scope)
            tenant_id, group_id = scope_cache[scope]
            results = retrieve(
                retrieval_module,
                item["question"],
                tenant_id,
                group_id,
                variant,
            )
            rank = gold_rank(results, item["gold_pages"]) if item["answerable"] else None
            top = results[0] if results else None
            row = {
                "variant": variant,
                "id": item["id"],
                "language": item["language"],
                "tenant": item["tenant"],
                "group": item["group"],
                "answerable": bool(item["answerable"]),
                "gold_rank": rank,
                "top1_score": float(top["score"]) if top else None,
                "top1_filename": top["filename"] if top else None,
                "top1_page": int(top["page"]) if top else None,
            }
            variant_rows.append(row)
            detail_rows.append(row)
        rows_by_variant[variant] = variant_rows

    metrics: dict[str, Any] = {}
    for variant, rows in rows_by_variant.items():
        metrics[variant] = {
            "all": metric_summary(rows),
            "by_language": {
                language: metric_summary([row for row in rows if row["language"] == language])
                for language in ("ar", "en")
            },
            "by_scope": {
                f"{tenant}/{group}": metric_summary(
                    [row for row in rows if row["tenant"] == tenant and row["group"] == group]
                )
                for tenant, group in sorted({(row["tenant"], row["group"]) for row in rows})
            },
        }

    run_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    report = {
        "run_id": run_id,
        "experiment": "query-cleaning-ablation",
        "dataset": str(QUESTION_PATH.relative_to(PROJECT_ROOT)),
        "retrieval_k": MAX_K,
        "question_count": len(questions),
        "variants": list(selected_variants),
        "metrics": metrics,
        "interpretation": [
            "The cleaned variant uses app.text_clean.clean_text through app.retrieval.search.",
            "The raw variant passes the original query into the same embedder and search SQL.",
            "Tenant/group filters and quarantined-chunk exclusion remain enabled in both variants.",
            "No-answer scores are descriptive only; this run does not choose an abstention threshold.",
        ],
    }
    json_path, csv_path = _write_outputs(args.output_dir, run_id, report, detail_rows)

    print(
        f"Query-cleaning ablation | questions={len(questions)} | "
        f"answerable={sum(bool(item['answerable']) for item in questions)} | k={MAX_K}"
    )
    for variant, variant_metrics in metrics.items():
        print(f"\n{variant}")
        for language in ("ar", "en", "all"):
            subset = variant_metrics["all"] if language == "all" else variant_metrics["by_language"][language]
            values = " | ".join(
                f"Hit@{cutoff}={subset[f'hit_at_{cutoff}']['rate']:.1%}"
                if subset[f"hit_at_{cutoff}"]["rate"] is not None
                else f"Hit@{cutoff}=n/a"
                for cutoff in HIT_CUTOFFS
            )
            mrr = subset["mrr"]
            print(f"  {language}: {values} | MRR={mrr:.4f}" if mrr is not None else f"  {language}: {values} | MRR=n/a")
        no_answer = variant_metrics["all"]["no_answer_top1_score"]
        if no_answer["mean"] is not None:
            print(
                f"  no-answer top1 score: n={no_answer['n_with_results']} "
                f"mean={no_answer['mean']:.4f} min={no_answer['min']:.4f} max={no_answer['max']:.4f}"
            )
    print(f"\nSaved summary: {json_path}")
    print(f"Saved per-question rows: {csv_path}")


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        main()
    except Exception as exc:
        raise SystemExit(f"Experiment run failed: {exc}") from None
