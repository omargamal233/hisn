import glob, os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.parser import parse_pdf
from app.chunker import chunk_pages
from app.text_clean import clean_text

files = sorted(glob.glob("data/raw/*.pdf") + glob.glob("data/synthetic/*.pdf"))
with open("check_output.txt", "w", encoding="utf-8") as out:
    for i, f in enumerate(files):
        pages = [
            {**page, "text": clean_text(page["text"])}
            for page in parse_pdf(f)
        ]
        chunks = chunk_pages(pages, i + 1)
        lens = [len(c["text"]) for c in chunks]
        line = f"{os.path.basename(f)} | pages {len(pages)} | chunks {len(chunks)} | min/max {min(lens, default=0)}/{max(lens, default=0)}"
        print(line)
        out.write(line + "\n")
        for c in chunks[:2]:
            out.write(f"  [p{c['page']} {c['lang']}] {c['text'][:300]}\n")
