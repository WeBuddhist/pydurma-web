"""
Stand-in for fast_diff_match_patch in the browser (Pyodide can't load its C++
extension): the same diff, computed with Google's pure-Python diff-match-patch.

Only what Pydurma uses is implemented: diff(a, b, checklines=0, cleanup=None),
returning (operation, length) pairs, with operation '=', '-' or '+'.
"""
from diff_match_patch import diff_match_patch

_dmp = diff_match_patch()
_dmp.Diff_Timeout = 0  # no time limit, like fast_diff_match_patch's default
_OPS = {-1: "-", 0: "=", 1: "+"}


def diff(a, b, checklines=0, cleanup=None, counts_only=True, timelimit=0):
    diffs = _dmp.diff_main(a, b, bool(checklines))
    if cleanup == "Semantic":
        _dmp.diff_cleanupSemantic(diffs)
    elif cleanup == "Efficiency":
        _dmp.diff_cleanupEfficiency(diffs)
    if counts_only:
        return [(_OPS[op], len(text)) for op, text in diffs]
    return [(_OPS[op], text) for op, text in diffs]
