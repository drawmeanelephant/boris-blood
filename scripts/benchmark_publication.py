"""Compare two release binaries on 1,999 distinct pages, including publication."""
import json
from pathlib import Path
import random
import statistics
import subprocess
import sys
import tempfile
import time


def build(binary, site):
    started = time.monotonic()
    output = subprocess.check_output(
        [binary, "build", "--quiet", "--input", "content", "--html-dir", "dist", "--timings"],
        cwd=site, timeout=120)
    elapsed = time.monotonic() - started
    counters = json.loads(output)["counters"]
    if counters["staged_page_writes"] != 1999:
        raise RuntimeError(counters)
    tree = {p.relative_to(site): p.read_bytes() for p in (site / "dist").rglob("*") if p.is_file()}
    return elapsed, tree


def main(before, after):
    with tempfile.TemporaryDirectory() as tmp:
        site = Path(tmp)
        layout = site / "themes/boris/layouts/main.html"
        layout.parent.mkdir(parents=True)
        layout.write_text("{{content}}\n")
        content = site / "content"
        content.mkdir()
        rng = random.Random(119)
        for i in range(1, 2000):
            body = f"Content {i} unique {rng.getrandbits(64):016x} and some markdown **bold** and `code`"
            (content / f"p{i}.md").write_text(f"---\ntitle: P{i}\n---\n# P{i}\n\n{body}\n")
        _, expected = build(before, site)
        for i in range(1, 2000):
            if f"Content {i} unique ".encode() not in expected[Path(f"dist/p{i}.html")]:
                raise RuntimeError(f"missing content for p{i}")
        results = {"baseline": [], "candidate": []}
        for _ in range(5):
            for label, binary in (("baseline", before), ("candidate", after)):
                elapsed, tree = build(binary, site)
                if tree != expected:
                    raise RuntimeError(f"{label} output changed")
                results[label].append(elapsed)
        for label, samples in results.items():
            print(label, statistics.median(samples), "seconds, runs", samples, flush=True)


if __name__ == "__main__":
    main(*(Path(arg).resolve() for arg in sys.argv[1:]))
