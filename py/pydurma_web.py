"""
Entry point of the Pydurma web page: collates the editions given on the page
and returns the merged text, the differences and every export format.

The exports are made with Pydurma's own serializers (Pydurma.serializers):
plain text, Markdown with footnotes, CSV, HFML, TEI and CollateX JSON. The Word file is built in
the browser (no pandoc there) from the same footnotes as the Markdown export.
"""
import csv
import io
import re
import time
import unicodedata
from pathlib import Path
from typing import Dict, List

from Pydurma.serializers.csv import CSVSerializer
from Pydurma.serializers.hfml import HFMLSerializer
from Pydurma.serializers.md import MdSerializer
from Pydurma.serializers.plain_text import PlainTextSerializer

# TEI and CollateX JSON export (Pydurma issue #11): from Pydurma when it has them,
# else from the temporary copies in exports_fallback/
try:
    from Pydurma.serializers.collatex_json import CollateXJSONSerializer
    from Pydurma.serializers.tei import TEISerializer
except ImportError:
    from exports_fallback.collatex_json import CollateXJSONSerializer
    from exports_fallback.tei import TEISerializer
from Pydurma.utils.utils import get_top_weight_index, is_diff_token

LANGUAGES = {"bo": "Tibetan", "sa": "Sanskrit", "zh": "Chinese"}
MAX_DIFFERENCES_SHOWN = 3000


def weighted_matrix(lang: str, texts: List[str], options: Dict):
    """Returns the weighted matrix and the normalizer (which says what counts as the same reading)."""
    validity = options.get("validity", True)
    if lang == "zh":
        from Pydurma.zh import collate_chinese
        from Pydurma.zh.normalizer_zh import ChineseNormalizer
        if options.get("mixed_scripts"):
            configs = ["t2s"]
        else:
            configs = ["hk2t", "tw2t"] + (["jp2t"] if options.get("japanese") else [])
        normalizer = ChineseNormalizer(opencc_configs=configs)
        return collate_chinese(texts, normalizer=normalizer, validity_weigher=validity,
                               rare_characters=options.get("rare_characters", True)), normalizer
    if lang == "sa":
        from Pydurma.sa import collate_sanskrit
        from Pydurma.sa.normalizer_sa import SanskritNormalizer
        normalizer = SanskritNormalizer(normalize_b_v=options.get("b_v", False))
        return collate_sanskrit(texts, normalizer=normalizer, validity_weigher=validity), normalizer
    if lang == "bo":
        from Pydurma.bo.normalizer_bo import TibetanNormalizer
        normalizer = TibetanNormalizer()
        return collate_tibetan(texts, normalizer, validity), normalizer
    raise ValueError(f"unknown language: {lang}")


def collate_tibetan(texts: List[str], normalizer, validity: bool):
    """The same steps as collate_chinese / collate_sanskrit, with the Tibetan classes."""
    from Pydurma.aligners.fdmp import FDMPaligner
    from Pydurma.bo.tokenizer_bo import TibetanTokenizer
    from Pydurma.encoder import Encoder
    from Pydurma.weighers.matrix_weigher import TokenMatrixWeigher
    from Pydurma.weighers.token_weigher_normalized_count import NormalizedTokenCountWeigher
    from Pydurma.weighers.token_weigher_valid_bo import ValidBoTokenWeigher

    tokenizer = TibetanTokenizer(Encoder(), normalizer)
    token_strings, token_lists = [], []
    for text in texts:
        token_string, token_list = tokenizer.tokenize(text)
        token_strings.append(token_string)
        token_lists.append(token_list)
    matrix = FDMPaligner().get_alignment_matrix(token_strings, token_lists)
    matrix_weigher = TokenMatrixWeigher()
    matrix_weigher.add_weigher(NormalizedTokenCountWeigher(normalizer), 1)
    if validity:
        matrix_weigher.add_weigher(ValidBoTokenWeigher(), 1)
    return matrix_weigher.get_weight_matrix(matrix)


def clean_name(name: str, i: int) -> str:
    # the footnotes are written "A,B: reading;", so these characters can't be in a name
    name = re.sub(r"[,;:\]\[\s]+", " ", name).strip()
    return name or f"Edition {i + 1}"


DEVANAGARI_RE = re.compile(r"[\u0900-\u097f]")
LATIN_RE = re.compile(r"[A-Za-z\u00c0-\u024f\u1e00-\u1eff]")


def check_editions(lang: str, texts: List[str], names: List[str], options: Dict) -> List[str]:
    """Warnings about the editions that make the merge less reliable, shown on the page."""
    warnings = []
    if len(texts) == 2:
        warnings.append("With 2 editions there is no majority: where they differ, the reading of the "
                        "first edition is kept. Check the differences by hand, or add a third edition.")
    # an edition much shorter than the others (missing passages, a fragment, a failed OCR)
    if lang == "sa":
        # in SLP1, so that Devanagari and IAST editions of the same text have the same length
        from Pydurma.sa.normalizer_sa import SanskritNormalizer
        to_slp1 = SanskritNormalizer(apply_rules=False).to_normalized_slp1
        lengths = [len(re.sub(r"[^A-Za-z~]", "", to_slp1(t).get_string())) for t in texts]
    else:
        lengths = [sum(1 for c in t if unicodedata.category(c)[0] in "LM") for t in texts]
    longest = max(lengths)
    for name, length in zip(names, lengths):
        if longest and length < 0.7 * longest:
            warnings.append(f"“{name}” is much shorter than the longest edition ({100 * length // longest}%). "
                            "Where it is missing text, the merge is less reliable: check those places.")
    if lang == "zh" and not options.get("mixed_scripts"):
        import opencc
        to_simplified, to_traditional = opencc.OpenCC("t2s"), opencc.OpenCC("s2t")
        kinds = {}
        for name, text in zip(names, texts):
            chars = [c for c in text if "\u4e00" <= c <= "\u9fff"]
            traditional = sum(1 for c in chars if to_simplified.convert(c) != c)
            simplified = sum(1 for c in chars if to_traditional.convert(c) != c)
            if simplified >= 3 and simplified > 3 * traditional:
                kinds[name] = "simplified"
            elif traditional >= 3 and traditional > 3 * simplified:
                kinds[name] = "traditional"
        if len(set(kinds.values())) > 1:
            simp = ", ".join(n for n, k in kinds.items() if k == "simplified")
            trad = ", ".join(n for n, k in kinds.items() if k == "traditional")
            warnings.append(f"Some editions are in simplified characters ({simp}) and others in traditional "
                            f"characters ({trad}), so their differences in script are counted as variants. "
                            "Turn on “The editions mix simplified and traditional characters” in the options "
                            "and merge again.")
    if lang == "sa":
        scripts = {}
        for name, text in zip(names, texts):
            deva, latin = len(DEVANAGARI_RE.findall(text)), len(LATIN_RE.findall(text))
            scripts[name] = "Devanagari" if deva >= latin else "IAST"
        if len(set(scripts.values())) > 1:
            listing = "; ".join(f"{k}: " + ", ".join(n for n, v in scripts.items() if v == k)
                                for k in ("Devanagari", "IAST"))
            warnings.append(f"The editions are in different scripts ({listing}). They are compared correctly, "
                            "but where a later edition's reading is kept, the merged text switches script. "
                            "For a clean merged text, convert all the editions to one script.")
    return warnings


def cell_text(token) -> str:
    return token[3] if token is not None and token[3] is not None else ""


def run(lang: str, texts: List[str], names: List[str], options: Dict, text_id: str = "merged") -> Dict:
    start = time.time()
    if len(texts) < 2:
        raise ValueError("Add 2 or more editions to merge.")
    names = [clean_name(n, i) for i, n in enumerate(names)]
    warnings = check_editions(lang, texts, names, options)
    matrix, normalizer = weighted_matrix(lang, texts, options)

    def spelling_only(row) -> bool:
        """the readings differ, but are the same after normalization (spelling, punctuation)"""
        return len({normalizer.normalize_pre_token_comparison(cell_text(t)) for t in row}) == 1

    # MdSerializer and HFMLSerializer sort the version paths by name, so the names
    # must sort in the order of the editions: 000, 001...
    def version_paths():
        return [Path(f"{i:03d}") for i in range(len(texts))]
    sigla = {f"{i:03d}": name for i, name in enumerate(names)}
    out = Path(".")

    plain = PlainTextSerializer(matrix, out, text_id).serialize_matrix()
    md_serializer = MdSerializer(matrix, out, text_id, version_paths(), sigla)
    markdown = md_serializer.serialize_matrix()
    hfml = HFMLSerializer(matrix, out, text_id, version_paths(), sigla).serialize_matrix()
    language = LANGUAGES[lang]
    tei = TEISerializer(matrix, out, text_id, version_paths(), sigla, normalizer,
                        title=f"{language} text merged from {len(texts)} editions").serialize_matrix()
    collatex_serializer = CollateXJSONSerializer(matrix, out, text_id, version_paths(), sigla, normalizer)
    collatex = collatex_serializer.to_json(collatex_serializer.serialize_matrix())
    csv_rows = CSVSerializer(matrix, out, text_id).serialize_matrix()
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(names)
    writer.writerows(csv_rows)

    # the merged text cut where there is a footnote, for the Word export and the page
    segments, differences = [], []
    for row_index, row in enumerate(matrix):
        top = get_top_weight_index(row)
        chosen = cell_text(row[top]) if top is not None else ""
        if is_diff_token(row):
            note = md_serializer.get_footnote_text(row, chosen)
            minor = spelling_only(row)
            segments.append({"text": chosen, "note": note, "spelling_only": minor})
            if len(differences) < MAX_DIFFERENCES_SHOWN:
                differences.append({"row": row_index, "readings": [cell_text(t) for t in row], "chosen": top,
                                    "spelling_only": minor})
        elif segments and segments[-1]["note"] is None:
            segments[-1]["text"] += chosen
        else:
            segments.append({"text": chosen, "note": None})

    n_differences = sum(1 for s in segments if s["note"] is not None)
    n_spelling_only = sum(1 for s in segments if s.get("spelling_only"))
    return {
        "language": LANGUAGES[lang],
        "names": names,
        "plain": plain,
        "markdown": markdown,
        "hfml": hfml,
        "tei": tei,
        "collatex": collatex,
        "csv": buffer.getvalue(),
        "segments": segments,
        "differences": differences,
        "n_rows": len(matrix),
        "n_differences": n_differences,
        "n_spelling_only": n_spelling_only,
        "warnings": warnings,
        "seconds": round(time.time() - start, 2),
    }
