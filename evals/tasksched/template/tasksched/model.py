from dataclasses import dataclass, field


@dataclass
class Task:
    name: str
    deps: list[str] = field(default_factory=list)
    priority: int = 0
    duration: int = 1
