"""Check the status colours in ``docs/end_to_end_pipeline.md`` against GitHub (ADR 0030).

People colour the boxes. This script reads each box's class, status words and issue numbers,
compares them with GitHub issues and issue branches, and exits 1 if any box is out of date.

    python3 scripts/pipeline_status.py               # check every box
    python3 scripts/pipeline_status.py --closing 47  # in a PR: treat #47 as already closed

Needs the ``gh`` CLI, signed in.
"""
import argparse
import json
import re
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
DOC = REPO / "docs" / "end_to_end_pipeline.md"
# Class -> the words that may end a box's label. `source` boxes carry no status.
STATUS_WORDS = {
    "done": ("done",),
    "doing": ("in progress", "partly built"),
    "todo": ("not started",),
    "source": (),
}
NO_ISSUE = "no issue yet"
_BOX = re.compile(r'\b(\w+)\["([^"]*)"\](?::::(\w+))?')


@dataclass(frozen=True)
class Box:
    id: str
    label: str
    status: str
    issues: tuple[int, ...]

    @property
    def words(self) -> str:
        return self.label.split("<br/>")[-1].strip()


def parse(text: str) -> list[Box]:
    """Every box in the document's Mermaid diagrams, subgraph titles excluded."""
    boxes = []
    for block in re.findall(r"```mermaid\n(.*?)```", text, re.S):
        for line in block.splitlines():
            if line.strip().startswith("subgraph"):
                continue
            for box_id, label, status in _BOX.findall(line):
                boxes.append(Box(box_id, label, status, tuple(map(int, re.findall(r"#(\d+)", label)))))
    return boxes


def problems(boxes: list[Box], closed: set[int], started: set[int]) -> list[str]:
    """What is out of date. ``started`` holds issues with a branch."""
    found = []
    for box in boxes:
        def report(message):
            found.append(f"{box.id} ({box.label.split('<br/>')[0]}): {message}")

        if box.status not in STATUS_WORDS:
            report(f"class {box.status!r} is not one of {', '.join(STATUS_WORDS)}")
            continue
        if box.status == "source":
            continue
        if box.words not in STATUS_WORDS[box.status]:
            report(f"class {box.status} must end with {' or '.join(map(repr, STATUS_WORDS[box.status]))}")
        still_open = [n for n in box.issues if n not in closed]
        if box.status == "done":
            if still_open:
                report(f"done, but {_refs(still_open)} is open")
        elif not box.issues:
            if NO_ISSUE not in box.label:
                report(f"name its issue, or write '{NO_ISSUE}'")
        elif not still_open:
            report(f"{_refs(box.issues)} is closed; mark it done or name the issue for what is left")
        elif box.words != "in progress" and started.intersection(still_open):
            report(f"{_refs(sorted(started.intersection(still_open)))} has a branch; mark it in progress")
        elif box.words == "in progress" and not started.intersection(still_open):
            report(f"in progress, but {_refs(still_open)} has no branch")
    return found


def _refs(issues) -> str:
    return ", ".join(f"#{n}" for n in issues)


def _run(*command: str) -> str:
    return subprocess.run(command, cwd=REPO, check=True, capture_output=True, text=True).stdout


def fetch_state() -> tuple[set[int], set[int]]:
    """Closed issues, and issues with a local or remote ``<N>-<slug>`` branch."""
    closed = json.loads(_run("gh", "issue", "list", "--state", "closed", "--limit", "1000",
                             "--json", "number"))
    remote = _run("git", "ls-remote", "--heads", "origin")
    local = _run("git", "branch", "--format=%(refname)")
    return ({i["number"] for i in closed},
            {int(n) for n in re.findall(r"refs/heads/(\d+)-", remote + local)})


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Check the pipeline diagram's status colours.")
    p.add_argument("--closing", nargs="+", type=int, default=[], metavar="N",
                   help="issues this PR closes, treated as closed")
    args = p.parse_args(argv)
    boxes = parse(DOC.read_text())
    closed, started = fetch_state()
    found = problems(boxes, closed | set(args.closing), started)
    print("\n".join(found) if found else f"{len(boxes)} boxes checked, no problems")
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())
