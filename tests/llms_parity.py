"""Compare offline llms.txt bytes, diagnostics and preservation across runs."""
import argparse
from pathlib import Path
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import cli_inventory as inventory
import parity


def exercise(binary, site, corpus, case, probes):
    parity.assemble_site(str(site), case, str(corpus))
    (site / "linked").symlink_to("content", target_is_directory=True)
    (site / "alias").symlink_to("content/root.md")
    (site / "reserved.boris-stage").symlink_to("content/root.md")
    (site / "invalid").mkdir()
    (site / "invalid/bad.md").write_text("---\nparent: missing\n---\n")
    for probe in probes:
        before = parity.snapshot(site)
        result = inventory.run(binary, site, probe)
        if result["exit"] and result["tree"] != before:
            raise AssertionError(f"{binary} changed the site on failure for {probe}")
        yield result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("corpus", "oracle", "candidate"):
        parser.add_argument("--" + name, type=Path, required=True)
    args = parser.parse_args()
    corpus = args.corpus.resolve()
    parity.verify_pin(str(corpus), str(Path(__file__).resolve().parents[1]))
    cases = [(case, ["--llms", "--llms-path=offline/ai.txt --quiet"])
             for case in parity.corpus_cases(str(corpus))]
    cases.append(({"name": "offline", "files": [
        ("root.md", b"---\ntitle: Root [guide]\n---\n# Heading\n* * *\nOne\tline\nand (two).\n---\nAfter"),
        ("nested/a.md", b"---\nparent: root\n---\n" + b"a" * 239 + "é".encode()),
        ("empty.md", b"# Heading\n"),
    ]}, [
        "--llms", "--llms", "--llms --quiet", "--llms --input invalid",
        "--llms-path export/ai.txt", "--llms --llms-path=export/ai.txt --quiet",
        "--llms-path export/ai.txt --input invalid --quiet", "--llms-path llms.txt/file",
        "--llms-path linked/../file", "--llms-path reserved", "--llms-path linked/file", "--llms-path alias", "--llms-path content/file",
        "--llms-path ../outside", "--llms-path /absolute", "--llms-path .",
        "--llms-path", "--llms-path=", "--llms --llms", "--llms-path x --llms-path y",
        "--llms --input /absolute", "--llms --input missing", "build --llms",
        "--llms --jobs 2", "--llms --watch", "--llms --incremental", "--llms --fail-on-draft",
        "--llms --html", "--llms --out ir", "--llms --no-rag", "--llms --rag",
        "--llms --context", "--llms --rss", "--llms --sitemap", "--llms --profile p",
        "--llms --target-profile default=html", "--llms --target-profile bad",
        "--llms --scope root", "--llms --static-dir assets", "--llms --report results",
    ]))
    count = 0
    for case, probes in cases:
        with tempfile.TemporaryDirectory() as tmp:
            oracle = exercise(args.oracle.resolve(), Path(tmp) / "oracle", corpus, case, probes)
            candidate = exercise(args.candidate.resolve(), Path(tmp) / "candidate", corpus, case, probes)
            for probe, zig, blood in zip(probes, oracle, candidate, strict=True):
                diffs = parity.compare_results(zig, blood, case)
                if diffs:
                    raise SystemExit(f"{case['name']} {probe} differs in {diffs}")
                count += 1
    print(f"{count} llms comparisons matched")
    # Candidate-only safety checks. The pinned oracle crashes on a trailing slash.
    with tempfile.TemporaryDirectory() as tmp:
        site = Path(tmp)
        (site / "content").mkdir()
        (site / "content/page.md").write_text("# Page")
        (site / "existing").mkdir()
        (site / "existing/marker").write_text("keep")
        before = parity.snapshot(site)
        for dest, code in (("existing", 3), ("existing/", 2)):
            result = inventory.run(args.candidate.resolve(), site, f"--llms-path {dest}")
            if result["exit"] != code or result["tree"] != before:
                raise SystemExit(f"unsafe directory handling for {dest}")
    print("2 candidate-only directory preservation checks passed")


if __name__ == "__main__":
    main()
