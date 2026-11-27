"""The Sheet: stores cell contents and evaluates formulas."""
from .parser import parse_formula
from .refs import parse_ref


class Sheet:
    def __init__(self):
        self._cells = {}  # (col, row) -> number, text, or ("formula", source_text, tree)

    def set(self, ref, value):
        key = parse_ref(ref)
        if value is None or value == "":
            self._cells.pop(key, None)
        elif isinstance(value, str) and value.startswith("="):
            self._cells[key] = ("formula", value, parse_formula(value[1:]))
        elif isinstance(value, (int, float)):
            self._cells[key] = float(value)
        else:
            try:
                self._cells[key] = float(value)
            except ValueError:
                self._cells[key] = value

    def get(self, ref):
        return self._value(parse_ref(ref))

    def _value(self, key):
        content = self._cells.get(key)
        if isinstance(content, tuple):
            return self._eval(content[2])
        return content

    def _eval(self, node):
        kind = node[0]
        if kind == "num":
            return node[1]
        if kind == "ref":
            v = self._value(node[1])
            return 0.0 if v is None else v
        if kind == "neg":
            return -self._eval(node[1])
        if kind == "bin":
            a, b = self._eval(node[2]), self._eval(node[3])
            op = node[1]
            if op == "+":
                return a + b
            if op == "-":
                return a - b
            if op == "*":
                return a * b
            return a / b
        raise ValueError(f"unknown node {node!r}")
