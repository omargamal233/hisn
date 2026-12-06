"""PDF -> list of {page, text} using PyMuPDF. Day 1."""

import pymupdf

MIN_CHARS = 20


def parse_pdf(pdf_path: str) -> list[dict]:
    pages = []
    with pymupdf.open(pdf_path) as doc:
        for i, page in enumerate(doc):
            text = page.get_text()
            if len(text) < MIN_CHARS:
                print(f"warning: {pdf_path} page {i + 1} has almost no text (scanned?)")
                continue
            pages.append({"page": i + 1, "text": text})
    return pages
