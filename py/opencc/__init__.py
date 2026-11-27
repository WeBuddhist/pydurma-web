"""
Stand-in for OpenCC in the browser (Pyodide can't load its C library).

Pydurma's ChineseNormalizer converts one character at a time, so a table of
single-character conversions, made with the real OpenCC by web/build.py, gives
the same result. (Real OpenCC also converts multi-character phrases; this
stand-in doesn't.)
"""
import json
from pathlib import Path

_TABLES = json.loads((Path(__file__).parent / "tables.json").read_text(encoding="utf-8"))


class OpenCC:
    def __init__(self, config="t2s"):
        config = config[:-5] if config.endswith(".json") else config
        if config not in _TABLES:
            raise ValueError(f"OpenCC config not available in the browser version: {config}")
        self.table = _TABLES[config]

    def convert(self, text):
        return "".join(self.table.get(c, c) for c in text)
