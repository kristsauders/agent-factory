"""Version ranges such as ">=1.2.3 <2.0.0", "^1.4.0" or "1.2.3 || ^2.0.0"."""
from .version import Version


def _comparators(token):
    if token.startswith("^"):
        v = Version.parse(token[1:])
        return [(">=", v), ("<", Version(v.major + 1, 0, 0))]
    for op in ("<=", ">=", "<", ">", "="):
        if token.startswith(op):
            return [(op, Version.parse(token[len(op):]))]
    return [("=", Version.parse(token))]


def _check(op, v, c):
    if op == "=":
        return v == c
    if op == "<":
        return v < c
    if op == "<=":
        return v <= c
    if op == ">":
        return v > c
    return v >= c


class Range:
    def __init__(self, text):
        self.text = text
        self.sets = []
        for part in text.split("||"):
            comps = []
            for token in part.split():
                comps += _comparators(token)
            self.sets.append(comps)

    def matches(self, version):
        v = Version.parse(version)
        return any(all(_check(op, v, c) for op, c in comps) for comps in self.sets)

    def max_satisfying(self, versions):
        ok = [s for s in versions if self.matches(s)]
        return max(ok, key=Version.parse) if ok else None

    def __repr__(self):
        return f"Range({self.text!r})"
