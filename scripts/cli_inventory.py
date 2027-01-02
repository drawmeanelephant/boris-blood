#!/usr/bin/env python3
"""Compare offline CLI probes with the reviewed matrix. See docs/CLI.md."""
import argparse
import difflib
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

import parity

ROOT = Path(__file__).resolve().parents[1]
MATRIX = ROOT / "docs/cli-matrix.md"
HELP_SHA256 = "b00ebc7eb0087d0f9d42fc1aac3fbe3ba4911a681e13f91a18bd677eb785e494"
RETIRED = {
    "standard-site": "publish plan records verify login sessions logout smoke".split(),
    "nostr": "plan sign publish".split(),
}
RETIRED_FLAGS = set("""
--did --handle --app-password --prune --source-commit --dist --namespace
--surface-url --indexer --session-root --plan --key-stdin --prior --created-at
--bundle --auth-session --report-out
""".split())

# Only these literal invocations run. Never execute examples from help or scripts.
PROBES = {
    "valid": [
        "", "--help", "-h", "--version", "-V", "--build-info",
        "build", "build --input=content --out=ir --quiet", "--no-rag",
        "build --html --html-dir site --html-layout themes/boris/layouts/main.html",
        "build --static-dir static", "build --theme themes/boris",
        "build --incremental", "build --refresh-evidence", "build --jobs 2",
        "build -j 2", "build -j 1", "build -j 0", "build -j 2 --jobs 2", "build --timings", "build --allow-markdown-links",
        "build --jobs 1", "build --jobs 4",
        "build --target a=one --target b=two",
        "build --target a=one --target-layout a=themes/boris/layouts/main.html",
        "build --target-profile default=xhtml",
        "build --layout-rule default id:home themes/boris/layouts/main.html",
        "build --layout-rule default glob:nested/* themes/boris/layouts/main.html",
        "build --layout-rule default role:satellite themes/boris/layouts/main.html",
        "validate --layout-rule default role:trunk themes/boris/layouts/main.html",
        "validate --layout-rule default glob:** themes/boris/layouts/main.html",
        "build --pages-base-url https://owner.github.io/boris/ --pages-origin https://owner.github.io/ --pages-base-path /boris/",
        "build --sitemap --site-url https://example.test/",
        "build --sitemap-path map.xml --site-url https://example.test/",
        "build --report report.json", "build --html-dir content",
        "validate", "validate --report report.json", "validate --input missing --report io.json",
        "validate --target a=one --target b=two", "validate --theme themes/boris",
        "watch --help", "watch --watch-json --serve --port invalid",
        "validate --watch --html-dir dist", "scan", "scan --format json", "scan --format dot",
        "scan --report report.json", "scan --input missing", "scan --input content/trunk-root.md",
        "scan --input missing --textile", "scan --input missing --cooklang",
        'scan --input missing"quoted',
        "graph", "graph --format dot --out graph.dot", "impact home",
        "check", "check --analysis-report analysis.json", "impact home --analysis-report analysis.json",
        "scan --out ir", "build --analysis-report analysis.json",
        "check --as-of 2026-06-01 --max-age-days 90 --fail-on-stale",
        "check --as-of 2026-02-30 --max-age-days 90",
        "init --help", "init starter",
        "--rag", "--rag --complete", "--rag --complete --scope home",
        "--rag-dir packs --bundles-only --split-size 262144 --scope home",
        "--context", "--context-dir bundle --scope home", "--llms", "--llms-path ai.txt",
        "--llms --pages-base-url https://owner.github.io/boris/ --pages-origin https://owner.github.io/ --pages-base-path /boris/",
        "--llms --pages-base-url https://owner.github.io/project/",
        "--llms --pages-base-url https://owner.github.io/project/ --pages-origin https://owner.github.io/ --pages-base-path /project/",
    ] + ["check --fail-on-" + policy for policy in
         "unreferenced unlinked flat-graph zero-includes zero-relations draft".split()]
      + ["init starter --type " + kind for kind in
         "docs garden cookbook blog textile photo-gallery".split()],
    "documentation-intelligence": [
        "check --format=json --report=check.json --quiet",
        "check --format=json --report=check.json --fail-on-unreferenced --quiet",
        "impact guides/reference --format=json --report=impact.json --quiet",
        "impact includes/shared.md --format human --report source.txt",
        "impact ../escape --format json --report invalid.json",
    ],
    "missing-parent": ["validate --report invalid.json", "check --format json --report invalid.json", "scan", "scan --format json"],

    "html4-strict": ["build --theme themes/html4-strict --target-profile default=html4-strict",
                     "validate --target-profile default=html4-strict --report invalid.json"],
    "rss-site": [flag + " --site-url https://example.test/ --rss-title News --rss-description Updates --rss-limit 10"
                 for flag in ("--rss", "--rss-path news.xml",
                              "--rss --pages-base-url https://owner.github.io/project/",
                              "--rss --pages-base-url https://owner.github.io/project/ --pages-origin https://owner.github.io/ --pages-base-path /project/")]
        + ["--rss --pages-base-url https://owner.github.io/project/ --pages-origin https://owner.github.io/ --pages-base-path /project/ --site-url https://owner.github.io/project/ --rss-title News --rss-description Updates --rss-limit 10"],
    "minimal": ["plan --profile profile.json", "build --profile profile.json",
                "validate --profile profile.json"],
    "proof": ["proof verify", "proof verify --max-errors 0 --max-warnings 0",
              "proof verify --block-code HTML_DUPLICATE_ID"],
    "textile-compatibility": ["validate --textile"],
    "cooklang-compatibility": ["validate --cooklang", "recipe-scale --id carbonara --factor 2",
                               "recipe-scale --cooklang --id carbonara --factor 2",
                               "recipe-scale --cooklang --id carbonara --servings 4 --out view.json"],
}


def sites(corpus):
    fixtures = corpus / "fixtures"
    contracts = corpus / "docs/contracts/fixtures"
    for name, probes in PROBES.items():
        if name == "minimal":
            case = next(c for c in parity.plan_cases(str(corpus)) if c["name"] == "plan-minimal")
        elif name == "proof":
            case = next(c for c in parity.proof_cases(str(corpus)) if c["name"] == "proof-verify-report")
        else:
            base = fixtures if name in ("rss-site", "html4-strict") else contracts
            path = fixtures / "content/valid" if name == "valid" else base / name / "content"
            case = {"content": str(path)}
        yield name, case, probes
    for tree in sorted((fixtures / "hostile-output").glob("*/content")):
        yield tree.parent.name, {"content": str(tree)}, [
            "validate", "build", "--out ir", "--rag", "--rag --complete", "--context"]


def reference_commands(corpus):
    """Collect literal routes only. Reference scripts are never sourced or run."""
    contract = (corpus / "docs/contracts/cli.md").read_text()
    commands = set(re.findall(r"^boris ([a-z][a-z-]*)\b", contract, re.M))
    for path in ("scripts/release-gate.sh", "test/cli-contract.sh", "test/validate-contract.sh"):
        commands.update(re.findall(r'"\$\{BORIS\}" ([a-z][a-z-]*)\b', (corpus / path).read_text()))
    return commands


def verify_surface(help_bytes, probes, references):
    help_text = help_bytes.decode()
    modes = help_text.split("Modes:\n", 1)[1].split("  (no command)", 1)[0]
    commands = {" ".join(line.split()[:2]) if line.split()[0] in {*RETIRED, "proof"} else line.split()[0]
                for line in modes.splitlines() if line.strip()}
    retired = {family + " " + sub for family, subs in RETIRED.items() for sub in subs}
    covered = set()
    flags = set()
    for probe in probes:
        words = probe.split()
        if set(words) & RETIRED.keys():
            raise parity.InvalidRun("retired probe: " + probe)
        if words and not words[0].startswith("-"):
            covered.add(" ".join(words[:2]) if words[0] == "proof" else words[0])
        flags.update(w.split("=")[0] for w in words if w.startswith("-"))
    options = help_text.split("HTML artifacts", 1)[0]
    advertised = set(re.findall(r"^  (-[\w-]+)", options, re.M)) | {"--help", "--version", "-j"}
    missing = (commands | {"scan"}) ^ (covered | retired)
    missing |= references - {cmd.split()[0] for cmd in covered | retired}
    missing |= (advertised | {"--type", "--max-errors", "--max-warnings", "--block-code",
                              "--build-info", "--allow-markdown-links"}) - flags - RETIRED_FLAGS
    if "" not in probes:
        missing.add("(no command)")
    if missing:
        raise parity.InvalidRun("unreconciled CLI surface: " + str(sorted(missing)))


def run(binary, site, probe):
    proc = subprocess.run(["boris", *probe.split()], executable=binary, cwd=site, stdin=subprocess.DEVNULL,
                          capture_output=True, timeout=15)
    if proc.returncode not in range(4):
        raise parity.InvalidRun(f"{binary} {probe}: unexpected exit {proc.returncode}")
    return dict(exit=proc.returncode, stdout=proc.stdout, stderr=proc.stderr,
                tree=parity.snapshot(site), root=str(site))


def compare_probe(args, case, probe):
    with tempfile.TemporaryDirectory() as temp:
        site = Path(temp) / "site"
        read_only = probe == "validate" or probe == "scan" or probe.startswith("scan ")
        parity.assemble_site(str(site), case, str(args.corpus))
        if read_only:
            (site / "dist").mkdir(exist_ok=True)
            (site / "dist/last-good-sentinel").write_bytes(b"last good output\n")
        before = parity.snapshot(site)
        zig = run(args.oracle, site, probe)
        if read_only and zig["tree"] != before:
            raise parity.InvalidRun(f"oracle read-only command wrote to the site: {probe}")
        shutil.rmtree(site)
        parity.assemble_site(str(site), case, str(args.corpus))
        if read_only:
            (site / "dist").mkdir(exist_ok=True)
            (site / "dist/last-good-sentinel").write_bytes(b"last good output\n")
        before = parity.snapshot(site)
        blood = run(args.candidate, site, probe)
        if read_only and blood["tree"] != before:
            raise parity.InvalidRun(f"candidate read-only command wrote to the site: {probe}")
    fields = [k for k in zig if k != "root" and zig[k] != blood[k]]
    if probe == "build --timings" and "stdout" in fields and timings_match(zig["stdout"], blood["stdout"]):
        fields.remove("stdout")
    if probe in ("--version", "-V") and "stdout" in fields and version_match(zig["stdout"], blood["stdout"]):
        fields.remove("stdout")
    if probe == "--build-info" and "stdout" in fields and build_info_match(zig["stdout"], blood["stdout"]):
        fields.remove("stdout")
    return zig, blood, fields


VERSION_RE = re.compile(r"^boris/[0-9]+\.[0-9]+\.[0-9]+(?:[+-][0-9A-Za-z.-]+)?$")
REVISION_RE = re.compile(r"^(?:|[0-9a-f]{40})$")


def version_match(zig_stdout, blood_stdout):
    """CLI --version/-V may report Boris-Blood's own release version while
    retaining the exact `boris/<ver>\\n` line format."""
    try:
        zig_text = zig_stdout.decode("utf-8")
        blood_text = blood_stdout.decode("utf-8")
    except UnicodeDecodeError:
        return False
    if not (zig_text.endswith("\n") and blood_text.endswith("\n")):
        return False
    return bool(VERSION_RE.fullmatch(zig_text[:-1]) and VERSION_RE.fullmatch(blood_text[:-1]))


def build_info_match(zig_stdout, blood_stdout):
    """CLI --build-info may report Boris-Blood's own release version and
    embedded Git revision while keeping the exact JSON schema."""
    try:
        zig = json.loads(zig_stdout)
        blood = json.loads(blood_stdout)
    except (TypeError, ValueError):
        return False
    expected_keys = {"format", "schemaVersion", "version", "vcsRevision"}
    for payload in (zig, blood):
        if not isinstance(payload, dict) or set(payload) != expected_keys:
            return False
        if payload["format"] != "boris-build-info" or payload["schemaVersion"] != "1":
            return False
        if not isinstance(payload["version"], str) or not VERSION_RE.fullmatch(payload["version"]):
            return False
        if not isinstance(payload["vcsRevision"], str) or not REVISION_RE.fullmatch(payload["vcsRevision"]):
            return False
    return True


TIMINGS_COUNTERS = {"page_reads", "include_reads", "dirty_pages", "cached_page_skips",
                    "committed_files", "staged_page_writes", "unchanged_page_reuses"}


def timings_match(zig_stdout, blood_stdout):
    """Phase nanoseconds vary per run; compare schema, phase/counter shape and
    the deterministic counters both compilers account identically."""
    try:
        zig = json.loads(zig_stdout)
        blood = json.loads(blood_stdout)
    except (TypeError, ValueError):
        return False
    if zig.get("format") != "boris-timings" or blood.get("format") != "boris-timings":
        return False
    if zig.get("schemaVersion") != blood.get("schemaVersion") or zig.get("mode") != blood.get("mode"):
        return False
    for section in ("phases", "counters"):
        zsec, bsec = zig.get(section), blood.get(section)
        if not isinstance(zsec, dict) or not isinstance(bsec, dict) or set(zsec) != set(bsec):
            return False
        if any(not isinstance(v, int) or isinstance(v, bool) or v < 0 for v in (*zsec.values(), *bsec.values())):
            return False
    if any(zig["counters"][k] != blood["counters"][k] for k in TIMINGS_COUNTERS):
        return False
    return all(isinstance(v, int) and not isinstance(v, bool) and v >= 0 for v in (zig.get("totalNs"), blood.get("totalNs")))


def inventory(args):
    parity.verify_pin(str(args.corpus), str(ROOT))
    for line in (ROOT / "docs/cli-inputs.sha256").read_text().splitlines():
        digest, path = line.split("  ")
        if hashlib.sha256((args.corpus / path).read_bytes()).hexdigest() != digest:
            raise parity.InvalidRun("changed CLI reference: " + path)
    with tempfile.TemporaryDirectory() as temp:
        help_result = run(args.oracle, Path(temp), "--help")
    if help_result["exit"] or help_result["stdout"] or hashlib.sha256(help_result["stderr"]).hexdigest() != HELP_SHA256:
        raise parity.InvalidRun("unexpected pinned help")
    cases = list(sites(args.corpus))
    probes = [p for _, _, group in cases for p in group]
    verify_surface(help_result["stderr"], probes, reference_commands(args.corpus))
    rows = []
    gaps = 0
    for name, case, probes in cases:
        for probe in probes:
            zig, blood, fields = compare_probe(args, case, probe)
            if fields:
                gaps += 1
                if args.verbose:
                    print(name, probe, *parity.compare_results(zig, blood), sep="\n  ", file=sys.stderr)
            rows.append(f"| {name} | `boris{' ' if probe else ''}{probe}` | {zig['exit']} | "
                        f"{blood['exit']} | {', '.join(fields) or 'match'} |")
    report = [f"# CLI probes · {gaps} gaps in {len(rows)} comparisons", "",
              "Generated by `scripts/cli_inventory.py`. See [scope and limitations](CLI.md).", "",
              "| Fixture | Invocation | Zig exit | Blood exit | Differences |",
              "|---|---|---:|---:|---|", *rows]
    return "\n".join(report) + "\n", gaps


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("oracle", "candidate", "corpus"):
        parser.add_argument("--" + arg, required=True, type=lambda p: Path(p).resolve(strict=True))
    parser.add_argument("--verbose", action="store_true", help="show first differences")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--print", action="store_true", help="write Markdown to stdout for review")
    mode.add_argument("--strict", action="store_true", help="fail on any remaining gap")
    args = parser.parse_args()
    try:
        report, gaps = inventory(args)
        if args.print:
            print(report, end="")
            return 0
        print(report.splitlines()[0])
        expected = MATRIX.read_text()
        if report != expected:
            sys.stderr.writelines(difflib.unified_diff(expected.splitlines(True), report.splitlines(True),
                                                       "reviewed", "observed"))
            return 1
        return int(args.strict and gaps > 0)
    except (parity.InvalidRun, OSError, subprocess.TimeoutExpired) as error:
        print(error, file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
