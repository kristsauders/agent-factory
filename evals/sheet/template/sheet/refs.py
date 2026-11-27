"""Cell references: "A1" <-> (column, row), both 1-based."""
import re

_REF = re.compile(r"\s*([A-Za-z]+)([0-9]+)\s*")


def col_to_num(letters):
    n = 0
    for ch in letters.upper():
        n += ord(ch) - 64
    return n


def num_to_col(n):
    s = ""
    while n > 0:
        n, r = divmod(n, 26)
        s = chr(65 + r) + s
    return s


def parse_ref(text):
    m = _REF.fullmatch(text)
    if not m:
        raise ValueError(f"bad cell reference {text!r}")
    return col_to_num(m.group(1)), int(m.group(2))


def ref_name(col, row):
    return f"{num_to_col(col)}{row}"
