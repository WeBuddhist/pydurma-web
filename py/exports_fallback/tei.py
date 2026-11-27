import re
from pathlib import Path
from typing import Dict, List, Optional
from xml.sax.saxutils import escape, quoteattr

from Pydurma.aligners.aligner import TokenMatrix
from Pydurma.normalizer import Normalizer
from exports_fallback.collatex_json import witness_names
from Pydurma.serializers.serializer import Serializer
from Pydurma.utils.utils import get_top_weight_index, is_diff_token

NCNAME_RE = re.compile(r"[A-Za-z_][\w.-]*")


class TEISerializer(Serializer):
    """
    Exports the merged text with a critical apparatus in TEI XML
    (https://tei-c.org/release/doc/tei-p5-doc/en/html/TC.html), with the
    parallel segmentation method: at each place where the witnesses differ, an <app>
    gives the reading selected by Pydurma (<lem>) and the other readings (<rdg>),
    with the witnesses that have each of them:

        如是我聞<app><lem wit="#A #C">在</lem><rdg wit="#B">住</rdg></app>舍衛國

    An empty <rdg/> means the witness has nothing there (omission). The witnesses are
    listed in the header (<listWit>). With a normalizer, readings that only differ
    from the <lem> in spelling or punctuation get type="orthographic".

    version_paths must be in the order of the matrix columns (it is not sorted).
    sigla (optional) maps the file stems to the names of the witnesses.
    """

    def __init__(self,
                 weighted_token_matrix: TokenMatrix,
                 output_dir: Path,
                 text_id: str,
                 version_paths: List[Path],
                 sigla: Optional[Dict[str, str]] = None,
                 normalizer: Optional[Normalizer] = None,
                 title: Optional[str] = None) -> None:
        super().__init__(weighted_token_matrix, output_dir, text_id)
        self.names = witness_names(version_paths, sigla)
        self.ids = self.get_witness_ids(self.names)
        self.normalizer = normalizer
        self.title = title or text_id

    @staticmethod
    def get_witness_ids(names: List[str]) -> List[str]:
        """xml:id of each witness: its name if it is a valid XML name, else W1, W2..."""
        ids = []
        for i, name in enumerate(names, 1):
            candidate = name if NCNAME_RE.fullmatch(name) and not name.lower().startswith("xml") else f"W{i}"
            while candidate in ids:
                candidate = f"{candidate}_{i}"
            ids.append(candidate)
        return ids

    @staticmethod
    def text_to_xml(text: str) -> str:
        return "<lb/>".join(escape(line) for line in text.split("\n"))

    def get_reading_element(self, tag: str, text: str, witness_ids: List[str], orthographic: bool = False) -> str:
        attributes = f' wit={quoteattr(" ".join("#" + w for w in witness_ids))}'
        if orthographic:
            attributes += ' type="orthographic"'
        if text == "":
            return f"<{tag}{attributes}/>"
        return f"<{tag}{attributes}>{self.text_to_xml(text)}</{tag}>"

    def get_app(self, row) -> str:
        texts = [token[3] if token is not None and token[3] is not None else "" for token in row]
        chosen = texts[get_top_weight_index(row)]
        # readings in the order of their first witness, the selected one as <lem>
        readings: Dict[str, List[str]] = {}
        for text, witness_id in zip(texts, self.ids):
            readings.setdefault(text, []).append(witness_id)
        elements = [self.get_reading_element("lem", chosen, readings.pop(chosen))]
        for text, witness_ids in readings.items():
            orthographic = (self.normalizer is not None and
                            self.normalizer.normalize_pre_token_comparison(text)
                            == self.normalizer.normalize_pre_token_comparison(chosen))
            elements.append(self.get_reading_element("rdg", text, witness_ids, orthographic))
        return f"<app>{''.join(elements)}</app>"

    def get_header(self) -> str:
        witnesses = "\n".join(
            f'          <witness xml:id={quoteattr(witness_id)}>{escape(name)}</witness>'
            for witness_id, name in zip(self.ids, self.names))
        return f"""  <teiHeader>
    <fileDesc>
      <titleStmt>
        <title>{escape(self.title)}</title>
      </titleStmt>
      <publicationStmt>
        <p>Collated with Pydurma (https://github.com/WeBuddhist/Pydurma).</p>
      </publicationStmt>
      <sourceDesc>
        <listWit>
{witnesses}
        </listWit>
      </sourceDesc>
    </fileDesc>
    <encodingDesc>
      <variantEncoding method="parallel-segmentation" location="internal"/>
    </encodingDesc>
  </teiHeader>"""

    def serialize_matrix(self) -> str:
        body = []
        for row in self.weighted_token_matrix:
            if is_diff_token(row):
                body.append(self.get_app(row))
            else:
                token = row[get_top_weight_index(row)]
                body.append(self.text_to_xml(token[3] if token is not None and token[3] is not None else ""))
        return ('<?xml version="1.0" encoding="UTF-8"?>\n'
                '<TEI xmlns="http://www.tei-c.org/ns/1.0">\n'
                f"{self.get_header()}\n"
                "  <text>\n    <body>\n"
                f"      <p>{''.join(body)}</p>\n"
                "    </body>\n  </text>\n"
                "</TEI>\n")

    def save_serialized_matrix(self, serialized_matrix: str) -> Path:
        output_file_path = self.output_dir / f"{self.text_id}.tei.xml"
        output_file_path.write_text(serialized_matrix, encoding="utf-8")
        return output_file_path
