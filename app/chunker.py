"""Split page text into ~500-token chunks that keep document id and page number. Day 1."""
import re
from langchain_text_splitters import RecursiveCharacterTextSplitter

CHUNK_SIZE = 2000     
CHUNK_OVERLAP = 200
MIN_CHARS = 50

_splitter = RecursiveCharacterTextSplitter(
    chunk_size=CHUNK_SIZE,
    chunk_overlap=CHUNK_OVERLAP,
    length_function=len,
    separators=["\n\n", "\n", ". ", "؟ ", "؛ ", "، ", " ", ""],
)

def _join_lines(text: str) -> str:
    # single newlines are printed line ends; keep only blank lines as paragraph breaks
    return re.sub(r"(?<!\n)\n(?!\n)", " ", text)

def _lang(text: str) -> str:
    ar = len(re.findall(r"[\u0621-\u064A]", text))
    return "ar" if ar > 0.5 * max(1, len(text.replace(" ", ""))) else "en"

def chunk_text(text: str) -> list[str]:
    return _splitter.split_text(_join_lines(text))

def chunk_pages(pages: list[dict], doc_id: int) -> list[dict]:
    chunks = []
    for p in pages:
        for piece in chunk_text(p["text"]):
            if len(piece) < MIN_CHARS:
                continue
            chunks.append({
                "doc_id": doc_id,
                "page": p["page"],
                "chunk_index": len(chunks),
                "text": piece,
                "lang": _lang(piece),
            })
    return chunks