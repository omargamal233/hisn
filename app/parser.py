"""PDF -> list of {page, text} using PyMuPDF. Day 1."""

import pymupdf
from app.text_clean import normalize_arabic

MIN_CHARS = 20


def parse_pdf(pdf_path: str, aggressive: bool = False) -> list[dict]:
    pages = []
    with pymupdf.open(pdf_path) as doc:
        for i, page in enumerate(doc):
            text = normalize_arabic(page.get_text(), aggressive=aggressive)
            if len(text) < MIN_CHARS:
                print(f"warning: {pdf_path} page {i + 1} has almost no text (scanned?)")
                continue
            pages.append({"page": i + 1, "text": text})
    return pages