from logstats import parse_line, top_paths
from logstats.cli import main

LINE = '10.0.0.1 - - [10/Oct/2026:13:55:36 +0000] "GET /index.html HTTP/1.1" 200 2326'


def test_parse_line():
    e = parse_line(LINE)
    assert (e.ip, e.method, e.path, e.status, e.size) == ("10.0.0.1", "GET", "/index.html", 200, 2326)


def test_garbage_is_none():
    assert parse_line("hello") is None


def test_cli(tmp_path, capsys):
    log = tmp_path / "a.log"
    log.write_text(LINE + "\n" + LINE + "\n" + LINE.replace("/index.html", "/b") + "\n")
    assert main([str(log), "--top", "1"]) == 0
    assert capsys.readouterr().out == "2 /index.html\n"
