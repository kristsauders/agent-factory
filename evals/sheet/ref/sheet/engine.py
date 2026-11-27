"""Reference spreadsheet engine (see ../../TASK.md for the rules it implements)."""
import math
import re
from decimal import ROUND_HALF_UP, Decimal

MAX_COL, MAX_ROW = 16384, 1048576


class Err(str):
    """An error value. Kept apart from text by type; get() returns it as a plain str."""


DIV0, VALUE, REF, NAME, CYCLE, NUM = (Err(x) for x in ("#DIV/0!", "#VALUE!", "#REF!", "#NAME?", "#CYCLE!", "#NUM!"))


def col_to_num(s):
    n = 0
    for ch in s.upper():
        n = n * 26 + (ord(ch) - 64)
    return n


def num_to_col(n):
    s = ""
    while n:
        n, r = divmod(n - 1, 26)
        s = chr(65 + r) + s
    return s


def _check(c, r, text):
    if not (1 <= c <= MAX_COL and 1 <= r <= MAX_ROW):
        raise ValueError(f"cell reference out of range: {text!r}")


def parse_ref(text):
    m = re.fullmatch(r"\s*([A-Za-z]{1,3})([0-9]+)\s*", text or "")
    if not m:
        raise ValueError(f"bad cell reference {text!r}")
    c, r = col_to_num(m.group(1)), int(m.group(2))
    _check(c, r, text)
    return c, r


def name(c, r):
    return f"{num_to_col(c)}{r}"


TOKEN_RE = re.compile(r"""
 (?P<ws>\s+)
|(?P<num>(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?)
|(?P<str>"[^"]*")
|(?P<err>\#REF!)
|(?P<ref>\$?[A-Za-z]{1,3}\$?\d+(?![A-Za-z0-9_(.]))
|(?P<name>[A-Za-z_][A-Za-z0-9_.]*)
|(?P<op><>|<=|>=|[-+*/^(),:=<>])
""", re.X)

REF_PARTS = re.compile(r"(\$?)([A-Za-z]{1,3})(\$?)(\d+)")


def tokenize(text):
    out, i = [], 0
    while i < len(text):
        m = TOKEN_RE.match(text, i)
        if not m:
            raise ValueError(f"unexpected character {text[i]!r} at {i}")
        out.append((m.lastgroup, m.group(), m.start(), m.end()))
        i = m.end()
    return out


def ref_token(text):
    m = REF_PARTS.fullmatch(text)
    return col_to_num(m.group(2)), int(m.group(4)), bool(m.group(1)), bool(m.group(3))


ARITY = {"SUM": (1, None), "MIN": (1, None), "MAX": (1, None), "AVERAGE": (1, None), "COUNT": (1, None),
         "AND": (1, None), "OR": (1, None), "IF": (2, 3), "NOT": (1, 1), "ABS": (1, 1), "ROUND": (2, 2)}
CMP = ("=", "<>", "<", "<=", ">", ">=")


class Parser:
    def __init__(self, text):
        self.t = [x for x in tokenize(text) if x[0] != "ws"]
        self.i = 0

    def peek(self):
        return self.t[self.i] if self.i < len(self.t) else ("end", "", 0, 0)

    def take(self):
        tok = self.peek()
        if tok[0] == "end":
            raise ValueError("formula ends too early")
        self.i += 1
        return tok

    def is_op(self, *ops):
        k, v, _, _ = self.peek()
        return k == "op" and v in ops

    def parse(self):
        if not self.t:
            raise ValueError("empty formula")
        e = self.comparison()
        if self.i != len(self.t):
            raise ValueError(f"unexpected {self.peek()[1]!r}")
        return e

    def comparison(self):
        a = self.additive()
        while self.is_op(*CMP):
            op = self.take()[1]
            a = ("cmp", op, a, self.additive())
        return a

    def additive(self):
        a = self.multiplicative()
        while self.is_op("+", "-"):
            op = self.take()[1]
            a = ("bin", op, a, self.multiplicative())
        return a

    def multiplicative(self):
        a = self.power()
        while self.is_op("*", "/"):
            op = self.take()[1]
            a = ("bin", op, a, self.power())
        return a

    def power(self):
        a = self.unary()
        while self.is_op("^"):
            self.take()
            a = ("bin", "^", a, self.unary())
        return a

    def unary(self):
        if self.is_op("-", "+"):
            op = self.take()[1]
            return ("neg" if op == "-" else "pos", self.unary())
        return self.primary()

    def ref_or_err(self):
        k, v, _, _ = self.take()
        if k == "err":
            return None
        if k != "ref":
            raise ValueError(f"expected a cell reference, got {v!r}")
        c, r, ca, ra = ref_token(v)
        _check(c, r, v)
        return c, r

    def primary(self):
        k, v, _, _ = self.take()
        if k == "num":
            return ("num", float(v))
        if k == "str":
            return ("str", v[1:-1])
        if k in ("ref", "err"):
            self.i -= 1
            a = self.ref_or_err()
            if self.is_op(":"):
                self.take()
                b = self.ref_or_err()
                if a is None or b is None:
                    return ("err", REF)
                return ("range", a, b)
            return ("err", REF) if a is None else ("ref", a)
        if k == "name":
            up = v.upper()
            if self.is_op("("):
                self.take()
                args = []
                if not self.is_op(")"):
                    args.append(self.comparison())
                    while self.is_op(","):
                        self.take()
                        args.append(self.comparison())
                if not self.is_op(")"):
                    raise ValueError("missing )")
                self.take()
                if up in ARITY:
                    lo, hi = ARITY[up]
                    if len(args) < lo or (hi is not None and len(args) > hi):
                        raise ValueError(f"{up} takes {lo}..{hi} arguments")
                return ("func", up, args)
            if up in ("TRUE", "FALSE"):
                return ("bool", up == "TRUE")
            return ("name", up)
        if k == "op" and v == "(":
            e = self.comparison()
            if not self.is_op(")"):
                raise ValueError("missing )")
            self.take()
            return e
        raise ValueError(f"unexpected {v!r}")


def cells_of(a, b):
    c1, c2 = sorted((a[0], b[0]))
    r1, r2 = sorted((a[1], b[1]))
    return [(c, r) for r in range(r1, r2 + 1) for c in range(c1, c2 + 1)]  # row by row, left to right


def static_refs(n, out):
    t = n[0]
    if t == "ref":
        out.add(n[1])
    elif t == "range":
        out.update(cells_of(n[1], n[2]))
    elif t in ("neg", "pos"):
        static_refs(n[1], out)
    elif t in ("bin", "cmp"):
        static_refs(n[2], out)
        static_refs(n[3], out)
    elif t == "func":
        for a in n[2]:
            static_refs(a, out)
    return out


NUMBER_TEXT = re.compile(r"[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?")


def is_num(v):
    return isinstance(v, float) and not isinstance(v, bool)


class Sheet:
    def __init__(self):
        self._raw = {}
        self._ast = {}
        self._deps = {}
        self._cache = None
        self._cyc = None

    # ---- contents
    def _store(self, key, raw):
        self._raw.pop(key, None)
        self._ast.pop(key, None)
        self._deps.pop(key, None)
        if raw is not None:
            self._raw[key] = raw
            if isinstance(raw, str) and raw.startswith("="):
                ast = Parser(raw[1:]).parse()
                self._ast[key] = ast
                self._deps[key] = static_refs(ast, set())
        self._cache = None
        self._cyc = None

    def set(self, ref, value):
        key = parse_ref(ref)
        if value is None or value == "":
            raw = None
        elif isinstance(value, bool):
            raw = value
        elif isinstance(value, (int, float)):
            raw = float(value)
        elif isinstance(value, str):
            if value.startswith("="):
                Parser(value[1:]).parse()  # raises before anything changes
                raw = value
            elif NUMBER_TEXT.fullmatch(value.strip()):
                raw = float(value.strip())
            elif value.strip().upper() in ("TRUE", "FALSE"):
                raw = value.strip().upper() == "TRUE"
            else:
                raw = value
        else:
            raise TypeError(f"unsupported value {value!r}")
        self._store(key, raw)

    def contents(self, ref):
        return self._raw.get(parse_ref(ref))

    # ---- evaluation
    def get(self, ref):
        v = self._value(parse_ref(ref))
        return str(v) if isinstance(v, Err) else v

    def _cycles(self):
        index, low, on, stack, out, counter = {}, {}, set(), [], set(), [0]
        for root in self._deps:
            if root in index:
                continue
            work = [(root, iter(sorted(self._deps.get(root, ()))))]
            index[root] = low[root] = counter[0]; counter[0] += 1
            stack.append(root); on.add(root)
            while work:
                v, it = work[-1]
                pushed = False
                for w in it:
                    if w not in self._deps:
                        continue
                    if w not in index:
                        index[w] = low[w] = counter[0]; counter[0] += 1
                        stack.append(w); on.add(w)
                        work.append((w, iter(sorted(self._deps[w]))))
                        pushed = True
                        break
                    if w in on:
                        low[v] = min(low[v], index[w])
                if pushed:
                    continue
                work.pop()
                if work:
                    low[work[-1][0]] = min(low[work[-1][0]], low[v])
                if low[v] == index[v]:
                    comp = []
                    while True:
                        w = stack.pop(); on.discard(w); comp.append(w)
                        if w == v:
                            break
                    if len(comp) > 1 or v in self._deps[v]:
                        out.update(comp)
        return out

    def _plain(self, key):
        raw = self._raw.get(key)
        return raw

    def _value(self, key):
        if self._cache is None:
            self._cache = {}
        if self._cyc is None:
            self._cyc = self._cycles()
        cache = self._cache
        if key in cache:
            return cache[key]
        stack = [(key, False)]
        while stack:
            k, done = stack.pop()
            if k in cache:
                continue
            if k not in self._ast:
                cache[k] = self._plain(k)
            elif k in self._cyc:
                cache[k] = CYCLE
            elif done:
                v = self.ev(self._ast[k])
                cache[k] = 0.0 if v is None else v
            else:
                stack.append((k, True))
                for d in self._deps[k]:
                    if d not in cache:
                        stack.append((d, False))
        return cache[key]

    @staticmethod
    def _num(v):
        if isinstance(v, Err):
            return v
        if isinstance(v, bool):
            return 1.0 if v else 0.0
        if v is None:
            return 0.0
        if is_num(v):
            return v
        return VALUE

    @staticmethod
    def _cond(v):
        if isinstance(v, Err):
            return v
        if isinstance(v, bool):
            return v
        if v is None:
            return False
        if is_num(v):
            return v != 0
        return VALUE

    def ev(self, n):
        t = n[0]
        if t in ("num", "str", "bool", "err"):
            return n[1]
        if t == "name":
            return NAME
        if t == "ref":
            return self._cache[n[1]]
        if t == "range":
            return VALUE
        if t in ("neg", "pos"):
            x = self._num(self.ev(n[1]))
            if isinstance(x, Err):
                return x
            return -x if t == "neg" else x
        if t == "bin":
            a = self._num(self.ev(n[2]))
            if isinstance(a, Err):
                return a
            b = self._num(self.ev(n[3]))
            if isinstance(b, Err):
                return b
            op = n[1]
            if op == "+":
                r = a + b
            elif op == "-":
                r = a - b
            elif op == "*":
                r = a * b
            elif op == "/":
                if b == 0:
                    return DIV0
                r = a / b
            else:
                if a == 0 and b < 0:
                    return DIV0
                try:
                    r = a ** b
                except (OverflowError, ZeroDivisionError):
                    return NUM
                if isinstance(r, complex):
                    return NUM
            if math.isinf(r) or math.isnan(r):
                return NUM
            return float(r)
        if t == "cmp":
            a = self.ev(n[2])
            if isinstance(a, Err):
                return a
            b = self.ev(n[3])
            if isinstance(b, Err):
                return b
            return self._compare(n[1], a, b)
        if t == "func":
            return self._func(n[1], n[2])
        raise AssertionError(n)

    @staticmethod
    def _compare(op, a, b):
        def kind(v):
            return 2 if isinstance(v, bool) else 1 if isinstance(v, str) else 0

        def blank(other):
            return False if isinstance(other, bool) else "" if isinstance(other, str) else 0.0

        if a is None and b is None:
            a = b = 0.0
        elif a is None:
            a = blank(b)
        elif b is None:
            b = blank(a)
        ka, kb = kind(a), kind(b)
        if ka != kb:
            x, y = ka, kb
        elif ka == 1:
            x, y = a.lower(), b.lower()
        else:
            x, y = a, b
        return {"=": x == y, "<>": x != y, "<": x < y, "<=": x <= y, ">": x > y, ">=": x >= y}[op]

    def _range_vals(self, node):
        cells = [node[1]] if node[0] == "ref" else cells_of(node[1], node[2])
        return [self._cache[c] for c in cells]

    def _func(self, fname, args):
        if fname not in ARITY:
            return NAME
        if fname == "IF":
            c = self._cond(self.ev(args[0]))
            if isinstance(c, Err):
                return c
            if c:
                return self.ev(args[1])
            return self.ev(args[2]) if len(args) == 3 else False
        if fname == "COUNT":
            n = 0
            for a in args:
                if a[0] in ("ref", "range"):
                    n += sum(1 for v in self._range_vals(a) if is_num(v))
                else:
                    v = self.ev(a)
                    n += 1 if (is_num(v) or isinstance(v, bool)) else 0
            return float(n)
        if fname in ("SUM", "MIN", "MAX", "AVERAGE"):
            nums = []
            for a in args:
                if a[0] in ("ref", "range"):
                    for v in self._range_vals(a):
                        if isinstance(v, Err):
                            return v
                        if is_num(v):
                            nums.append(v)
                else:
                    v = self.ev(a)
                    if isinstance(v, Err):
                        return v
                    if v is None:
                        continue
                    if isinstance(v, str):
                        return VALUE
                    nums.append(self._num(v))
            if fname == "SUM":
                return float(sum(nums))
            if fname == "MIN":
                return min(nums) if nums else 0.0
            if fname == "MAX":
                return max(nums) if nums else 0.0
            return sum(nums) / len(nums) if nums else DIV0
        if fname in ("AND", "OR"):
            vals = []
            for a in args:
                if a[0] in ("ref", "range"):
                    for v in self._range_vals(a):
                        if isinstance(v, Err):
                            return v
                        if is_num(v) or isinstance(v, bool):
                            vals.append(bool(v))
                else:
                    v = self.ev(a)
                    if isinstance(v, Err):
                        return v
                    if v is None:
                        continue
                    if isinstance(v, str):
                        return VALUE
                    vals.append(bool(v))
            if not vals:
                return VALUE
            return all(vals) if fname == "AND" else any(vals)
        if fname == "NOT":
            c = self._cond(self.ev(args[0]))
            return c if isinstance(c, Err) else (not c)
        if fname == "ABS":
            x = self._num(self.ev(args[0]))
            return x if isinstance(x, Err) else abs(x)
        if fname == "ROUND":
            x = self._num(self.ev(args[0]))
            if isinstance(x, Err):
                return x
            d = self._num(self.ev(args[1]))
            if isinstance(d, Err):
                return d
            d = int(d)
            q = Decimal(repr(x)).quantize(Decimal(1).scaleb(-d), rounding=ROUND_HALF_UP)
            return float(q)
        raise AssertionError(fname)

    # ---- graph tools
    def dependents(self, ref):
        key = parse_ref(ref)
        rev = {}
        for k, ds in self._deps.items():
            for d in ds:
                rev.setdefault(d, set()).add(k)
        seen, todo = set(), [key]
        while todo:
            for k in rev.get(todo.pop(), ()):
                if k not in seen:
                    seen.add(k)
                    todo.append(k)
        seen.discard(key)
        return [name(c, r) for c, r in sorted(seen, key=lambda x: (x[1], x[0]))]

    def fill(self, src, target):
        s = parse_ref(src)
        if ":" in target:
            a, b = target.split(":", 1)
            cells = cells_of(parse_ref(a), parse_ref(b))
        else:
            cells = [parse_ref(target)]
        raw = self._raw.get(s)
        for t in cells:
            if t == s:
                continue
            if isinstance(raw, str) and raw.startswith("="):
                self._store(t, "=" + shift(raw[1:], t[0] - s[0], t[1] - s[1]))
            else:
                self._store(t, raw)


def shift(text, dc, dr):
    out, last = [], 0
    for kind, tok, a, b in tokenize(text):
        if kind != "ref":
            continue
        c, r, ca, ra = ref_token(tok)
        nc, nr = (c if ca else c + dc), (r if ra else r + dr)
        out.append(text[last:a])
        if 1 <= nc <= MAX_COL and 1 <= nr <= MAX_ROW:
            out.append(f"{'$' if ca else ''}{num_to_col(nc)}{'$' if ra else ''}{nr}")
        else:
            out.append("#REF!")
        last = b
    out.append(text[last:])
    return "".join(out)
