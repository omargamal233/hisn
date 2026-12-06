"""Command-line Q&A for early testing: search -> answer."""
import argparse
import sys
from app.retrieval import search
from app.llm import answer


def main() -> None:
    ap = argparse.ArgumentParser(description="Ask Hisn a question")
    ap.add_argument("question", nargs="?", help="the question (or use --qfile)")
    ap.add_argument("--qfile", help="read the question from a UTF-8 text file")
    ap.add_argument("--tenant", type=int, required=True, help="tenant id")
    ap.add_argument("--groups", required=True, help="comma-separated group ids, e.g. 1,2")
    ap.add_argument("-k", type=int, default=5)
    ap.add_argument("--no-llm", action="store_true", help="show retrieval only")
    ap.add_argument("--out", help="also write the output to this UTF-8 file")
    args = ap.parse_args()

    if args.qfile:
        with open(args.qfile, encoding="utf-8") as f:
            question = f.read().strip()
    elif args.question:
        question = args.question
    else:
        ap.error("give a question or --qfile")

    group_ids = [int(g) for g in args.groups.split(",") if g.strip()]

    lines = []
    def emit(s: str = "") -> None:
        lines.append(s)
        try:
            print(s)
        except UnicodeEncodeError:
            print(s.encode("utf-8", errors="replace").decode("utf-8", errors="replace"))

    emit(f"QUESTION: {question}")
    emit(f"tenant={args.tenant} groups={group_ids} k={args.k}")
    emit("-" * 80)

    chunks = search(question, args.tenant, group_ids, k=args.k)
    emit(f"RETRIEVED {len(chunks)} chunks")
    for i, c in enumerate(chunks, start=1):
        preview = c["text"][:150].replace("\n", " ")
        emit(f"{i}. score={c['score']:.4f} | {c['filename']} | p.{c['page']} | {c['lang']}")
        emit(f"   {preview}")

    if not args.no_llm:
        emit("-" * 80)
        if not chunks:
            emit("No chunks returned, so the LLM is not called.")
        else:
            result = answer(question, chunks)
            emit(f"FOUND: {result['found']}")
            emit(f"ANSWER: {result['answer']}")
            emit("CITATIONS:")
            for c in result["citations"]:
                emit(f"  - {c['title']} | {c['filename']} | p.{c['page']} (chunk {c['chunk_id']})")
            emit(f"USAGE: {result['usage']}")
            if result.get("error"):
                emit(f"ERROR: {result['error']}")

    if args.out:
        with open(args.out, "w", encoding="utf-8") as f:
            f.write("\n".join(lines) + "\n")


if __name__ == "__main__":
    sys.exit(main())