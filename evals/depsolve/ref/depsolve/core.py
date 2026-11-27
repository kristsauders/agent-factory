"""Reference implementation: semantic versions, npm-style ranges, and a backtracking resolver (rules: ../../TASK.md)."""
import functools
import re

NUM = r"0|[1-9]\d*"
IDENT = r"[0-9A-Za-z-]+"
VERSION_RE = re.compile(rf"v?({NUM})\.({NUM})\.({NUM})(?:-({IDENT}(?:\.{IDENT})*))?(?:\+({IDENT}(?:\.{IDENT})*))?")


@functools.total_ordering
class Version:
    __slots__ = ("major", "minor", "patch", "pre", "build")

    def __init__(self, major, minor, patch, pre=(), build=()):
        self.major, self.minor, self.patch = major, minor, patch
        self.pre, self.build = tuple(pre), tuple(build)

    @classmethod
    def parse(cls, text):
        if isinstance(text, Version):
            return text
        m = VERSION_RE.fullmatch(text.strip()) if isinstance(text, str) else None
        if not m:
            raise ValueError(f"invalid version {text!r}")
        pre = m.group(4).split(".") if m.group(4) else []
        for p in pre:
            if p.isdigit() and len(p) > 1 and p[0] == "0":
                raise ValueError(f"invalid version {text!r}: leading zero in {p!r}")
        build = m.group(5).split(".") if m.group(5) else []
        return cls(int(m.group(1)), int(m.group(2)), int(m.group(3)), pre, build)

    @property
    def tuple3(self):
        return (self.major, self.minor, self.patch)

    def _key(self):
        if not self.pre:
            return (self.tuple3, (1,))
        ids = tuple((0, int(p), "") if p.isdigit() else (1, 0, p) for p in self.pre)
        return (self.tuple3, (0, ids))

    def __eq__(self, other):
        if isinstance(other, str):
            other = Version.parse(other)
        return isinstance(other, Version) and self._key() == other._key()

    def __lt__(self, other):
        if isinstance(other, str):
            other = Version.parse(other)
        a, b = self._key(), other._key()
        if a[0] != b[0]:
            return a[0] < b[0]
        if a[1] == (1,) or b[1] == (1,):
            return a[1] != (1,) and b[1] == (1,)
        return a[1][1] < b[1][1]  # tuples: shorter is smaller when it is a prefix

    def __hash__(self):
        return hash(self._key())

    def __str__(self):
        s = f"{self.major}.{self.minor}.{self.patch}"
        if self.pre:
            s += "-" + ".".join(self.pre)
        if self.build:
            s += "+" + ".".join(self.build)
        return s

    def __repr__(self):
        return f"Version({str(self)!r})"


# ---------------------------------------------------------------- ranges
XR = r"[xX*]|0|[1-9]\d*"
PARTIAL_RE = re.compile(
    rf"v?({XR})(?:\.({XR})(?:\.({XR})(?:-({IDENT}(?:\.{IDENT})*))?(?:\+({IDENT}(?:\.{IDENT})*))?)?)?")


def _partial(text):
    m = PARTIAL_RE.fullmatch(text)
    if not m:
        raise ValueError(f"invalid version {text!r}")
    parts = []
    for g in m.group(1, 2, 3):
        parts.append(None if g is None or g in "xX*" else int(g))
    # once a part is a wildcard, the rest are too
    for i in range(1, 3):
        if parts[i - 1] is None:
            parts[i] = None
    pre = m.group(4).split(".") if m.group(4) and parts[2] is not None else []
    return parts[0], parts[1], parts[2], pre


def V(a, b, c, pre=()):
    return Version(a, b, c, pre)


def _xrange(ma, mi, pa, pre):
    """Comparators for a bare partial (or `=partial`)."""
    if ma is None:
        return [(">=", V(0, 0, 0))]
    if mi is None:
        return [(">=", V(ma, 0, 0)), ("<", V(ma + 1, 0, 0))]
    if pa is None:
        return [(">=", V(ma, mi, 0)), ("<", V(ma, mi + 1, 0))]
    return [("=", V(ma, mi, pa, pre))]


def _primitive(op, ma, mi, pa, pre):
    if op == "=":
        return _xrange(ma, mi, pa, pre)
    if ma is None:
        return [(">=", V(0, 0, 0))] if op in (">=", "<=") else [("<", V(0, 0, 0))]
    if op == ">":
        if mi is None:
            return [(">=", V(ma + 1, 0, 0))]
        if pa is None:
            return [(">=", V(ma, mi + 1, 0))]
        return [(">", V(ma, mi, pa, pre))]
    if op == ">=":
        return [(">=", V(ma, mi or 0, pa or 0, pre if pa is not None else ()))]
    if op == "<":
        return [("<", V(ma, mi or 0, pa or 0, pre if pa is not None else ()))]
    # <=
    if mi is None:
        return [("<", V(ma + 1, 0, 0))]
    if pa is None:
        return [("<", V(ma, mi + 1, 0))]
    return [("<=", V(ma, mi, pa, pre))]


def _tilde(ma, mi, pa, pre):
    if ma is None:
        return [(">=", V(0, 0, 0))]
    if mi is None:
        return [(">=", V(ma, 0, 0)), ("<", V(ma + 1, 0, 0))]
    return [(">=", V(ma, mi, pa or 0, pre)), ("<", V(ma, mi + 1, 0))]


def _caret(ma, mi, pa, pre):
    if ma is None:
        return [(">=", V(0, 0, 0))]
    if mi is None:
        return [(">=", V(ma, 0, 0)), ("<", V(ma + 1, 0, 0))]
    if pa is None:
        if ma > 0:
            return [(">=", V(ma, mi, 0)), ("<", V(ma + 1, 0, 0))]
        return [(">=", V(0, mi, 0)), ("<", V(0, mi + 1, 0))]
    lo = V(ma, mi, pa, pre)
    if ma > 0:
        hi = V(ma + 1, 0, 0)
    elif mi > 0:
        hi = V(0, mi + 1, 0)
    else:
        hi = V(0, 0, pa + 1)
    return [(">=", lo), ("<", hi)]


def _hyphen(a, b):
    lo = _xrange(*a)[0] if a[0] is None else (">=", V(a[0], a[1] or 0, a[2] or 0, a[3] if a[2] is not None else ()))
    if b[0] is None:
        his = []
    elif b[1] is None:
        his = [("<", V(b[0] + 1, 0, 0))]
    elif b[2] is None:
        his = [("<", V(b[0], b[1] + 1, 0))]
    else:
        his = [("<=", V(b[0], b[1], b[2], b[3]))]
    return [lo] + his


OPS = ("<=", ">=", "<", ">", "=")


def _parse_set(text):
    text = text.strip()
    if not text:
        return [(">=", V(0, 0, 0))]
    m = re.fullmatch(r"(\S+)\s+-\s+(\S+)", text)
    if m:
        return _hyphen(_partial(m.group(1)), _partial(m.group(2)))
    # glue operators to their version: ">= 1.2.3" -> ">=1.2.3"
    text = re.sub(r"(<=|>=|<|>|=|\^|~)\s+", r"\1", text)
    comps = []
    for tok in text.split():
        if tok.startswith("^"):
            comps += _caret(*_partial(tok[1:]))
        elif tok.startswith("~"):
            comps += _tilde(*_partial(tok[1:]))
        else:
            op = next((o for o in OPS if tok.startswith(o)), None)
            if op:
                comps += _primitive(op, *_partial(tok[len(op):]))
            else:
                comps += _xrange(*_partial(tok))
    return comps


def _test(op, v, c):
    return {"=": v == c, "<": v < c, "<=": v <= c, ">": v > c, ">=": v >= c}[op]


class Range:
    def __init__(self, text):
        if not isinstance(text, str):
            raise ValueError(f"invalid range {text!r}")
        self.text = text
        self.sets = [_parse_set(part) for part in text.split("||")]

    def matches(self, version):
        v = Version.parse(version)
        for comps in self.sets:
            if not all(_test(op, v, c) for op, c in comps):
                continue
            if v.pre and not any(c.pre and c.tuple3 == v.tuple3 for _, c in comps):
                continue
            return True
        return False

    def max_satisfying(self, versions):
        best = None
        for s in versions:
            try:
                v = Version.parse(s)
            except ValueError:
                continue
            if self.matches(v) and (best is None or v > best[0]):
                best = (v, s)
        return None if best is None else best[1]

    def __repr__(self):
        return f"Range({self.text!r})"


# ---------------------------------------------------------------- resolver
class ResolutionError(ValueError):
    pass


def resolve(registry, requirements):
    parsed = {}
    for name, versions in registry.items():
        good = []
        for s, deps in versions.items():
            try:
                good.append((Version.parse(s), s, {d: Range(r) for d, r in deps.items()}))
            except ValueError:
                continue
        good.sort(key=lambda x: x[0], reverse=True)
        parsed[name] = good
    root = {n: Range(r) for n, r in requirements.items()}
    failures = []

    def constraints(picks):
        cons = {}
        for n, r in root.items():
            cons.setdefault(n, []).append(r)
        for n, (v, s, deps) in picks.items():
            for d, r in deps.items():
                cons.setdefault(d, []).append(r)
        return cons

    def search(picks):
        cons = constraints(picks)
        for n, (v, _, _) in picks.items():
            if not all(r.matches(v) for r in cons.get(n, ())):
                return None
        open_ = sorted(n for n in cons if n not in picks)
        if not open_:
            return picks
        name = open_[0]
        cands = [c for c in parsed.get(name, []) if all(r.matches(c[0]) for r in cons[name])]
        if not cands:
            failures.append(name)
        for c in cands:
            res = search({**picks, name: c})
            if res is not None:
                return res
        return None

    res = search({})
    if res is None:
        names = ", ".join(sorted(set(failures))) or ", ".join(sorted(root))
        raise ResolutionError(f"cannot resolve: no suitable version of {names}")
    return {n: s for n, (_, s, _) in res.items()}
