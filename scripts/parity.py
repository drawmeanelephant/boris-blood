#!/usr/bin/env python3
"""Differential parity runner for graph/IR/check, validation, and HTML slices.

Compares two boris binaries on identical inputs in isolated temporary
sites. The oracle is a reviewed Zig revision built from a clean export
(see docs/ORACLE.md); this runner never writes into either source tree.

Per case and command it captures exit code, raw stdout and stderr bytes,
and the full output tree (relative paths, directories, and sha256).
Read-only validation cases also compare before/after snapshots so
identical unwanted writes fail. Any difference fails with the first
differing item named. Inputs are copied byte-for-byte, including invalid
UTF-8 fixtures, and nothing is trimmed, decoded or normalized before
comparison.

The corpus must match docs/oracle-corpus.sha256, and neither source tree
may change during a run.

Exit status: 0 parity, 1 a comparison failed, 2 the run itself is invalid
(missing binary, crash, timeout, unpinned corpus, modified source tree).

Usage:
  scripts/parity.py --oracle BIN --candidate BIN --corpus EXPORT_DIR
  scripts/parity.py --self-test --oracle BIN --corpus EXPORT_DIR
  scripts/parity.py --write-pin --corpus EXPORT_DIR
"""
import argparse
import glob
import hashlib
import os
import shutil
import subprocess
import sys
import json
import tempfile

from edge_sites import EDGE_LAYOUT, edge_layouts, edge_sites

PIN_FILE = "docs/oracle-corpus.sha256"
PINNED_PATHS = ["LICENSE", "build.zig.zon", "content", "docs/contracts/fixtures",
                "fixtures", "static", "test/fixtures", "themes"]
# Build products and caches; everything else in a source tree must stay put.
VOLATILE_DIRS = {".git", ".blood", ".zig-cache", "zig-cache", "zig-out", "zig-pkg",
                 "oracle-src", "__pycache__"}


class InvalidRun(Exception):
    """The harness could not produce a trustworthy comparison."""


COMMANDS = {
    "validate": ["validate"],
    "validate-quiet": ["validate", "--quiet"],
    "validate-explicit": ["validate", "--html-dir", "dist", "--html-layout", "layouts/main.html", "--quiet"],
    "validate-collision": ["validate", "--html-dir", "content", "--quiet"],
    "ir": ["--out", "ir", "--no-rag"],
    "ir-quiet": ["--out", "ir", "--no-rag", "--quiet"],
    "check": ["check"],
    "check-quiet": ["check", "--quiet"],
    "check-fail-unreferenced": ["check", "--fail-on-unreferenced"],
    "check-fail-unlinked": ["check", "--fail-on-unlinked"],
    "check-fail-flat-graph": ["check", "--fail-on-flat-graph"],
    "check-fail-zero-includes": ["check", "--fail-on-zero-includes"],
    "check-fail-zero-relations": ["check", "--fail-on-zero-relations"],
    "check-fail-draft": ["check", "--fail-on-draft"],
    "check-fail-stale": ["check", "--fail-on-stale"],
    "build": [],
    "graph": ["graph"],
    "graph-dot": ["graph", "--format", "dot"],
    "impact": ["impact", "{impact_id}"],
    "impact-json": ["impact", "{impact_id}", "--format", "json"],
    "check-json": ["check", "--format", "json"],
    "check-json-fail": ["check", "--format", "json", "--fail-on-unreferenced"],
    "plan": ["plan", "--profile", "profile.json"],
    "check-stale": ["check", "--as-of", "2026-12-26", "--max-age-days", "30"],
    "check-stale-fail": ["check", "--as-of", "2026-12-26", "--max-age-days", "30", "--fail-on-stale"],
    "proof-verify": ["proof", "verify"],
    "proof-verify-maxw0": ["proof", "verify", "--max-warnings", "0"],
    "proof-verify-block": ["proof", "verify", "--block-code", "HTML_DUPLICATE_ID"],
    "html": ["build", "--html-dir", "dist", "--html-layout", "layouts/main.html", "--quiet"],
    "html-nonquiet": ["build", "--html-dir", "dist", "--html-layout", "layouts/main.html"],
    "spike-validate": ["--flavor=gfm", "validate"],
}
HTML_COMMANDS = ["html", "html-nonquiet"]
AUXILIARY_COMMANDS = ["validate-explicit", "validate-collision"]
SPIKE_COMMANDS = ["spike-validate"]
GRAPH_COMMANDS = ["graph", "graph-dot"]
IMPACT_COMMANDS = ["impact", "impact-json"]
CHECK_JSON_COMMANDS = ["check-json", "check-json-fail"]
PLAN_COMMANDS = ["plan"]
CHECK_STALE_COMMANDS = ["check-stale", "check-stale-fail"]
PROOF_COMMANDS = ["proof-verify", "proof-verify-maxw0", "proof-verify-block"]
DEFAULT_COMMANDS = [name for name in COMMANDS if name not in HTML_COMMANDS + AUXILIARY_COMMANDS + SPIKE_COMMANDS + GRAPH_COMMANDS + IMPACT_COMMANDS + CHECK_JSON_COMMANDS + PLAN_COMMANDS + CHECK_STALE_COMMANDS + PROOF_COMMANDS]
M2_COMMANDS = [name for name in DEFAULT_COMMANDS if name != "build"]


def corpus_cases(corpus):
    cases = []
    def add(name, content_rel):
        cases.append({"name": name, "content": os.path.join(corpus, content_rel)})
    add("fixtures-valid", "fixtures/content/valid")
    add("unicode-smuggling", "fixtures/hostile-output/unicode-smuggling/content")
    add("line-separator", "fixtures/hostile-output/line-separator/content")
    add("contract-valid", "docs/contracts/fixtures/valid/content")
    add("case-id-collision", "docs/contracts/fixtures/case-id-collision/content")
    add("unicode-id-collision", "docs/contracts/fixtures/unicode-id-collision/content")
    add("graph-native", "docs/contracts/fixtures/graph-native-dependencies/content")
    add("semantic", "docs/contracts/fixtures/semantic-relations/content")
    add("semantic-invalid", "docs/contracts/fixtures/semantic-relations-invalid/content")
    add("source-model-invalid", "docs/contracts/fixtures/source-model-invalid/content")
    add("wiki-heading-valid", "docs/contracts/fixtures/wiki-heading-fragments/content")
    add("repo-content", "content")
    inv = os.path.join(corpus, "fixtures/content/invalid")
    for entry in sorted(os.listdir(inv)):
        add("invalid-" + entry.replace(".md", ""), "fixtures/content/invalid/" + entry)
    return cases


def synthetic_cases():
    ordered = [
        ("z.md", b"# Z\n"),
        ("nested/m.md", b"# M\n\n[[a]]\n"),
        ("a.md", b"---\nparent: z\n---\n# A\n"),
    ]
    depth = [("index.md", b"{{include includes/i00.md}}\n")]
    for i in range(35):
        next_line = ("{{include includes/i%02d.md}}\n" % (i + 1)) if i < 34 else "# End\n"
        depth.append(("includes/i%02d.md" % i,
                      ("# I%02d\n" % i).encode() + next_line.encode()))
    return [
        {"name": "portable-id-precedence", "content": None,
         "files": [("a.md", "---\nid: å\n---\n# A\n".encode()),
                   ("b.md", "---\nid: Å\n---\n# B\n".encode()),
                   ("c.md", "---\nid: Å\n---\n# C\n".encode())]},
        {"name": "portable-id-topology", "content": None,
         "files": [("a.md", "---\nid: å\n---\n# A\n".encode()),
                   ("b.md", "---\nid: Å\nparent: missing\n---\n# B\n".encode())]},
        {"name": "invalid-source-path", "content": None,
         "files": [("my page.md", b"# Hi\n")]},
        {"name": "mixed-parse", "content": None,
         "files": [("a.md", b"# A\n"),
                   ("b.md", b"---\ntitle: x\ntitle: y\n---\n# B\n")]},
        {"name": "creation-forward", "content": None, "files": ordered},
        {"name": "creation-reversed", "content": None, "files": list(reversed(ordered))},
        {"name": "wiki-nearest", "content": None,
         "files": [("index.md", b"# Home\n\n[[guides/intor]]\n"),
                   ("guides/intro.md", b"# Intro\n")]},
        {"name": "semantic-duplicate", "content": None,
         "files": [("a.md", b"# A\n"),
                   ("b.md", b"---\nrelations: [depends_on=a, depends_on=a]\n---\n# B\n")]},
        {"name": "include-cycle", "content": None,
         "files": [("index.md", b"{{include includes/a.md}}\n"),
                   ("includes/a.md", b"{{include includes/b.md}}\n"),
                   ("includes/b.md", b"{{include includes/a.md}}\n")]},
        {"name": "include-depth", "content": None, "files": depth},
        {"name": "include-bytes", "content": None,
         "files": [("index.md", b"# Home\n{{include includes/large.md}}\n"),
                   ("includes/large.md", b"x" * (16 * 1024 * 1024 + 1))]},
        {"name": "symlink-file", "content": None,
         "files": [("real.md", b"# Real\n"), ("actual/page.md", b"# Page\n")],
         "symlinks": [("real.md", "link.md")]},
        {"name": "symlink-dir", "content": None,
         "files": [("real.md", b"# Real\n"), ("actual/page.md", b"# Page\n")],
         "symlinks": [("actual", "linked")]},
        {"name": "wiki-repeated-via-include", "content": None,
         "files": [("index.md", b"---\nid: index\ntitle: Home\n---\n\n# Home\n\n"
                                b"[[guides/target#section-one]] via direct\n\n{{include includes/blurb.md}}\n"),
                   ("includes/blurb.md",
                    b"Repeated via include: [[guides/target#section-one|Section from include]]\n"),
                   ("guides/target.md", b"---\nid: guides/target\ntitle: Target\n---\n\n"
                                        b"# Target Page\n\n## Section One\n\nBody\n")]},
        {"name": "inline-asides", "content": None,
         "files": [("index.md", b"# Home\n\n<Aside kind=\"note\">\nparent: not-a-parent\n</Aside>\n")]},
    ]


def html_cases(corpus):
    fixture = os.path.join(corpus, "test/fixtures/html")
    def make(name, commands):
        return {
            "name": "html-" + name,
            "content": os.path.join(fixture, "content"),
            "layout": os.path.join(fixture, "layouts/main.html"),
            "commands": commands,
        }
    cases = [make("explicit", ["html", "html-nonquiet"])]
    cases[0].pop("page_routes", None)
    for name, data in [
        ("missing-marker", b"<html></html>\n"),
        ("duplicate-marker", b"{{content}}\n{{content}}\n"),
        ("unknown-marker", b"{{content}}\n{{wat}}\n"),
        ("unclosed-marker", b"{{content}}\n{{"),
        ("invalid-utf8", b"{{content}}\n\xff"),
    ]:
        case = make(name, ["html"])
        case["layout"] = None
        case["layout_bytes"] = data
        cases.append(case)
    missing = make("missing-file", ["html"])
    missing["layout"] = None
    cases.append(missing)
    content = make("content-diagnostic", ["html"])
    content["overrides"] = [("index.md", b"# Home\n\n[[missing]]\n")]
    cases.append(content)
    return cases


def edge_cases():
    layouts = edge_layouts()
    return [{"name": "edge-" + name, "content": None, "files": files, "omit_themes": True,
             "layout_bytes": layouts.get(name, EDGE_LAYOUT), "commands": ["html-nonquiet", "validate-explicit", "ir"]}
            for name, files in edge_sites().items()]


# The fixtures link to pages that do not exist. An external base keeps the link
# audit out of the way so the rendered Markdown is what gets compared.
MARKDOWN_LAYOUT = b'<base href="https://example.invalid/">\n{{content}}\n'


def markdown_cases(corpus):
    """One page per fixture of the Markdown library the oracle was built with."""
    found = glob.glob(os.path.join(corpus, "zig-pkg", "oliver-*", "tests/fixtures/markdown"))
    if len(found) != 1:
        raise InvalidRun("expected one Oliver package under %s/zig-pkg, found %d; build the oracle there first"
                         % (corpus, len(found)))
    return [{"name": "markdown-" + entry[:-3], "content": os.path.join(found[0], entry),
             "omit_themes": True, "layout_bytes": MARKDOWN_LAYOUT, "commands": ["html"]}
            for entry in sorted(os.listdir(found[0])) if entry.endswith(".md")]


def validation_cases(corpus):
    valid = os.path.join(corpus, "docs/contracts/fixtures/valid/content")
    wiki_missing = os.path.join(corpus, "docs/contracts/fixtures/wiki-heading-missing/content")

    def make(name, content=valid, commands=None):
        return {
            "name": "validate-" + name,
            "content": content,
            "commands": commands or ["validate"],
            "preserve_tree": True,
            "existing_files": [("dist/sentinel.txt", b"keep-me\n")],
        }

    missing = make("missing-layout")
    missing["omit_themes"] = True
    bad = make("bad-layout")
    bad["default_layout_bytes"] = b"<html></html>\n"
    missing_wiki_layout = make("wiki-missing-layout", content=wiki_missing)
    missing_wiki_layout["omit_themes"] = True
    explicit = make("explicit-layout", commands=["validate-explicit"])
    explicit["layout"] = os.path.join(corpus, "test/fixtures/html/layouts/main.html")
    collision = make("output-collision", commands=["validate-collision"])
    cases = [
        make("valid", commands=["validate", "validate-quiet"]),
        missing,
        bad,
        make("wiki-missing", content=wiki_missing),
        missing_wiki_layout,
        explicit,
        collision,
    ]
    invalid = os.path.join(corpus, "fixtures/content/invalid")
    for entry in sorted(os.listdir(invalid)):
        cases.append(make("invalid-" + entry.replace(".md", ""),
                          content=os.path.join(invalid, entry)))
    return cases


def graph_cases(corpus):
    by_name = {c["name"]: c for c in corpus_cases(corpus)}
    names = ["fixtures-valid", "contract-valid", "graph-native", "semantic",
             "wiki-heading-valid", "repo-content", "invalid-duplicate-id", "invalid-cycle"]
    cases = []
    for name in names:
        case = dict(by_name[name])
        case["commands"] = GRAPH_COMMANDS
        cases.append(case)
    cases.append({"name": "graph-empty", "content": None, "commands": GRAPH_COMMANDS,
                  "files": [("includes/note.md", b"note only, no pages\n")]})
    cases.append({"name": "graph-sort-escape", "content": None, "commands": GRAPH_COMMANDS,
                  "files": [
                      ("zpage.md", b"---\nid: zzz\ntitle: Aaa\n---\n# Z\n\n[[aaa]] and [[aaa]] again\n\n{{include includes/note.md}}\n"),
                      ("sub/apage.md", b'---\nid: aaa\ntitle: Say "hi" ] \\ end #tag; semi\nparent: zzz\nrelations: [depends_on=zzz]\n---\n# A\n\n{{include zpage.md}}\n'),
                      ("includes/note.md", b"note body\n"),
                  ]})
    return cases


def impact_cases(corpus):
    by_name = {c["name"]: c for c in corpus_cases(corpus)}
    picks = [("fixtures-valid", "home"), ("graph-native", "guides/target"),
             ("graph-native", "includes/shared.md"), ("semantic", "guides/cache-v1"),
             ("repo-content", "reference"), ("invalid-duplicate-id", "shared")]
    cases = []
    for name, impact_id in picks:
        case = dict(by_name[name])
        case["name"] = "impact-" + name + ("-source" if impact_id.startswith("includes/") else "")
        case["impact_id"] = impact_id
        case["commands"] = IMPACT_COMMANDS
        cases.append(case)
    cases.append({"name": "impact-empty", "content": None, "impact_id": "x",
                  "commands": IMPACT_COMMANDS,
                  "files": [("includes/note.md", b"note only, no pages\n")]})
    cases.append({"name": "impact-refcycle", "content": None, "impact_id": "a",
                  "commands": IMPACT_COMMANDS,
                  "files": [("a.md", b"---\ntitle: A\n---\n# A\n\n[[b]]\n"),
                            ("b.md", b"---\ntitle: B\n---\n# B\n\n[[a]]\n")]})
    cases.append({"name": "impact-flat", "content": None, "impact_id": "a",
                  "commands": IMPACT_COMMANDS,
                  "files": [("a.md", b"# A\n"), ("b.md", b"# B\n")]})
    return cases


def check_json_cases(corpus):
    by_name = {c["name"]: c for c in corpus_cases(corpus)}
    cases = []
    for name in ["fixtures-valid", "graph-native", "semantic", "repo-content", "invalid-duplicate-id"]:
        case = dict(by_name[name])
        case["commands"] = CHECK_JSON_COMMANDS
        cases.append(case)
    return cases


def plan_cases(corpus):
    valid = os.path.join(corpus, "fixtures/content/valid")
    cases = []
    for name in ["minimal", "full", "github-pages", "nostr", "standard-site"]:
        profile_path = os.path.join(corpus, "docs/contracts/fixtures/publication-plan", name, "profile.json")
        with open(profile_path, "rb") as f:
            profile_bytes = f.read()
        cases.append({"name": "plan-" + name, "content": valid,
                      "existing_files": [("profile.json", profile_bytes)],
                      "commands": PLAN_COMMANDS})
    cases.append({"name": "plan-missing-profile", "content": valid,
                  "commands": PLAN_COMMANDS})
    cases.append({"name": "plan-invalid-profile", "content": valid,
                  "existing_files": [("profile.json", b"{}")],
                  "commands": PLAN_COMMANDS})
    return cases


def check_stale_cases(corpus):
    by_name = {c["name"]: c for c in corpus_cases(corpus)}
    valid = dict(by_name["fixtures-valid"])
    valid["name"] = "check-stale-fixtures-valid"
    valid["commands"] = CHECK_STALE_COMMANDS
    def fm(title, pub=None, status="published"):
        text = "---\ntitle: %s\n" % title
        if pub:
            text += "published_at: %s\nsummary: %s summary\n" % (pub, title)
        return (text + "status: %s\n---\n# %s\n" % (status, title)).encode()
    synth = {"name": "check-stale-synthetic", "content": None, "commands": CHECK_STALE_COMMANDS,
             "files": [
                 ("old.md", fm("Old", "2026-01-01T00:00:00Z")),
                 ("fresh.md", fm("Fresh", "2026-12-20T00:00:00Z")),
                 ("undated.md", fm("Undated")),
                 ("draftold.md", fm("DraftOld", "2026-01-01T00:00:00Z", "draft")),
                 ("edge.md", fm("Edge", "2026-11-26T00:00:00Z")),
                 ("future.md", fm("Future", "2027-06-01T12:30:00Z")),
                 ("leap.md", fm("Leap", "2024-02-29T23:59:59Z")),
             ]}
    return [valid, synth]


def proof_cases(corpus):
    valid = os.path.join(corpus, "fixtures/content/valid")
    # Use realistic scope digests taken from a real oracle-generated report so parseChecksStream accepts it.
    scope_ai = {"subject_statuses": ["committed"], "subject_kinds": [], "subject_sha256": "be166152cbb75b85f7294178ea541b3fbaba99ed89bf0268f715fac904dad778",
                "supporting_statuses": [], "supporting_kinds": [], "supporting_sha256": "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"}
    scope_html = {"subject_statuses": ["committed"], "subject_kinds": ["html-page"], "subject_sha256": "684dbcf60f9095cdb3fc8d87e29fb5aae00d4752796218e9fbcb93d7ddafb7b2",
                  "supporting_statuses": ["committed"], "supporting_kinds": [], "supporting_sha256": "be166152cbb75b85f7294178ea541b3fbaba99ed89bf0268f715fac904dad778"}
    scope_search = {"subject_statuses": ["committed"], "subject_kinds": ["rendered-search"], "subject_sha256": "85209f131543a2e4e7065fa1dc49ca3d74f45236712aba001c177c72fd16cde9",
                    "supporting_statuses": ["committed"], "supporting_kinds": ["html-page"], "supporting_sha256": "684dbcf60f9095cdb3fc8d87e29fb5aae00d4752796218e9fbcb93d7ddafb7b2"}
    def check(cid, status, findings, offset, scope):
        return {"id": cid, "eligible": True, "ran": True, "status": status,
                "coverage": "complete", "scope": scope,
                "counts": {"eligible": 1, "checked": 1, "findings": findings},
                "finding_offset": offset}
    finding = {"code": "HTML_DUPLICATE_ID", "domain": "rendered_html", "severity": "warning",
               "confidence": "certain", "owner": "content",
               "subject": {"kind": "page", "id": "index", "target": "default"},
               "source_location": None, "output_location": None, "configuration_location": None,
               "evidence": {"observed": "x", "expected": "y", "related": []},
               "remediation": "fix", "fixability": "source_edit"}
    report = {"format": "boris-publication-checks", "schema_version": 1, "target": "default",
              "artifact_inventory": {"path": "_boris/proof/artifacts.json", "bytes": 868, "sha256": "3bf75792a72f8c377c6424bdfe7eb3b98b3098bc678eeebcd643ebb9cf218e5c",
                                     "format": "boris-publication-artifacts", "schema_version": 1,
                                     "target": "default", "artifact_count": 2},
              "checks": [check("artifact-integrity", "passed", 0, 0, scope_ai),
                         check("rendered-html", "failed", 1, 0, scope_html),
                         check("rendered-search", "passed", 0, 1, scope_search)],
              "findings": [finding]}
    report_bytes = json.dumps(report, indent=2).encode()
    tampered = json.loads(report_bytes)
    tampered["findings"][0]["code"] = "TAMPERED_CODE"
    tampered_bytes = json.dumps(tampered, indent=2).encode()
    return [{"name": "proof-verify-report", "content": valid,
             "existing_files": [("dist/_boris/proof/checks.json", report_bytes)],
             "commands": PROOF_COMMANDS},
            {"name": "proof-verify-missing", "content": valid,
             "commands": ["proof-verify"]},
            {"name": "proof-verify-tampered", "content": valid,
             "existing_files": [("dist/_boris/proof/checks.json", tampered_bytes)],
             "commands": PROOF_COMMANDS}]


def probe_case(blood_root):
    return {"name": "probe", "content": None,
            "probe_md": os.path.join(blood_root, "spike/probe.md")}


def spike_validate_case(blood_root):
    case = probe_case(blood_root)
    case.update({
        "name": "spike-validate",
        "commands": ["validate"],
        "candidate_command": "spike-validate",
    })
    return case


def assemble_site(dest, case, corpus):
    os.makedirs(dest)
    if case.get("files"):
        os.makedirs(os.path.join(dest, "content"))
        for rel, data in case["files"]:
            path = os.path.join(dest, "content", rel)
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "wb") as f:
                f.write(data)
    elif case.get("probe_md"):
        os.makedirs(os.path.join(dest, "content"))
        shutil.copyfile(case["probe_md"], os.path.join(dest, "content/probe.md"))
    elif os.path.isdir(case["content"]):
        shutil.copytree(case["content"], os.path.join(dest, "content"))
    else:
        os.makedirs(os.path.join(dest, "content"))
        shutil.copyfile(case["content"], os.path.join(dest, "content", os.path.basename(case["content"])))
    if not case.get("omit_themes"):
        shutil.copytree(os.path.join(corpus, "themes"), os.path.join(dest, "themes"))
    if not case.get("omit_static"):
        shutil.copytree(os.path.join(corpus, "static"), os.path.join(dest, "static"))
    if case.get("layout"):
        os.makedirs(os.path.join(dest, "layouts"))
        shutil.copyfile(case["layout"], os.path.join(dest, "layouts/main.html"))
    if "layout_bytes" in case:
        os.makedirs(os.path.join(dest, "layouts"), exist_ok=True)
        with open(os.path.join(dest, "layouts/main.html"), "wb") as f:
            f.write(case["layout_bytes"])
    if "default_layout_bytes" in case:
        layout = os.path.join(dest, "themes/boris/layouts/main.html")
        os.makedirs(os.path.dirname(layout), exist_ok=True)
        with open(layout, "wb") as f:
            f.write(case["default_layout_bytes"])
    for rel, data in case.get("overrides", []):
        with open(os.path.join(dest, "content", rel), "wb") as f:
            f.write(data)
    for target, rel in case.get("symlinks", []):
        os.symlink(target, os.path.join(dest, "content", rel))
    for rel, data in case.get("existing_files", []):
        path = os.path.join(dest, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as f:
            f.write(data)


def snapshot(root, skip=()):
    out = {}
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if d not in skip)
        for name in list(dirnames):
            p = os.path.join(dirpath, name)
            if os.path.islink(p):
                rel = os.path.relpath(p, root)
                out[rel] = "symlink:" + os.readlink(p)
                dirnames.remove(name)
            else:
                out[os.path.relpath(p, root) + "/"] = "dir"
        for fn in sorted(filenames):
            p = os.path.join(dirpath, fn)
            rel = os.path.relpath(p, root)
            if os.path.islink(p):
                out[rel] = "symlink:" + os.readlink(p)
                continue
            h = hashlib.sha256()
            with open(p, "rb") as f:
                for chunk in iter(lambda: f.read(65536), b""):
                    h.update(chunk)
            out[rel] = h.hexdigest()
    return out


def first_line_diff(a, b, label):
    """Name the first differing line of two byte strings, keeping terminators."""
    if a == b:
        return None
    la, lb = a.split(b"\n"), b.split(b"\n")
    for i in range(max(len(la), len(lb))):
        x = la[i] + (b"\n" if i < len(la) - 1 else b"") if i < len(la) else None
        y = lb[i] + (b"\n" if i < len(lb) - 1 else b"") if i < len(lb) else None
        if x != y:
            return "%s line %d: oracle=%s candidate=%s" % (label, i + 1, show(x), show(y))
    raise AssertionError("unequal bytes without a differing line")


def show(line):
    if not line:
        return "<missing>"
    text = line.decode("utf-8", "backslashreplace")
    return repr(text if len(text) <= 200 else text[:200] + "...")


def first_tree_line_diff(oracle, cand, path):
    pair = []
    for result in (oracle, cand):
        full = os.path.join(result["root"], path)
        if os.path.islink(full) or not os.path.isfile(full):
            return None
        with open(full, "rb") as f:
            pair.append(f.read())
    if b"\0" in pair[0] or b"\0" in pair[1]:
        return None
    return first_line_diff(pair[0], pair[1], "tree " + path)


def compare_results(oracle, cand, case=None):
    diffs = []
    if case and case.get("preserve_tree"):
        for label, result in (("oracle", oracle), ("candidate", cand)):
            if "before" not in result:
                diffs.append(label + " tree: missing before snapshot")
            elif result["before"] != result["tree"]:
                diffs.append(label + " tree changed during read-only command")
    if oracle["exit"] != cand["exit"]:
        diffs.append("exit: oracle=%d candidate=%d" % (oracle["exit"], cand["exit"]))
    d = first_line_diff(oracle["stdout"], cand["stdout"], "stdout")
    if d:
        diffs.append(d)
    d = first_line_diff(oracle["stderr"], cand["stderr"], "stderr")
    if d:
        diffs.append(d)
    ot, ct = oracle["tree"], cand["tree"]
    for p in sorted(set(ot) - set(ct)):
        diffs.append("tree: missing in candidate: " + p)
        break
    for p in sorted(set(ct) - set(ot)):
        diffs.append("tree: extra in candidate: " + p)
        break
    for p in sorted(set(ot) & set(ct)):
        if ot[p] != ct[p]:
            diffs.append("tree: bytes differ: " + p)
            d = first_tree_line_diff(oracle, cand, p)
            if d:
                diffs.append(d)
            break
    return diffs


def run_one(binary, case, corpus, cmd_name, work):
    site = os.path.join(work, "site")
    assemble_site(site, case, corpus)
    before = snapshot(site) if case.get("preserve_tree") else None
    try:
        argv = [a.replace("{impact_id}", case.get("impact_id", ""))
                for a in COMMANDS[cmd_name]]
        proc = subprocess.run([binary] + argv, cwd=site,
                              capture_output=True, timeout=120)
    except subprocess.TimeoutExpired:
        raise InvalidRun("%s %s: %s timed out" % (case["name"], cmd_name, binary))
    except OSError as error:
        raise InvalidRun("cannot run %s: %s" % (binary, error.strerror))
    if proc.returncode < 0:
        raise InvalidRun("%s %s: %s died on signal %d" % (case["name"], cmd_name, binary, -proc.returncode))
    result = {"exit": proc.returncode, "stdout": proc.stdout, "stderr": proc.stderr,
              "tree": snapshot(site), "root": site}
    if before is not None:
        result["before"] = before
    return result


def run_parity(oracle_bin, cand_bin, corpus, cases, keep=None, commands=None,
               compare=compare_results):
    """Run every case; `keep` is a directory that receives failing sites."""
    failures = 0
    total = 0
    requested = commands
    unknown = set(requested or []) - set(COMMANDS)
    if unknown:
        raise ValueError("unknown commands: " + ", ".join(sorted(unknown)))
    for case in cases:
        available = case.get("commands", DEFAULT_COMMANDS)
        selected = [name for name in (requested or available) if name in available]
        for cmd in selected:
            total += 1
            td = tempfile.mkdtemp(prefix="parity-")
            diffs = None
            try:
                oracle_cmd = case.get("oracle_command", cmd)
                candidate_cmd = case.get("candidate_command", cmd)
                o = run_one(oracle_bin, case, corpus, oracle_cmd, os.path.join(td, "o"))
                c = run_one(cand_bin, case, corpus, candidate_cmd, os.path.join(td, "c"))
                diffs = compare(o, c, case)
                tag = "PASS" if not diffs else "FAIL"
                if diffs:
                    failures += 1
                command_label = cmd
                if oracle_cmd != candidate_cmd:
                    command_label += " (oracle: %s; candidate: %s)" % (oracle_cmd, candidate_cmd)
                print("%s %s %s" % (tag, case["name"], command_label))
                for d in diffs[:3]:
                    print("     " + d)
                if diffs and keep:
                    dest = os.path.join(keep, case["name"] + "." + cmd)
                    shutil.rmtree(dest, ignore_errors=True)
                    shutil.copytree(td, dest, symlinks=True)
                    print("     artifacts retained under " + dest)
            finally:
                shutil.rmtree(td)
    print("--- %d/%d passed" % (total - failures, total))
    if total == 0:
        raise InvalidRun("no comparisons selected")
    return failures


def corpus_digests(corpus):
    out = {}
    for rel in PINNED_PATHS:
        full = os.path.join(corpus, rel)
        if os.path.isfile(full):
            with open(full, "rb") as f:
                out[rel] = hashlib.sha256(f.read()).hexdigest()
        else:
            for path, digest in snapshot(full).items():
                if digest != "dir":
                    out[rel + "/" + path] = digest
    return out


def write_pin(corpus, blood_root):
    with open(os.path.join(blood_root, PIN_FILE), "w", encoding="utf-8") as f:
        for path, digest in sorted(corpus_digests(corpus).items()):
            f.write("%s  %s\n" % (digest, path))


def verify_pin(corpus, blood_root):
    want = {}
    with open(os.path.join(blood_root, PIN_FILE), encoding="utf-8") as f:
        for line in f:
            digest, path = line.rstrip("\n").split("  ", 1)
            want[path] = digest
    have = corpus_digests(corpus)
    for path in sorted(set(want) | set(have)):
        if want.get(path) != have.get(path):
            raise InvalidRun("corpus does not match %s at %s" % (PIN_FILE, path))


def source_trees(corpus, blood_root):
    return {root: snapshot(root, VOLATILE_DIRS) for root in (corpus, blood_root)}


def verify_sources_unchanged(before):
    for root, tree in before.items():
        after = snapshot(root, VOLATILE_DIRS)
        for path in sorted(set(tree) | set(after)):
            if tree.get(path) != after.get(path):
                raise InvalidRun("source tree changed during the run: " + os.path.join(root, path))


# Each mutation wraps the oracle, runs it for real, and then corrupts exactly
# one observable. (name, case, command, mutation body, expected first difference)
MUTATIONS = [
    ("byte", "contract-valid", "ir",
     "p='ir/graph.json'; b=open(p,'rb').read(); open(p,'wb').write(b.replace(b'0.2.0',b'0.2.1',1))",
     "tree: bytes differ: ir/graph.json"),
    ("trailing-newline", "contract-valid", "ir",
     "p='ir/graph.json'; b=open(p,'rb').read(); open(p,'wb').write(b.rstrip(b'\\n'))",
     "tree: bytes differ: ir/graph.json"),
    ("missing-asset", "contract-valid", "build",
     "os.remove('dist/assets/css/'+sorted(os.listdir('dist/assets/css'))[0])",
     "tree: missing in candidate: dist/assets/css/"),
    ("extra-path", "contract-valid", "build",
     "open('dist/unexpected.txt','w').close()",
     "tree: extra in candidate: dist/unexpected.txt"),
    ("extra-directory", "contract-valid", "build",
     "os.mkdir('dist/unexpected')",
     "tree: extra in candidate: dist/unexpected/"),
    ("exit-code", "contract-valid", "validate",
     "code=1",
     "exit: oracle=0 candidate=1"),
    ("diagnostic-order", "source-model-invalid", "validate",
     "lines=err.splitlines(True); assert len(lines)>1 and lines[0]!=lines[1]; lines[0],lines[1]=lines[1],lines[0]; err=b''.join(lines)",
     "stderr line 1: "),
    ("stderr-newline", "contract-valid", "validate",
     "err=err.rstrip(b'\\n')",
     "stderr line 1: "),
    ("stdout-invalid-byte", "contract-valid", "validate",
     "out=out+b'\\xff'",
     "stdout line 1: "),
    ("sentinel", "validate-valid", "validate",
     "open('dist/sentinel.txt','ab').write(b'!')",
     "candidate tree changed during read-only command"),
]

MUTANT = """#!%s
import os, subprocess, sys
run = subprocess.run([%r] + sys.argv[1:], capture_output=True)
code, out, err = run.returncode, run.stdout, run.stderr
%s
sys.stdout.buffer.write(out)
sys.stderr.buffer.write(err)
sys.exit(code)
"""


def missed_mutations(oracle_bin, corpus, compare):
    """Run every mutant end to end and return the names `compare` failed to catch."""
    cases = {c["name"]: c for c in corpus_cases(corpus) + validation_cases(corpus)}
    missed = []
    for name, case_name, cmd, body, expected in MUTATIONS:
        caught = []

        def recording(oracle, cand, case=None):
            caught.extend(compare(oracle, cand, case))
            return caught

        with tempfile.TemporaryDirectory(prefix="parity-mutant-") as td:
            mutant = os.path.join(td, "mutant")
            with open(mutant, "w", encoding="utf-8") as f:
                f.write(MUTANT % (sys.executable, oracle_bin, body))
            os.chmod(mutant, 0o755)
            print("mutation %s:" % name)
            failures = run_parity(oracle_bin, mutant, corpus, [cases[case_name]],
                                  commands=[cmd], compare=recording)
        if failures != 1 or not caught or not caught[0].startswith(expected):
            missed.append(name)
    return missed


def self_test(oracle_bin, corpus, blood_root):
    ok = True
    cases = [c for c in corpus_cases(corpus) if c["name"] in ("fixtures-valid", "contract-valid")]
    cases.extend(c for c in synthetic_cases() if c["name"] == "inline-asides")
    cases.extend(html_cases(corpus))
    cases.extend(validation_cases(corpus))
    cases.append(probe_case(blood_root))
    print("self-test 1: oracle vs oracle (must all pass)")
    fails = run_parity(oracle_bin, oracle_bin, corpus, cases)
    ok = ok and fails == 0
    print("self-test 2: every end-to-end mutation must fail and name its difference")
    missed = missed_mutations(oracle_bin, corpus, compare_results)
    if missed:
        print("missed mutations: " + ", ".join(missed))
        ok = False
    print("self-test 3: a comparator that ignores differences must be rejected")
    blind = missed_mutations(oracle_bin, corpus, lambda oracle, cand, case=None: [])
    ok = ok and len(blind) == len(MUTATIONS)
    print("self-test 4: identical unwanted writes must fail read-only cases")
    changed = {"exit": 0, "stdout": b"", "stderr": b"", "root": "",
               "before": {"x.txt": "0" * 64}, "tree": {"x.txt": "1" * 64}}
    ok = ok and any("tree changed" in d for d in compare_results(changed, changed, {"preserve_tree": True}))
    print("self-test 5: a missing executable must invalidate the run")
    try:
        run_parity(oracle_bin, oracle_bin + ".missing", corpus, cases[:1], commands=["validate"])
        ok = False
    except InvalidRun as error:
        print("     " + str(error))
    print("self-test:", "PASS" if ok else "FAIL")
    return 0 if ok else 1


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--oracle")
    ap.add_argument("--candidate")
    ap.add_argument("--corpus", required=True, help="Zig clean-export dir (oracle pin root)")
    ap.add_argument("--cases", help="comma-separated case name filter")
    ap.add_argument("--skip-cases", default="", help="comma-separated case names to leave out")
    ap.add_argument("--commands", help="comma-separated command name filter")
    ap.add_argument("--m2", action="store_true", help="run every graph/IR/check command except HTML build")
    ap.add_argument("--keep", metavar="DIR", help="copy both sites of each failing case under DIR")
    ap.add_argument("--write-pin", action="store_true", help="regenerate %s from the corpus" % PIN_FILE)
    ap.add_argument("--self-test", action="store_true")
    args = ap.parse_args()
    blood_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    args.corpus = os.path.abspath(args.corpus)
    if args.write_pin:
        write_pin(args.corpus, blood_root)
        return 0
    if not args.oracle:
        ap.error("--oracle required")
    args.oracle = os.path.abspath(args.oracle)
    if args.candidate:
        args.candidate = os.path.abspath(args.candidate)
    if args.keep:
        args.keep = os.path.abspath(args.keep)
        for root in (args.corpus, blood_root):
            if os.path.commonpath([root, args.keep]) == root:
                ap.error("--keep must be outside both source trees")
    verify_pin(args.corpus, blood_root)
    before = source_trees(args.corpus, blood_root)
    status = run(ap, args, blood_root)
    verify_sources_unchanged(before)
    return status


def run(ap, args, blood_root):
    if args.self_test:
        return self_test(args.oracle, args.corpus, blood_root)
    if not args.candidate:
        ap.error("--candidate required unless --self-test")
    cases = (corpus_cases(args.corpus) + synthetic_cases() + html_cases(args.corpus) +
             validation_cases(args.corpus) + edge_cases() + markdown_cases(args.corpus) +
             graph_cases(args.corpus) + impact_cases(args.corpus) + check_json_cases(args.corpus) + plan_cases(args.corpus) + check_stale_cases(args.corpus) + proof_cases(args.corpus) + [probe_case(blood_root)])
    if not args.m2:
        cases.append(spike_validate_case(blood_root))
    if args.cases:
        want = set(args.cases.split(","))
        cases = [c for c in cases if c["name"] in want]
    skipped = set(args.skip_cases.split(","))
    cases = [c for c in cases if c["name"] not in skipped]
    if args.m2 and args.commands:
        ap.error("--m2 and --commands are mutually exclusive")
    commands = M2_COMMANDS if args.m2 else (args.commands.split(",") if args.commands else None)
    if commands:
        unknown = set(commands) - set(COMMANDS)
        if unknown:
            ap.error("unknown commands: " + ", ".join(sorted(unknown)))
    return 1 if run_parity(args.oracle, args.candidate, args.corpus, cases,
                           keep=args.keep, commands=commands) else 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except InvalidRun as error:
        print("invalid run: %s" % error, file=sys.stderr)
        sys.exit(2)
