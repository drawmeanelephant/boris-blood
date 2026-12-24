#!/usr/bin/env python3
"""Differential parity runner (M1, issues #2/#3/#4).

Compares two boris binaries on identical inputs in isolated temporary
sites. The oracle is a reviewed Zig revision built from a clean export
(see docs/ORACLE.md); this runner never writes into either source tree.

Per case and command it captures exit code, stdout, stderr, and the
full output tree (relative paths + sha256). Any difference fails with
the first differing item named. Inputs are copied byte-for-byte,
including invalid UTF-8 fixtures.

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
    "ir": ["--out", "ir", "--no-rag"],
    "build": [],
}


def corpus_cases(corpus):
    cases = []
    def add(name, content_rel):
        cases.append({"name": name, "content": os.path.join(corpus, content_rel)})
    add("fixtures-valid", "fixtures/content/valid")
    add("contract-valid", "docs/contracts/fixtures/valid/content")
    add("repo-content", "content")
    inv = os.path.join(corpus, "fixtures/content/invalid")
    for entry in sorted(os.listdir(inv)):
        add("invalid-" + entry.replace(".md", ""), "fixtures/content/invalid/" + entry)
    return cases


def probe_case(blood_root):
    return {"name": "probe", "content": None,
            "probe_md": os.path.join(blood_root, "spike/probe.md")}


def assemble_site(dest, case, corpus):
    os.makedirs(dest)
    if case.get("probe_md"):
        os.makedirs(os.path.join(dest, "content"))
        shutil.copyfile(case["probe_md"], os.path.join(dest, "content/probe.md"))
    elif os.path.isdir(case["content"]):
        shutil.copytree(case["content"], os.path.join(dest, "content"))
    else:
        os.makedirs(os.path.join(dest, "content"))
        shutil.copyfile(case["content"], os.path.join(dest, "content", os.path.basename(case["content"])))
    shutil.copytree(os.path.join(corpus, "themes"), os.path.join(dest, "themes"))
    shutil.copytree(os.path.join(corpus, "static"), os.path.join(dest, "static"))


def snapshot(root):
    out = {}
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames.sort()
        for fn in sorted(filenames):
            p = os.path.join(dirpath, fn)
            rel = os.path.relpath(p, root)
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


def compare_results(oracle, cand):
    diffs = []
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
            break
    return diffs


def run_one(binary, case, corpus, cmd_name, work):
    site = os.path.join(work, "site")
    assemble_site(site, case, corpus)
    try:
        proc = subprocess.run([binary] + COMMANDS[cmd_name], cwd=site,
                              capture_output=True, timeout=120)
        result = {"exit": proc.returncode,
                  "stdout": proc.stdout.decode("utf-8", "replace"),
                  "stderr": proc.stderr.decode("utf-8", "replace"),
                  "tree": snapshot(site)}
    except subprocess.TimeoutExpired:
        result = {"exit": -99, "stdout": "", "stderr": "<timeout>", "tree": snapshot(site)}
    return result


def run_parity(oracle_bin, cand_bin, corpus, cases, keep=False):
    failures = 0
    total = 0
    for case in cases:
        for cmd in COMMANDS:
            total += 1
            with tempfile.TemporaryDirectory(prefix="parity-") as td:
                o = run_one(oracle_bin, case, corpus, cmd, os.path.join(td, "o"))
                c = run_one(cand_bin, case, corpus, cmd, os.path.join(td, "c"))
            diffs = compare_results(o, c)
            tag = "PASS" if not diffs else "FAIL"
            if diffs:
                failures += 1
            print("%s %s %s" % (tag, case["name"], cmd))
            for d in diffs[:3]:
                print("     " + d)
            if diffs and keep:
                print("     artifacts retained under " + td)
    print("--- %d/%d passed" % (total - failures, total))
    return failures


def self_test(oracle_bin, corpus, blood_root):
    ok = True
    cases = [c for c in corpus_cases(corpus) if c["name"] in ("fixtures-valid", "contract-valid")]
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
    print("self-test:", "PASS" if ok else "FAIL")
    return 0 if ok else 1


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--oracle", required=True)
    ap.add_argument("--candidate")
    ap.add_argument("--corpus", required=True, help="Zig clean-export dir (oracle pin root)")
    ap.add_argument("--cases", help="comma-separated case name filter")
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
    cases = corpus_cases(args.corpus) + [probe_case(blood_root)]
    if args.cases:
        want = set(args.cases.split(","))
        cases = [c for c in cases if c["name"] in want]
    return 1 if run_parity(args.oracle, args.candidate, args.corpus, cases) else 0


if __name__ == "__main__":
    sys.exit(main())
