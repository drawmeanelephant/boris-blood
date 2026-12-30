"""Compare HTML, XHTML and HTML 4.01 Strict output, reports and refusals."""
import argparse
import json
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


STRICT = "--target-profile default=html4-strict --report report.json"
DOCTYPE = b'<!DOCTYPE HTML PUBLIC "-//W3C//DTD HTML 4.01//EN" "http://www.w3.org/TR/html4/strict.dtd">'
DOCUMENT = DOCTYPE + b'\n<html><head><title>Example</title></head>\n<body><div>{{content}}</div></body></html>\n'


def strict_cases():
    sentinel = [("dist/index.html", b"prior publication\n")]
    for body in (b"<div>raw</div>", b"Raw <em>inline</em>", b"2. Not one",
                 b"# 2026", b"# Same\n\n# Same", b"# One\n\n<Aside id=\"one\">\nText\n</Aside>",
                 b"---\n\nLine  \nbreak", b"Note[^1] twice[^1].\n\n[^1]: Body.",
                 b"| H |\n|---|", b"# fn-1\n\nText[^1]\n\n[^1]: Note", b"## Foo {#1bad}",
                 b"![alt](https://example.test/image.png)", b"<Aside>\n<em>raw</em>\n</Aside>",
                 b"~~~html\n<div>literal</div>\n~~~", b"# Valid\n\n1. First"):
        for command in ("build --quiet", "validate"):
            yield f"{command} {STRICT}", dict(fixture(body + b"\n"), default_layout_bytes=DOCUMENT,
                                                existing_files=sentinel)

    for fragment in (b"<main></main>", b"<p hidden></p>", b"<p class='x'></p>",
                     b'<p id="a" id="b"></p>', b'<p id="123"></p>', b'<p id="title"></p>',
                     b"<div>&bogus;</div>", b"<p>&#xD800;</p>", b"<p>&#0;</p>", b"<p>&#x20;</p>",
                     b"<a><span><a></a></span></a>", b"<pre><code><sup></sup></code></pre>",
                     b"<ul></ul>", b"<p></b>", b"<p><div></div></p>", b"<img src=\"x\">",
                     b"<table></table>", b"<table><tbody><tr><td headers=\"missing\">Cell</td></tr></tbody></table>",
                     b"<table><tbody><tr><td headers=\"title\">Cell</td></tr></tbody></table>",
                     b"<div>" * 256 + b"</div>" * 256, b"<!-- comment -->"):
        layout = DOCUMENT.replace(b"{{content}}", fragment + b"{{content}}")
        yield f"build {STRICT}", dict(fixture(b"# Title\n"), default_layout_bytes=layout,
                                      existing_files=sentinel)

    for layout in (LAYOUT, DOCUMENT.replace(b"<title>Example</title>", b""),
                   DOCUMENT.replace(b"</head>", b"<title>Again</title></head>"),
                   DOCUMENT.replace(b"<body>", b"<body>text"), DOCUMENT + b"<html>",
                   DOCUMENT.replace(b"</html>", b"")):
        yield f"validate {STRICT}", dict(fixture(b"# Title\n"), default_layout_bytes=layout)

    for ogp in ("optional", "required"):
        profile = {"format": "boris-publication-profile", "schema_version": 1,
                   "targets": [{"name": "default", "output": "dist", "theme": "themes/html4-strict",
                                "html_profile": "html4_strict",
                                "head": {"enabled": True, "base_url": "https://example.com", "ogp": ogp}}]}
        for command in ("plan", "build --quiet --report report.json", "validate --report report.json"):
            yield f"{command} --profile p.json", dict(files=[("index.md", b"# Title\n")], omit_static=True,
                                                       existing_files=[("p.json", json.dumps(profile).encode())])


def cases(corpus):
    yield from strict_cases()
    base = "https://example.github.io/project"
    for image in ("og-card.png", "missing.png", None):
        defaults = {"description": 'Fallback & "quoted"', "twitter_card": "summary_large_image"}
        if image:
            defaults["image"] = {"source": "static", "path": image, "alt": "A & B"}
        profile = {"format": "boris-publication-profile", "schema_version": 1,
                   "site": {"url": base},
                   "publication": {"target": "github-pages", "base_url": base,
                                   "origin": "https://example.github.io", "base_path": "/project"},
                   "targets": [{"name": "public", "output": "dist", "public": True,
                                "theme": "themes/boris", "static": {"dir": "static"},
                                "sitemap": {"path": "sitemap.xml"},
                                "head": {"enabled": True, "base_url": base, "defaults": defaults}}]}
        for command in ("plan", "build --quiet", "validate"):
            yield f"{command} --profile pages.json", dict(
                content=str(corpus / "content"), existing_files=[("pages.json", json.dumps(profile).encode())])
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
        if probe.endswith("--profile pages.json"):
            defaults = json.loads(case["existing_files"][0][1])["targets"][0]["head"]["defaults"]
            valid = defaults.get("image", {}).get("path") == "og-card.png"
            assert zig["exit"] == (0 if valid or probe.startswith("plan") else 1), zig["stderr"]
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
