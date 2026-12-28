"""Compare context exports and failed re-publication with the pinned CLI."""
import argparse
from pathlib import Path
import shutil
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import cli_inventory as inventory


def exercise(binary, site, source, probes):
    site.mkdir()
    shutil.copytree(source, site / "content")
    if source.parent.name == "semantic-relations":
        shutil.copytree(source.parents[1] / "semantic-relations-invalid/content", site / "invalid")
    (site / "linked").symlink_to("content", target_is_directory=True)
    for probe in probes:
        yield inventory.run(binary, site, probe)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("corpus", "oracle", "candidate"):
        parser.add_argument("--" + name, type=Path, required=True)
    args = parser.parse_args()
    contracts = args.corpus / "docs/contracts/fixtures"
    cases = [
        (args.corpus / "fixtures/content/valid", [
            "--context", "--context --scope hierarchy-great-grandchild",
            "--context --scope nested", "--context --split-size 1000",
            "--context --scope missing", "--context --split-size 10",
            "--context-dir linked", "--context-dir content", "--context-dir ../outside",
            "--context --out ir", "--context --rag", "--context --bundles-only",
            "--context --report rep", "--context --llms", "--context --jobs 2",
        ]),
        (contracts / "semantic-relations/content", [
            "--context --context-dir=export --input=content --quiet",
            "--context --context-dir=export --input=invalid --quiet",
            "--context-dir=export --scope=guides/cache-v2", "--context-dir export --scope guides",
        ]),
        (contracts / "context-bundle-hostile/content", [
            "--context", "--context", "--context --scope guides/current --quiet",
            "--context --split-size=1024", "--context --scope ../bad",
        ]),
        (args.corpus / "content", ["--context"]),
    ]
    cases.extend((tree, ["--context"]) for tree in sorted(
        (args.corpus / "fixtures/hostile-output").glob("*/content")))
    count = 0
    for source, probes in cases:
        with tempfile.TemporaryDirectory() as tmp:
            site = Path(tmp) / "site"
            expected = list(exercise(args.oracle.resolve(), site, source, probes))
            shutil.rmtree(site)
            actual = exercise(args.candidate.resolve(), site, source, probes)
            for probe, zig, blood in zip(probes, expected, actual, strict=True):
                mismatches = [key for key in zig if zig[key] != blood[key]]
                if mismatches:
                    raise SystemExit(f"{source} {probe} differs in {mismatches}")
                count += 1
    print(f"{count} context comparisons matched")


if __name__ == "__main__":
    main()
