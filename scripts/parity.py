#!/usr/bin/env python3
"""Differential parity runner for graph/IR/check, validation, and HTML slices.

Compares two boris binaries on identical inputs in isolated temporary
sites. The oracle is a reviewed Zig revision built from a clean export
(see docs/ORACLE.md); this runner never writes into either source tree.

Per case and command it captures exit code, stdout, stderr, and the
full output tree (relative paths + sha256). Read-only validation cases
also compare before/after snapshots so identical unwanted writes fail.
Any difference fails with the first differing item named. Inputs are
copied byte-for-byte, including invalid UTF-8 fixtures.

Usage:
  scripts/parity.py --oracle BIN --candidate BIN --corpus EXPORT_DIR
  scripts/parity.py --self-test --oracle BIN --corpus EXPORT_DIR
"""
import argparse
import hashlib
import os
import shutil
import subprocess
import sys
import tempfile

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
    "html": ["build", "--html-dir", "dist", "--html-layout", "layouts/main.html", "--quiet"],
    "html-nonquiet": ["build", "--html-dir", "dist", "--html-layout", "layouts/main.html"],
    "spike-validate": ["--flavor=gfm", "validate"],
}
HTML_COMMANDS = ["html", "html-nonquiet"]
AUXILIARY_COMMANDS = ["validate-explicit", "validate-collision"]
SPIKE_COMMANDS = ["spike-validate"]
DEFAULT_COMMANDS = [name for name in COMMANDS if name not in HTML_COMMANDS + AUXILIARY_COMMANDS + SPIKE_COMMANDS]
M2_COMMANDS = [name for name in DEFAULT_COMMANDS if name != "build"]


def corpus_cases(corpus):
    cases = []
    def add(name, content_rel):
        cases.append({"name": name, "content": os.path.join(corpus, content_rel)})
    add("fixtures-valid", "fixtures/content/valid")
    add("contract-valid", "docs/contracts/fixtures/valid/content")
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
         "files": [("content/index.md", "---\\nid: index\\ntitle: Home\\n---\\n\\n# Home\\n\\n[[guides/target#section-one]] via direct\\n\\n{{include includes/blurb.md}}\\n".encode()),
                  ("content/includes/blurb.md", "Repeated via include: [[guides/target#section-one|Section from include]]\\n".encode()),
                  ("content/guides/target.md", "---\\nid: guides/target\\ntitle: Target\\n---\\n\\n# Target Page\\n\\n## Section One\\n\\nBody\\n".encode())]},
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


def snapshot(root):
    out = {}
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames.sort()
        for name in list(dirnames):
            p = os.path.join(dirpath, name)
            if os.path.islink(p):
                rel = os.path.relpath(p, root)
                out[rel] = "symlink:" + os.readlink(p)
                dirnames.remove(name)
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
    la, lb = a.splitlines(), b.splitlines()
    for i in range(max(len(la), len(lb))):
        x = la[i] if i < len(la) else "<missing>"
        y = lb[i] if i < len(lb) else "<missing>"
        if x != y:
            return "%s line %d: oracle=%r candidate=%r" % (label, i + 1, x[:200], y[:200])
    return None


def first_tree_line_diff(oracle, cand, path):
    try:
        if os.path.islink(os.path.join(oracle["root"], path)) or os.path.islink(os.path.join(cand["root"], path)):
            return None
        with open(os.path.join(oracle["root"], path), "rb") as f:
            oracle_bytes = f.read()
        with open(os.path.join(cand["root"], path), "rb") as f:
            cand_bytes = f.read()
        if b"\0" in oracle_bytes or b"\0" in cand_bytes:
            return None
        oracle_text = oracle_bytes.decode("utf-8")
        cand_text = cand_bytes.decode("utf-8")
    except (KeyError, OSError, UnicodeDecodeError):
        return None
    return first_line_diff(oracle_text, cand_text, "tree " + path)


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
    return diffs


def run_one(binary, case, corpus, cmd_name, work):
    site = os.path.join(work, "site")
    assemble_site(site, case, corpus)
    before = snapshot(site) if case.get("preserve_tree") else None
    try:
        proc = subprocess.run([binary] + COMMANDS[cmd_name], cwd=site,
                              capture_output=True, timeout=120)
        result = {"exit": proc.returncode,
                  "stdout": proc.stdout.decode("utf-8", "replace"),
                  "stderr": proc.stderr.decode("utf-8", "replace"),
                  "tree": snapshot(site), "root": site}
    except subprocess.TimeoutExpired:
        result = {"exit": -99, "stdout": "", "stderr": "<timeout>",
                  "tree": snapshot(site), "root": site}
    if before is not None:
        result["before"] = before
    return result


def run_parity(oracle_bin, cand_bin, corpus, cases, keep=False, commands=None):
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
                diffs = compare_results(o, c, case)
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
                    print("     artifacts retained under " + td)
            finally:
                if not keep or not diffs:
                    shutil.rmtree(td)
    print("--- %d/%d passed" % (total - failures, total))
    return failures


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
    print("self-test 2: mutation detection (unit)")
    a = {"exit": 0, "stdout": "ok\n", "stderr": "", "tree": {"x.txt": "0" * 64}}
    b = {"exit": 0, "stdout": "ok\n", "stderr": "", "tree": {"x.txt": "1" * 64}}
    ok = ok and len(compare_results(a, b)) == 1
    b2 = {"exit": 1, "stdout": "ok\n", "stderr": "", "tree": {"x.txt": "0" * 64}}
    ok = ok and any(d.startswith("exit:") for d in compare_results(a, b2))
    b3 = {"exit": 0, "stdout": "ok\n", "stderr": "", "tree": {"x.txt": "0" * 64, "extra.txt": "0" * 64}}
    ok = ok and any("extra" in d for d in compare_results(a, b3))
    with tempfile.TemporaryDirectory(prefix="parity-self-test-") as td:
        text_results = []
        for label, text, digest in (("oracle", "same\noracle\n", "0" * 64),
                                    ("candidate", "same\ncandidate\n", "1" * 64)):
            root = os.path.join(td, label)
            os.makedirs(root)
            with open(os.path.join(root, "x.txt"), "w", encoding="utf-8") as f:
                f.write(text)
            text_results.append({"exit": 0, "stdout": "ok\n", "stderr": "",
                                 "tree": {"x.txt": digest}, "root": root})
        diagnostic = compare_results(text_results[0], text_results[1])
        ok = ok and "tree x.txt line 2: oracle='oracle' candidate='candidate'" in diagnostic
    preserve_case = {"preserve_tree": True}
    unchanged = dict(a)
    unchanged["before"] = dict(a["tree"])
    changed = dict(a)
    changed["before"] = dict(a["tree"])
    changed["tree"] = {"x.txt": "1" * 64}
    ok = ok and compare_results(unchanged, unchanged, preserve_case) == []
    ok = ok and any("tree changed" in d for d in compare_results(changed, changed, preserve_case))
    print("self-test:", "PASS" if ok else "FAIL")
    return 0 if ok else 1


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--oracle", required=True)
    ap.add_argument("--candidate")
    ap.add_argument("--corpus", required=True, help="Zig clean-export dir (oracle pin root)")
    ap.add_argument("--cases", help="comma-separated case name filter")
    ap.add_argument("--commands", help="comma-separated command name filter")
    ap.add_argument("--m2", action="store_true", help="run every graph/IR/check command except HTML build")
    ap.add_argument("--keep", action="store_true", help="retain artifacts for differing cases")
    ap.add_argument("--self-test", action="store_true")
    args = ap.parse_args()
    args.oracle = os.path.abspath(args.oracle)
    if args.candidate:
        args.candidate = os.path.abspath(args.candidate)
    blood_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    if args.self_test:
        return self_test(args.oracle, args.corpus, blood_root)
    if not args.candidate:
        ap.error("--candidate required unless --self-test")
    cases = (corpus_cases(args.corpus) + synthetic_cases() + html_cases(args.corpus) +
             validation_cases(args.corpus) + [probe_case(blood_root)])
    if not args.m2:
        cases.append(spike_validate_case(blood_root))
    if args.cases:
        want = set(args.cases.split(","))
        cases = [c for c in cases if c["name"] in want]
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
    sys.exit(main())
