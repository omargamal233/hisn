import re
import unicodedata

# Persian/Urdu letter forms -> standard Arabic letters
_CHAR_MAP = {
    0x06CC: "\u064A",  # ی -> ي
    0x06BE: "\u0647",  # ھ -> ه
    0x06A9: "\u0643",  # ک -> ك
}
# Arabic-Indic (U+0660..0669) and Persian (U+06F0..06F9) digits -> 0-9
for _i in range(10):
    _CHAR_MAP[0x0660 + _i] = ord(str(_i))
    _CHAR_MAP[0x06F0 + _i] = ord(str(_i))
_CHAR_TABLE = str.maketrans(_CHAR_MAP)

# Optional, more aggressive unification (use on documents AND questions)
_AGGRESSIVE_MAP = str.maketrans({
    0x0623: "\u0627", 0x0625: "\u0627", 0x0622: "\u0627", 0x0671: "\u0627",  # أ إ آ ٱ -> ا
    0x0649: "\u064A",  # ى -> ي
    0x0629: "\u0647",  # ة -> ه
})

_DIACRITICS = "\u064B-\u065F\u0670"
_RE_SPACE_BEFORE_DIAC = re.compile(rf"\s+([{_DIACRITICS}])")
_RE_SPACE_AFTER_DIAC = re.compile(r"([\u064E\u064F\u0650])\s+")  # fatha, damma, kasra only
_RE_DIACRITICS = re.compile(rf"[{_DIACRITICS}]")
_AR = "\u0621-\u064A"  # Arabic letter range
_RE_ARTICLE_HEADING = re.compile(rf"(?m)^[ \t]*(\d+)[ \t]+(\u0627\u0644\u0645\u0627\u062F\u0629)(?![{_AR}])")


# swapped lam-alef-hamza at word start: "األشخاص" -> "الأشخاص"
_RE_SWAPPED_HAMZA = re.compile("\u0627([\u0623\u0625\u0622])\u0644")
# standalone "ال" is really "لا" (the definite article is always attached)
_RE_STANDALONE_AL = re.compile(rf"(?<![{_AR}])\u0627\u0644(?![{_AR}])")
# "وال" / "فال" standing alone -> "ولا" / "فلا"
_RE_PREFIX_AL = re.compile(rf"(?<![{_AR}])([\u0648\u0641])\u0627\u0644(?![{_AR}])")


def normalize_arabic(text: str, aggressive: bool = False) -> str:
    # 1. presentation forms (ﺍﻟﺘﻰ) -> normal letters; also fixes lam-alef ligature codepoints
    text = unicodedata.normalize("NFKC", text)

    # 2. Persian letters and digits
    text = text.translate(_CHAR_TABLE)

    # 3. glue spaces around diacritics, then drop the diacritics
# 3. glue spaces around diacritics, then drop the diacritics
    text = _RE_SPACE_BEFORE_DIAC.sub(r"\1", text)
    text = _RE_SPACE_AFTER_DIAC.sub(r"\1", text)
    text = _RE_DIACRITICS.sub("", text)

    # 4. tatweel
    text = text.replace("\u0640", "")

    # 5. swapped lam-alef repairs
    text = _RE_SWAPPED_HAMZA.sub("\u0627\u0644\\1", text)
    text = _RE_PREFIX_AL.sub("\\1\u0644\u0627", text)
    text = _RE_STANDALONE_AL.sub("\u0644\u0627", text)

    # 6. optional letter unification
    if aggressive:
        text = text.translate(_AGGRESSIVE_MAP)

    text = _RE_ARTICLE_HEADING.sub(r"\2 \1", text)

    # 7. whitespace
    text = re.sub(r"[^\S\n]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()