"""Blue/green skin for the free (BOLTs) panel. The paid panel is black and gold; the free panel is the same pages in blue and green.
Applied on the fly to /static css and js in free mode, so there is one source of truth and no second copy of every file."""
import re

_HEX = {"5a4313":"0b4f6e","8a6a1f":"0b6b8a","b8892a":"0891b2","d9a93f":"22b8cf","fff3c9":"e0faff","6e5416":"0b6b52","d9d1c0":"c3d0e0","cbbf9f":"a9bdd3","cfc7b8":"b8c6d8",  # gold -> blue/green, warm greys -> cool greys
    "e8b84a": "38bdf8", "f7e2a4": "b9ecfb", "a97c1e": "10b981", "ffd866": "7dd3fc", "f5b942": "38bdf8", "fbbf24": "34d399",
    "8d867a": "8794a8", "8f887a": "8794a8", "6d675c": "5d6a7c", "5b564b": "4c5868", "f3ece0": "e6eef7",
    "080705": "05080b", "0d0b07": "0a0e13", "16130b": "111821", "050403": "04070a", "1b1812": "151d28", "17130a": "0f1620", "0b0905": "070b10", "0a0804": "06090c",
}
_RGBA = [(re.compile(r"rgba\(\s*232\s*,\s*184\s*,\s*74\s*,"), "rgba(56,189,248,"), (re.compile(r"rgba\(\s*169\s*,\s*124\s*,\s*30\s*,"), "rgba(16,185,129,")]
_HEXRE = re.compile(r"#([0-9a-fA-F]{6})\b")
_cache = {}

def convert(text):
    t = _HEXRE.sub(lambda m: "#" + _HEX.get(m.group(1).lower(), m.group(1)), text)
    for rx, rep in _RGBA: t = rx.sub(rep, t)
    return t

def themed(path, raw, mtime):
    k = (path, mtime, len(raw)); v = _cache.get(k)
    if v is None:
        if len(_cache) > 64: _cache.clear()
        v = _cache[k] = convert(raw.decode("utf-8")).encode("utf-8")
    return v
