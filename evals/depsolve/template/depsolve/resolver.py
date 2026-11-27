"""Pick one version of every needed package."""
from .ranges import Range


class ResolutionError(Exception):
    pass


def resolve(registry, requirements):
    """registry: {name: {version: {dependency: range}}}; requirements: {name: range}. Returns {name: version}."""
    picked = {}
    queue = list(requirements.items())
    while queue:
        name, rng = queue.pop(0)
        r = Range(rng)
        if name in picked:
            if not r.matches(picked[name]):
                raise ResolutionError(f"conflict on {name}")
            continue
        version = r.max_satisfying(registry.get(name, {}))
        if version is None:
            raise ResolutionError(f"no version of {name} matches {rng}")
        picked[name] = version
        queue += list(registry[name][version].items())
    return picked
