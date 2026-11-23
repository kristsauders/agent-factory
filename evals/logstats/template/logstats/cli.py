import argparse

from .parse import parse_line
from .report import top_paths


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="logstats")
    ap.add_argument("file")
    ap.add_argument("--top", type=int, default=10)
    a = ap.parse_args(argv)
    entries = []
    with open(a.file) as f:
        for line in f:
            e = parse_line(line)
            if e:
                entries.append(e)
    for path, count in top_paths(entries, a.top):
        print(f"{count} {path}")
    return 0
