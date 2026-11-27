"""Formula tokenizer and parser. Produces a small tuple-based syntax tree:

    ("num", 3.0)   ("ref", (col, row))   ("neg", node)   ("bin", op, left, right)
"""
import re

from .refs import parse_ref

_TOKEN = re.compile(r"\s*(?:(\d+(?:\.\d*)?|\.\d+)|([A-Za-z]+[0-9]+)|(.))")


def tokenize(text):
    tokens = []
    for m in _TOKEN.finditer(text):
        num, ref, op = m.groups()
        if num:
            tokens.append(("num", num))
        elif ref:
            tokens.append(("ref", ref))
        elif op and op.strip():
            if op not in "+-*/()":
                raise ValueError(f"unexpected character {op!r}")
            tokens.append(("op", op))
    return tokens


class Parser:
    def __init__(self, text):
        self.tokens = tokenize(text)
        self.pos = 0

    def peek(self):
        return self.tokens[self.pos] if self.pos < len(self.tokens) else (None, None)

    def next(self):
        tok = self.peek()
        if tok[0] is None:
            raise ValueError("formula ends too early")
        self.pos += 1
        return tok

    def parse(self):
        node = self.expr()
        if self.pos != len(self.tokens):
            raise ValueError(f"unexpected {self.peek()[1]!r}")
        return node

    def expr(self):
        left = self.term()
        kind, val = self.peek()
        if kind == "op" and val in "+-":
            self.next()
            return ("bin", val, left, self.expr())
        return left

    def term(self):
        left = self.factor()
        while self.peek()[0] == "op" and self.peek()[1] in "*/":
            op = self.next()[1]
            left = ("bin", op, left, self.factor())
        return left

    def factor(self):
        kind, val = self.next()
        if kind == "num":
            return ("num", float(val))
        if kind == "ref":
            return ("ref", parse_ref(val))
        if kind == "op" and val == "-":
            return ("neg", self.factor())
        if kind == "op" and val == "(":
            node = self.expr()
            if self.next() != ("op", ")"):
                raise ValueError("missing )")
            return node
        raise ValueError(f"unexpected {val!r}")


def parse_formula(text):
    return Parser(text).parse()
