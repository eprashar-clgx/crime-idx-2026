import importlib.util
import sys
from pathlib import Path

_path = Path(__file__).resolve().parents[1] / "scripts/pipeline_status.py"
_spec = importlib.util.spec_from_file_location("pipeline_status", _path)
status = importlib.util.module_from_spec(_spec)
sys.modules["pipeline_status"] = status
_spec.loader.exec_module(status)


def _box(cls, words, refs="(#1)"):
    return f'A["SQL: thing<br/>{refs}<br/>{words}"]:::{cls}'


def _problems(line, closed=(), started=()):
    boxes = status.parse(f"```mermaid\nflowchart LR\n{line}\n```")
    return status.problems(boxes, set(closed), set(started))


def test_parse_reads_boxes_on_one_line_and_skips_subgraph_titles():
    text = ('```mermaid\nsubgraph X["1. Sources"]\n'
            'S1["Portal"]:::source --> I1["Raw (#2, #30)<br/>done"]:::done\n```\n'
            'Y["not a diagram (#9)"]:::todo')
    boxes = status.parse(text)
    assert [(b.id, b.status, b.issues) for b in boxes] == [("S1", "source", ()), ("I1", "done", (2, 30))]


def test_up_to_date_boxes_pass():
    assert _problems(_box("done", "done"), closed=[1]) == []
    assert _problems(_box("doing", "in progress"), started=[1]) == []
    assert _problems(_box("doing", "partly built")) == []
    assert _problems(_box("todo", "not started")) == []
    assert _problems(_box("todo", "not started", "no issue yet")) == []


def test_out_of_date_boxes_are_reported():
    assert "is open" in _problems(_box("done", "done"))[0]
    assert "is closed" in _problems(_box("doing", "in progress"), closed=[1])[0]
    assert "is closed" in _problems(_box("todo", "not started"), closed=[1])[0]
    assert "has a branch" in _problems(_box("todo", "not started"), started=[1])[0]
    assert "has no branch" in _problems(_box("doing", "in progress"))[0]
    assert "name its issue" in _problems(_box("todo", "not started", "nothing"))[0]
    assert "must end with" in _problems(_box("done", "not started"), closed=[1])[0]
    assert "is not one of" in _problems('A["No class"]')[0]


def test_box_with_several_issues_stays_open_until_all_close():
    line = _box("doing", "partly built", "(#1, #2)")
    assert _problems(line, closed=[1]) == []
    assert "is closed" in _problems(line, closed=[1, 2])[0]
