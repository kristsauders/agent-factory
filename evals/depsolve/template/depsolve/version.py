"""Semantic versions: MAJOR.MINOR.PATCH[-prerelease][+build]."""
import functools
import re

_VERSION = re.compile(r"(\d+)\.(\d+)\.(\d+)(?:-([0-9A-Za-z.-]+))?(?:\+([0-9A-Za-z.-]+))?")


@functools.total_ordering
class Version:
    def __init__(self, major, minor, patch, pre="", build=""):
        self.major, self.minor, self.patch = major, minor, patch
        self.pre, self.build = pre, build

    @classmethod
    def parse(cls, text):
        if isinstance(text, Version):
            return text
        m = _VERSION.fullmatch(text.strip())
        if not m:
            raise ValueError(f"invalid version {text!r}")
        return cls(int(m.group(1)), int(m.group(2)), int(m.group(3)), m.group(4) or "", m.group(5) or "")

    def _key(self):
        return (self.major, self.minor, self.patch, self.pre, self.build)

    def __eq__(self, other):
        if isinstance(other, str):
            other = Version.parse(other)
        return self._key() == other._key()

    def __lt__(self, other):
        if isinstance(other, str):
            other = Version.parse(other)
        return self._key() < other._key()

    def __hash__(self):
        return hash(self._key())

    def __str__(self):
        s = f"{self.major}.{self.minor}.{self.patch}"
        if self.pre:
            s += "-" + self.pre
        if self.build:
            s += "+" + self.build
        return s

    def __repr__(self):
        return f"Version({str(self)!r})"
