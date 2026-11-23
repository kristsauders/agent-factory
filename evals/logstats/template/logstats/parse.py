import re
from dataclasses import dataclass
from datetime import datetime

# 127.0.0.1 - frank [10/Oct/2026:13:55:36 -0700] "GET /index.html HTTP/1.1" 200 2326
_LINE = re.compile(r'(\S+) \S+ \S+ \[([^\]]+)\] "(\S+) (\S+) [^"]*" (\d{3}) (\S+)')


@dataclass
class Entry:
    ip: str
    ts: datetime
    method: str
    path: str
    status: int
    size: int


def parse_line(line: str) -> Entry | None:
    """Parse one log line; return None if it is not a valid log line."""
    m = _LINE.match(line)
    if not m:
        return None
    ip, ts, method, path, status, size = m.groups()
    when = datetime.strptime(ts.split()[0], "%d/%b/%Y:%H:%M:%S")
    return Entry(ip, when, method, path, int(status), int(size))
