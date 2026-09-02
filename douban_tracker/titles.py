"""标题解析工具."""
import re

_YEAR = re.compile(r"\s*\((\d{4})\)\s*$")
_LATIN_WORD = re.compile(r"[A-Za-z]{2,}")

_HAN_START, _HAN_END = ord("\u4e00"), ord("\u9fff")

def clean(s: str) -> str:
    return re.sub(r"[\u200e\u200f\ufeff\u200b]", "", s or "").strip()

def is_latin_text(s: str) -> bool:
    return bool(s) and bool(_LATIN_WORD.search(s))

def split_subject_title(title: str):
    """'奥德赛 The Odyssey (2026)' -> ('奥德赛','The Odyssey',2026);
    '寄生虫 기생충 (2019)' -> ('寄生虫','기생충',2019)."""
    t = clean(title)
    m = _YEAR.search(t)
    year = int(m.group(1)) if m else None
    if m:
        t = t[: m.start()]
    t = t.strip()
    i, n = 0, len(t)
    while i < n:
        cp = ord(t[i])
        if _HAN_START <= cp <= _HAN_END or t[i] in "\u00b7 ":
            i += 1
        else:
            break
    zh = t[:i].strip().strip("\u00b7").strip()
    orig = t[i:].strip()
    return (zh or t), orig, year
