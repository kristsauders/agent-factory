import re

from .model import Task

_OPT = re.compile(r"\[(\w+)=(-?\d+)\]")


def parse(text: str) -> dict[str, Task]:
    """Parse a task file (see README) into {name: Task}."""
    tasks: dict[str, Task] = {}
    for line in text.splitlines():
        if not line.strip():
            continue
        name, _, rest = line.partition(":")
        opts = {k: int(v) for k, v in _OPT.findall(rest)}
        rest = _OPT.sub("", rest)
        deps = [d for d in rest.split(",") if d]
        tasks[name.strip()] = Task(name.strip(), deps, opts.get("priority", 0), opts.get("duration", 1))
    return tasks
