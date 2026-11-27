"""
Writes the single-character conversion tables used by the OpenCC stand-in
(py/opencc/), with the real OpenCC library. It is kept out of py/ so that
"import opencc" finds the real library, not the stand-in.

usage: python make_opencc_tables.py OUTPUT.json
"""
import json
import sys

import opencc

CONFIGS = ["hk2t", "tw2t", "jp2t", "t2s", "s2t"]
RANGES = [(0x2E80, 0xFFFF), (0x20000, 0x323AF)]   # CJK blocks, incl. compatibility forms and extensions


def main():
    tables = {}
    for config in CONFIGS:
        converter = opencc.OpenCC(config)
        table = {}
        for start, end in RANGES:
            for cp in range(start, end + 1):
                c = chr(cp)
                if 0xD800 <= cp <= 0xDFFF:
                    continue
                converted = converter.convert(c)
                if converted != c:
                    table[c] = converted
        tables[config] = table
        print(f"{config}: {len(table)} characters", file=sys.stderr)
    with open(sys.argv[1], "w", encoding="utf-8") as f:
        json.dump(tables, f, ensure_ascii=False, separators=(",", ":"))


if __name__ == "__main__":
    main()
