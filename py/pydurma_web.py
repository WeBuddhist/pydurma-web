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


class CompletenessWeigher:
    """
    Lowers the score of a reading much shorter than the longest one in its row, i.e.
    where an edition misses text. Pydurma glues the rows where an edition has a gap,
    so a single edition that skips a passage (a line missed by an OCR) gets one short
    reading against long ones that, being long, often all differ a little: without
    this, the short reading can win and the passage disappear from the merged text.
    It is relative (a percentage), so when most editions lack the passage they still win.
    """
    relative = True

    def __init__(self, weight_short: int = 70):
        self.weight_short = weight_short

    @staticmethod
    def length(token) -> int:
        text = token[3] if token is not None and token[3] else ""
        return sum(1 for c in text if unicodedata.category(c)[0] in "LM")

    def prepare(self, token_matrix):   # hook called by newer Pydurma versions
        pass

    def weigh(self, column):
        lengths = [self.length(t) for t in column]
        longest = max(lengths)
        if longest < 4:   # single syllables / characters: nothing to say
            return [100] * len(column)
        return [self.weight_short if length < 0.5 * longest else 100 for length in lengths]


def tibetan_validity_weigher():
    """
    Pydurma's ValidBoTokenWeigher checks a reading as one syllable, so a glued
    multi-syllable reading always looks invalid. This one checks each syllable.
    """
    from Pydurma.weighers.token_weigher_valid_bo import ValidBoTokenWeigher, VAL_BO_RE, HAS_TIB_LETTERS

    class ValidBoSyllablesWeigher(ValidBoTokenWeigher):
        def weigh(self, column):
            weights = []
            for t in column:
                if t is None:
                    weights.append(self.weight_gap)
                    continue
                syllables = [s for s in re.split(r"[\s\u0f0b-\u0f14\u0fd2]+", t[3]) if HAS_TIB_LETTERS.search(s)]
                if not syllables:
                    weights.append(self.weight_nontibetan)
                elif all(VAL_BO_RE.fullmatch(s) for s in syllables):
                    weights.append(100)
                else:
                    weights.append(self.weight_invalid)
            return weights

    return ValidBoSyllablesWeigher()


def weighted_matrix(lang: str, texts: List[str], options: Dict):
    """
    Tokenizes, aligns and weighs the editions, the same steps as Pydurma's
    collate_chinese / collate_sanskrit, with two additions for the page: the
    Tibetan validity is checked syllable by syllable, and CompletenessWeigher keeps
    one edition missing a passage from removing it. Returns the weighted matrix and
    the normalizer (which says what counts as the same reading).
    """
    from Pydurma.aligners.fdmp import FDMPaligner
    from Pydurma.encoder import Encoder
    from Pydurma.weighers.matrix_weigher import TokenMatrixWeigher
    from Pydurma.weighers.token_weigher_normalized_count import NormalizedTokenCountWeigher

    validity = options.get("validity", True)
    if lang == "zh":
        from Pydurma.zh.normalizer_zh import ChineseNormalizer
        from Pydurma.zh.tokenizer_zh import ChineseTokenizer
        from Pydurma.weighers.token_weigher_valid_zh import ValidZhTokenWeigher
        normalizer = ChineseNormalizer(opencc_configs=options.get("opencc_configs", ["hk2t", "tw2t"]),
                                       extra_variants=options.get("extra_variants"))
        tokenizer = ChineseTokenizer(Encoder(), normalizer)
        validity_weigher = (ValidZhTokenWeigher.from_texts(texts, normalizer) if options.get("rare_characters")
                            else ValidZhTokenWeigher(normalizer))
    elif lang == "sa":
        from Pydurma.sa.normalizer_sa import SanskritNormalizer
        from Pydurma.sa.tokenizer_sa import SanskritTokenizer
        from Pydurma.weighers.token_weigher_valid_sa import ValidSaTokenWeigher
        normalizer = SanskritNormalizer(normalize_b_v=options.get("b_v", False))
        tokenizer = SanskritTokenizer(Encoder(), normalizer)
        validity_weigher = ValidSaTokenWeigher(normalizer)
    elif lang == "bo":
        from Pydurma.bo.normalizer_bo import TibetanNormalizer
        from Pydurma.bo.tokenizer_bo import TibetanTokenizer
        normalizer = TibetanNormalizer()
        tokenizer = TibetanTokenizer(Encoder(), normalizer)
        validity_weigher = tibetan_validity_weigher()
    else:
        raise ValueError(f"unknown language: {lang}")

    token_strings, token_lists = [], []
    for text in texts:
        token_string, token_list = tokenizer.tokenize(text)
        token_strings.append(token_string)
        token_lists.append(token_list)
    matrix = FDMPaligner().get_alignment_matrix(token_strings, token_lists)
    matrix_weigher = TokenMatrixWeigher()
    matrix_weigher.add_weigher(NormalizedTokenCountWeigher(normalizer), 1)
    if validity:
        matrix_weigher.add_weigher(validity_weigher, 1)
    matrix_weigher.add_weigher(CompletenessWeigher(), 1)
    return matrix_weigher.get_weight_matrix(matrix), normalizer


def clean_name(name: str, i: int) -> str:
    # the footnotes are written "A,B: reading;", so these characters can't be in a name
    name = re.sub(r"[,;:\]\[\s]+", " ", name).strip()
    return name or f"Edition {i + 1}"


DEVANAGARI_RE = re.compile(r"[\u0900-\u097f]")
LATIN_RE = re.compile(r"[A-Za-z\u00c0-\u024f\u1e00-\u1eff]")


# Japanese forms that OpenCC's jp2t doesn't convert (added to Pydurma's extra table
# when an edition uses Japanese forms)
JAPANESE_EXTRA_VARIANTS = {"舎": "舍", "倶": "俱"}

# Japanese forms (shinjitai) that are not used in Chinese, neither traditional nor simplified
# (国, 声, 弥... are left out: they are also simplified Chinese). OpenCC's jp2t table can't be
# used to detect them: it also turns ordinary Chinese characters into old forms (為 -> 爲).
JAPANESE_ONLY_FORMS = set("仏経釈薬覚摂浄斎総楽対帰応恵悪歩霊鉄戦単巻観権歓稲円満発図囲売読続実辺闘気黒"
                          "証険験剣検駅訳択沢黙塩伝転軽徳舎倶")


def chinese_settings(texts: List[str], names: List[str]):
    """
    Chooses the OpenCC conversions from the editions themselves, instead of asking:
    - if some editions are in simplified and others in traditional characters, they are
      compared in simplified characters (t2s), so that the script difference isn't a variant
    - if an edition uses Japanese character forms (仏 for 佛, 経 for 經), they count as
      the same character (jp2t)
    Returns the OpenCC configs and notes explaining what was done.
    """
    import opencc
    to_simplified, to_traditional = opencc.OpenCC("t2s"), opencc.OpenCC("s2t")
    kinds, japanese = {}, []
    for name, text in zip(names, texts):
        chars = [c for c in text if "\u4e00" <= c <= "\u9fff"]
        traditional = sum(1 for c in chars if to_simplified.convert(c) != c)
        simplified = sum(1 for c in chars if to_traditional.convert(c) != c)
        if simplified >= 3 and simplified > 3 * traditional:
            kinds[name] = "simplified"
        elif traditional >= 3 and traditional > 3 * simplified:
            kinds[name] = "traditional"
        if sum(1 for c in chars if c in JAPANESE_ONLY_FORMS) >= 3:
            japanese.append(name)
    configs, notes = (["jp2t"] if japanese else []), []
    if japanese:
        notes.append(f"{', '.join(japanese)} {'uses' if len(japanese) == 1 else 'use'} Japanese character forms "
                     "(like 仏 for 佛): they were counted as the same character.")
    if len(set(kinds.values())) > 1:
        # to simplified before and after the Japanese forms, as jp2t can turn a character
        # into a traditional variant t2s doesn't know (衛 -> 衞)
        configs = ["t2s"] + configs + (["t2s"] if japanese else [])
        simp = ", ".join(n for n, k in kinds.items() if k == "simplified")
        trad = ", ".join(n for n, k in kinds.items() if k == "traditional")
        notes.append(f"Some editions are in simplified characters ({simp}) and others in traditional characters "
                     f"({trad}): they were compared ignoring that difference. The merged text keeps each "
                     "edition's own characters.")
    else:
        configs = ["hk2t", "tw2t"] + configs
    return configs, notes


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
    notes = []
    if lang == "zh":
        configs, notes = chinese_settings(texts, names)
        options = {**options, "opencc_configs": configs}
        if "jp2t" in configs:
            from Pydurma.zh.normalizer_zh import DEFAULT_EXTRA_VARIANTS
            options["extra_variants"] = {**DEFAULT_EXTRA_VARIANTS, **JAPANESE_EXTRA_VARIANTS}
    matrix, normalizer = weighted_matrix(lang, texts, options)

    def words_only(text: str) -> str:
        # letters, marks and digits only: punctuation (，、。, daṇḍas, shad, tsheg) and spaces removed
        return "".join(c for c in text if unicodedata.category(c)[0] in "LMN")

    def kind_of_difference(row) -> str:
        """
        "punctuation": the words are identical, only punctuation or spacing differs (，/、, ।/॥, tsheg, line breaks)
        "spelling": the words differ only in spelling (धर्म / धर्म्म, 衆 / 眾, vaḥ / vas)
        "real": the readings really differ
        """
        words = [words_only(cell_text(t)) for t in row]
        if len(set(words)) == 1:
            return "punctuation"
        if len({normalizer.normalize_pre_token_comparison(w) for w in words}) == 1:
            return "spelling"
        return "real"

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
            kind = kind_of_difference(row)
            segments.append({"text": chosen, "note": note, "kind": kind,
                             "readings": [cell_text(t) for t in row], "chosen": top})
            if len(differences) < MAX_DIFFERENCES_SHOWN:
                differences.append({"row": row_index, "readings": [cell_text(t) for t in row], "chosen": top,
                                    "kind": kind})
        elif segments and segments[-1]["note"] is None:
            segments[-1]["text"] += chosen
        else:
            segments.append({"text": chosen, "note": None})

    n_differences = sum(1 for s in segments if s["note"] is not None)
    n_spelling = sum(1 for s in segments if s.get("kind") == "spelling")
    n_punctuation = sum(1 for s in segments if s.get("kind") == "punctuation")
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
        "n_spelling": n_spelling,
        "n_punctuation": n_punctuation,
        "warnings": warnings,
        "notes": notes,
        "seconds": round(time.time() - start, 2),
    }
