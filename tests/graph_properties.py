#!/usr/bin/env python3
"""Check bounded parent graphs against an independent topology model."""

import itertools
import re
import subprocess
import sys
import tempfile
from pathlib import Path


def reference(parents):
    problems = set()
    for start, parent in enumerate(parents):
        if parent == start:
            problems.add("EPARENTSELF")
        elif parent == len(parents):
            problems.add("EPARENTMISSING")
        seen = set()
        node = start
        while node is not None and node < len(parents):
            if node in seen:
                problems.add("EPARENTCYCLE")
                break
            seen.add(node)
            next_node = parents[node]
            if next_node == node:
                break
            node = next_node
    return problems


def check_graph(binary, site, parents):
    content = site / "content"
    for path in content.glob("*.md"):
        path.unlink()
    for index, parent in enumerate(parents):
        field = "" if parent is None else f"parent: n{parent}\n"
        (content / f"n{index}.md").write_text(
            f"---\n{field}---\n# Page {index}\n", encoding="utf-8")
    result = subprocess.run(
        [binary, "validate", "--input", "content", "--html-layout", "layout.html"],
        cwd=site, capture_output=True, timeout=15)
    codes = set(re.findall(r"error: (E[A-Z]+):", result.stderr.decode("utf-8")))
    expected = reference(parents)
    if result.returncode != (1 if expected else 0) or codes != expected:
        raise AssertionError(
            f"parents={parents}: expected {expected}, got exit={result.returncode} "
            f"codes={codes}, stderr={result.stderr!r}")


def main(binary):
    binary = str(Path(binary).resolve())
    count = 0
    with tempfile.TemporaryDirectory(prefix="boris-graph-properties-") as root:
        site = Path(root)
        content = site / "content"
        content.mkdir()
        (site / "layout.html").write_text("{{content}}", encoding="utf-8")
        # None means no parent; 3 denotes a missing ID. This exhausts every
        # directed graph of three distinct pages, including mixed failures.
        for parents in itertools.product((None, 0, 1, 2, 3), repeat=3):
            check_graph(binary, site, parents)
            count += 1
        larger = [
            (None, *range(15)),
            (None, *([0] * 31)),
            tuple(range(1, 12)) + (0,),
            (None, 0, 1, 4, 3, 6, 5, 16, None, 8, 9, 10, 11, 12, 13, 14),
        ]
        for parents in larger:
            check_graph(binary, site, parents)
            count += 1

        for path in content.glob("*.md"):
            path.unlink()
        (content / "a.md").write_text("---\nid: shared\n---\n# A\n", encoding="utf-8")
        (content / "b.md").write_text("---\nid: shared\n---\n# B\n", encoding="utf-8")
        result = subprocess.run(
            [binary, "validate", "--input", "content", "--html-layout", "layout.html"],
            cwd=site, capture_output=True, timeout=15)
        if result.returncode != 1 or b"error: EDUPLICATEID:" not in result.stderr:
            raise AssertionError(f"duplicate IDs: exit={result.returncode}, stderr={result.stderr!r}")
        count += 1
    print(f"graph properties passed: {count} topologies")


if __name__ == "__main__":
    main(sys.argv[1])
