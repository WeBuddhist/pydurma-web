import json
from pathlib import Path
from typing import Dict, List, Optional

from Pydurma.aligners.aligner import TokenMatrix
from Pydurma.normalizer import Normalizer
from Pydurma.serializers.serializer import Serializer


def witness_names(version_paths: List[Path], sigla: Optional[Dict[str, str]] = None) -> List[str]:
    """
    The name of each witness: its siglum if sigla (file stem -> siglum) gives one,
    else the stem of its file name.
    """
    sigla = sigla or {}
    return [sigla.get(path.stem, path.stem) for path in version_paths]


class CollateXJSONSerializer(Serializer):
    """
    Exports the whole alignment in the JSON output format of CollateX
    (https://collatex.net/doc/#json-output), which can be imported in OPEN-be
    (https://github.com/OpenPhilologyAdmin/OPEN-be) and read by other collation tools:

        {"witnesses": ["A", "B"],
         "table": [[[{"t": "如"}], [{"t": "如"}]],
                   [[{"t": "在"}], [{"t": "住"}]],
                   [[{"t": "，"}], []],
                   ...]}

    One segment per row of the matrix, with, for each witness, its reading as one token
    ({"t": text}), or an empty list where the witness has nothing (omission). With a
    normalizer, each token also gets its normalized form ("n"), as in CollateX.

    version_paths must be in the order of the matrix columns (it is not sorted).
    sigla (optional) maps the file stems to the names written in "witnesses".
    """

    def __init__(self,
                 weighted_token_matrix: TokenMatrix,
                 output_dir: Path,
                 text_id: str,
                 version_paths: List[Path],
                 sigla: Optional[Dict[str, str]] = None,
                 normalizer: Optional[Normalizer] = None) -> None:
        super().__init__(weighted_token_matrix, output_dir, text_id)
        self.witnesses = witness_names(version_paths, sigla)
        self.normalizer = normalizer

    def get_token_set(self, token) -> List[Dict[str, str]]:
        text = token[3] if token is not None and token[3] is not None else ""
        if text == "":
            return []
        entry = {"t": text}
        if self.normalizer is not None:
            entry["n"] = self.normalizer.normalize_pre_token_comparison(text)
        return [entry]

    def serialize_matrix(self) -> Dict:
        table = []
        for row in self.weighted_token_matrix:
            segment = [self.get_token_set(token) for token in row]
            if any(segment):
                table.append(segment)
        return {"witnesses": self.witnesses, "table": table}

    def to_json(self, serialized_matrix: Dict) -> str:
        # one segment per line: readable, and much smaller than fully indented JSON
        segments = ",\n    ".join(json.dumps(segment, ensure_ascii=False) for segment in serialized_matrix["table"])
        witnesses = json.dumps(serialized_matrix["witnesses"], ensure_ascii=False)
        return f'{{\n  "witnesses": {witnesses},\n  "table": [\n    {segments}\n  ]\n}}\n'

    def save_serialized_matrix(self, serialized_matrix: Dict) -> Path:
        output_file_path = self.output_dir / f"{self.text_id}.json"
        output_file_path.write_text(self.to_json(serialized_matrix), encoding="utf-8")
        return output_file_path
