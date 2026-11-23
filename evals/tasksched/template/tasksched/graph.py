from .model import Task


def order(tasks: dict[str, Task]) -> list[str]:
    """Return an execution order in which every task comes after all of its dependencies."""
    done: list[str] = []

    def visit(name: str) -> None:
        if name in done:
            return
        for dep in sorted(tasks[name].deps):
            visit(dep)
        done.append(name)

    for name in sorted(tasks):
        visit(name)
    return done
