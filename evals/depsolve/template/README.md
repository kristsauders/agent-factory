# depsolve

Semantic versions, npm-style version ranges, and a dependency resolver. Standard library only.

```python
from depsolve import Range, Version, resolve
Range("^1.2.0").matches("1.4.0")   # True
resolve({"lib": {"1.0.0": {}, "1.1.0": {}}}, {"lib": "^1.0.0"})   # {"lib": "1.1.0"}
```

Run the tests with `python3 -m pytest -q`.
