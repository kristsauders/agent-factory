# tasksched

A tiny build-task scheduler (Python 3.11+, standard library only). Run the tests with `python3 -m pytest -q`.

Task file format, one task per line:

    name: dep1, dep2 [priority=2] [duration=5]
