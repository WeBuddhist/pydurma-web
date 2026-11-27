"""
Builds the Pydurma web page into a folder that can be served as is (GitHub Pages).

The page runs Pydurma in the browser with Pyodide. This script copies site/ and
bundles, in pydurma.zip:
  - the Pydurma package (from a checkout of https://github.com/WeBuddhist/Pydurma)
  - py/pydurma_web.py, the entry point used by the page
  - stand-ins for the two libraries Pyodide can't load (C/C++ extensions):
    fast_diff_match_patch (-> the pure-Python diff-match-patch, also bundled)
    and opencc (-> conversion tables made here with the real OpenCC)
  - py/exports_fallback/, temporary copies of the TEI and CollateX serializers

Needs opencc and pip (for diff-match-patch) where it runs.

usage: python build.py [--pydurma PATH_TO_src/Pydurma] [OUTPUT_DIR]
       (defaults: ../Pydurma/src/Pydurma and _site)
"""
import argparse
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DIFF_MATCH_PATCH = "diff-match-patch==20241021"


def add_tree(zf: zipfile.ZipFile, folder: Path, prefix: str):
    for path in sorted(folder.rglob("*")):
        if path.is_file() and "__pycache__" not in path.parts and path.suffix != ".pyc":
            zf.write(path, f"{prefix}/{path.relative_to(folder).as_posix()}")


def main():
    parser = argparse.ArgumentParser(description="Build the Pydurma web page.")
    parser.add_argument("output", nargs="?", default=str(ROOT / "_site"))
    parser.add_argument("--pydurma", default=str(ROOT.parent / "Pydurma" / "src" / "Pydurma"),
                        help="the Pydurma package folder (src/Pydurma in a checkout of WeBuddhist/Pydurma)")
    args = parser.parse_args()
    pydurma = Path(args.pydurma)
    if not (pydurma / "__init__.py").exists():
        sys.exit(f"Pydurma not found at {pydurma} (use --pydurma)")

    out = Path(args.output)
    if out.exists():
        shutil.rmtree(out)
    shutil.copytree(ROOT / "site", out)

    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        tables = tmp / "tables.json"
        subprocess.run([sys.executable, "-I", str(ROOT / "make_opencc_tables.py"), str(tables)], check=True)
        subprocess.run([sys.executable, "-m", "pip", "install", "--quiet", "--no-deps", "--target",
                        str(tmp / "dmp"), DIFF_MATCH_PATCH], check=True)

        with zipfile.ZipFile(out / "pydurma.zip", "w", zipfile.ZIP_DEFLATED) as zf:
            add_tree(zf, pydurma, "Pydurma")
            add_tree(zf, tmp / "dmp" / "diff_match_patch", "diff_match_patch")
            add_tree(zf, ROOT / "py" / "exports_fallback", "exports_fallback")
            zf.write(ROOT / "py" / "pydurma_web.py", "pydurma_web.py")
            zf.write(ROOT / "py" / "fast_diff_match_patch.py", "fast_diff_match_patch.py")
            zf.write(ROOT / "py" / "opencc" / "__init__.py", "opencc/__init__.py")
            zf.write(tables, "opencc/tables.json")
    print(f"built {out} (pydurma.zip: {(out / 'pydurma.zip').stat().st_size // 1024} KB, Pydurma from {pydurma})")


if __name__ == "__main__":
    main()
