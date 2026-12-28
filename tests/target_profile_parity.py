"""Compare profile selection, XHTML serialization and refusal diagnostics."""
import argparse
from pathlib import Path
import sys
import tempfile
import shutil

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import cli_inventory as inventory


PAGE = b"""# Notes

Read[^a] twice[^a].\x20\x20
Then see `<em>literal</em>`.

[^a]: Text & **emphasis**.

---

<Aside kind="tip">
See this[^b].

[^b]: Also a note.
</Aside>
"""
LAYOUT = b'<html xmlns="http://www.w3.org/1999/xhtml"><head><title>{{title}}</title></head><body>{{content}}</body></html>\n'
PROFILE = "--target-profile default=xhtml"
BOTH = ("build --target-profile xml=xhtml --target web=site --target xml=book "
        "--target-profile=web=html")
PROBES = [
    BOTH, PROFILE, "--target-profile=default=xhtml", "build --target-profile=default=xhtml", "build --target-profile default=html",
    f"{PROFILE} --html-dir book", f"validate {PROFILE} --report report.json",
    f"build {PROFILE} --incremental", f"build {PROFILE} --report report.json",
    f"build {PROFILE} --target-layout default=themes/boris/layouts/main.html",
    f"build {PROFILE} --layout-rule default id:home themes/boris/layouts/main.html",
    f"build {PROFILE} --no-rag", f"build {PROFILE} --sitemap --site-url https://example.test/",
    "build --target foo=site --target-profile foo=xhtml",
    "build --target-profile", "build --target-profile=", "build --target-profile default",
    "build --target-profile default=", "build --target-profile =xhtml",
    "build --target-profile default=sgml", "build --target-profile ../bad=xhtml",
    "build --target-profile default=html=xhtml", "build --target-profile missing=xhtml",
    f"build {PROFILE} --target web=site", f"build {PROFILE} --target-profile default=html",
    f"validate {PROFILE} --profile p", f"check {PROFILE}", f"graph {PROFILE}",
    *[f"build {PROFILE} {flag}" for flag in ("--out ir", "--rag", "--context", "--llms", "--rss")],
]


def cases(corpus):
    for root in ("docs/contracts/fixtures/valid/content", "content"):
        for probe in (f"build {PROFILE}", f"validate {PROFILE} --report report.json"):
            yield probe, dict(content=str(corpus / root))

    for probe in PROBES:
        yield probe, fixture(PAGE)
    for raw in (b"Before <em>raw</em> after", b"<div>block</div>"):
        for probe in (BOTH, "build", f"build {PROFILE}", f"validate {PROFILE} --report report.json"):
            yield probe, fixture(raw + b"\n")


def fixture(page):
    return dict(files=[("index.md", page)], omit_themes=True, omit_static=True,
                default_layout_bytes=LAYOUT)


def profile_switch(binary, site, corpus):
    inventory.parity.assemble_site(str(site), fixture(PAGE), str(corpus))
    rows = [inventory.run(binary, site, f"build --quiet --incremental --target-profile default={profile}")
            for profile in ("html", "xhtml", "html")]
    pages = [row["tree"]["dist/index.html"] for row in rows]
    assert all(row["exit"] == 0 for row in rows)
    assert pages[0] != pages[1] and pages[0] == pages[2]
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("corpus", "oracle", "candidate"):
        parser.add_argument("--" + name, type=Path, required=True)
    args = parser.parse_args()
    args.oracle = args.oracle.resolve()
    args.candidate = args.candidate.resolve()
    inventory.parity.verify_pin(str(args.corpus), str(Path(__file__).resolve().parents[1]))
    failures = 0
    for count, (probe, case) in enumerate(cases(args.corpus), 1):
        zig, blood, fields = inventory.compare_probe(args, case, probe)
        if probe == BOTH and case == fixture(PAGE):
            assert zig["exit"] == 0 and zig["tree"]["site/index.html"] != zig["tree"]["book/index.html"]
        if fields:
            print(probe, *inventory.parity.compare_results(zig, blood), sep="\n  ")
            failures += 1
    with tempfile.TemporaryDirectory() as tmp:
        site = Path(tmp) / "site"
        expected = profile_switch(args.oracle, site, args.corpus)
        shutil.rmtree(site)
        actual = profile_switch(args.candidate, site, args.corpus)
        for step, (zig, blood) in enumerate(zip(expected, actual, strict=True), 1):
            count += 1
            if zig != blood:
                print(f"incremental profile switch step {step}", *inventory.parity.compare_results(zig, blood))
                failures += 1
    if failures:
        raise SystemExit(f"{failures} target profile mismatches")
    print(f"{count} target profile comparisons matched")


if __name__ == "__main__":
    main()
