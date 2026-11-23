"""Hidden acceptance tests for the logstats task (never shown to the model)."""
import json
from datetime import datetime, timezone

import pytest

from logstats import parse_line, top_paths
from logstats.cli import main


def L(path="/a", status=200, size="10", ts="10/Oct/2026:13:55:36 +0000", ip="10.0.0.1", method="GET"):
    return f'{ip} - - [{ts}] "{method} {path} HTTP/1.1" {status} {size}'


def run(tmp_path, lines, *args):
    log = tmp_path / "access.log"
    log.write_text("\n".join(lines) + "\n")
    return main([str(log), *args])


# 1-3 parse_line
def test_dash_size():
    assert parse_line(L(size="-")).size == 0


def test_ts_utc_aware():
    e = parse_line(L(ts="10/Oct/2026:13:55:36 -0700"))
    assert e.ts == datetime(2026, 10, 10, 20, 55, 36, tzinfo=timezone.utc)
    assert e.ts.utcoffset().total_seconds() == 0


def test_ts_positive_offset_crosses_midnight():
    e = parse_line(L(ts="01/Jan/2027:01:30:00 +0200"))
    assert e.ts == datetime(2026, 12, 31, 23, 30, tzinfo=timezone.utc)


def test_query_string_stripped():
    assert parse_line(L(path="/search?q=x&page=2")).path == "/search"
    assert parse_line(L(path="/plain")).path == "/plain"


def test_still_rejects_garbage():
    assert parse_line("") is None
    assert parse_line("not a log line") is None


# 4 top_paths
def test_top_paths_ties_alphabetical():
    es = [parse_line(L(path=p)) for p in ["/z", "/b", "/a", "/z", "/b", "/a", "/c"]]
    assert top_paths(es, 3) == [("/a", 2), ("/b", 2), ("/z", 2)]
    assert top_paths(es, 10)[-1] == ("/c", 1)


def test_top_paths_counts_query_variants_together():
    es = [parse_line(L(path=p)) for p in ["/s?q=1", "/s?q=2", "/t"]]
    assert top_paths(es, 1) == [("/s", 2)]


@pytest.mark.parametrize("n", [0, -3])
def test_top_paths_bad_n(n):
    with pytest.raises(ValueError):
        top_paths([parse_line(L())], n)


# text output unchanged
def test_text_default(tmp_path, capsys):
    assert run(tmp_path, [L(path="/b"), L(path="/a"), L(path="/b")]) == 0
    assert capsys.readouterr().out == "2 /b\n1 /a\n"


# 5 since / until
TS = ["10/Oct/2026:19:59:59 +0000", "10/Oct/2026:20:00:00 +0000", "10/Oct/2026:21:00:00 +0000", "10/Oct/2026:22:00:01 +0000"]


def lines_ts():
    return [L(path=f"/p{i}", ts=t) for i, t in enumerate(TS)]


def test_since_inclusive_z(tmp_path, capsys):
    assert run(tmp_path, lines_ts(), "--since", "2026-10-10T20:00:00Z") == 0
    assert sorted(capsys.readouterr().out.split("\n")[:-1]) == ["1 /p1", "1 /p2", "1 /p3"]


def test_until_inclusive_offset(tmp_path, capsys):
    # 23:00:00+02:00 == 21:00:00Z
    assert run(tmp_path, lines_ts(), "--until", "2026-10-10T23:00:00+02:00") == 0
    assert sorted(capsys.readouterr().out.split("\n")[:-1]) == ["1 /p0", "1 /p1", "1 /p2"]


def test_since_until_naive_is_utc(tmp_path, capsys):
    assert run(tmp_path, lines_ts(), "--since", "2026-10-10T20:00:00", "--until", "2026-10-10T21:00:00") == 0
    assert sorted(capsys.readouterr().out.split("\n")[:-1]) == ["1 /p1", "1 /p2"]


def test_since_compares_converted_log_times(tmp_path, capsys):
    # 13:30 -0700 is 20:30Z, inside the range; 12:59 -0700 is 19:59Z, outside
    lines = [L(path="/in", ts="10/Oct/2026:13:30:00 -0700"), L(path="/out", ts="10/Oct/2026:12:59:00 -0700")]
    assert run(tmp_path, lines, "--since", "2026-10-10T20:00:00Z") == 0
    assert capsys.readouterr().out == "1 /in\n"


def test_bad_since_is_usage_error(tmp_path):
    with pytest.raises(SystemExit) as e:
        run(tmp_path, [L()], "--since", "yesterday")
    assert e.value.code == 2


# 6 json
def test_json(tmp_path, capsys):
    lines = [L(path="/a"), L(path="/a?x=1", status=304), L(path="/b", status=404), "garbage", "", L(path="/c", status=503)]
    assert run(tmp_path, lines, "--format", "json", "--top", "2") == 0
    out = capsys.readouterr().out
    d = json.loads(out)
    assert d == {"total": 4, "malformed": 1, "top": [{"path": "/a", "count": 2}, {"path": "/b", "count": 1}],
                 "status": {"2xx": 1, "3xx": 1, "4xx": 1, "5xx": 1}}


def test_json_status_keys_always_present(tmp_path, capsys):
    assert run(tmp_path, [L()], "--format", "json") == 0
    d = json.loads(capsys.readouterr().out)
    assert d["status"] == {"2xx": 1, "3xx": 0, "4xx": 0, "5xx": 0}
    assert d["total"] == 1 and d["malformed"] == 0


def test_json_respects_since(tmp_path, capsys):
    assert run(tmp_path, lines_ts() + ["junk"], "--format", "json", "--since", "2026-10-10T21:00:00Z") == 0
    d = json.loads(capsys.readouterr().out)
    assert d["total"] == 2 and d["malformed"] == 1


def test_text_format_explicit(tmp_path, capsys):
    assert run(tmp_path, [L(path="/x")], "--format", "text") == 0
    assert capsys.readouterr().out == "1 /x\n"


# 7 malformed / strict
def test_malformed_skipped_by_default(tmp_path, capsys):
    assert run(tmp_path, ["junk", L(path="/ok"), "more junk"]) == 0
    assert capsys.readouterr().out == "1 /ok\n"


def test_strict(tmp_path, capsys):
    assert run(tmp_path, [L(), "", L(), "bad line here", "also bad"], "--strict") == 2
    cap = capsys.readouterr()
    assert cap.out == ""
    assert "line 4: malformed" in cap.err
    assert "line 5" not in cap.err


def test_strict_clean_file_ok(tmp_path, capsys):
    assert run(tmp_path, [L(), "", L(path="/b")], "--strict") == 0
    assert capsys.readouterr().out == "1 /a\n1 /b\n"


def test_strict_json_also_fails(tmp_path, capsys):
    assert run(tmp_path, ["bad", L()], "--strict", "--format", "json") == 2
    cap = capsys.readouterr()
    assert cap.out == "" and "line 1: malformed" in cap.err
