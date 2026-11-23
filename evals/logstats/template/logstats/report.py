from collections import Counter

from .parse import Entry


def top_paths(entries: list[Entry], n: int = 10) -> list[tuple[str, int]]:
    """The n most requested paths as (path, count), most requested first."""
    return Counter(e.path for e in entries).most_common(n)
