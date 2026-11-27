# sheet

A small spreadsheet engine, standard library only.

```python
from sheet import Sheet
s = Sheet()
s.set("A1", "2")
s.set("A2", "=A1*10")
s.get("A2")   # 20.0
```

Run the tests with `python3 -m pytest -q`.
