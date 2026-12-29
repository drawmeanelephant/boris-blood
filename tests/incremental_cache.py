"""Compare incremental output trees and Doctor caches with the pinned Zig build on cold and warm runs.

Usage: python3 tests/incremental_cache.py <candidate> <oracle-root>
Each compiler runs in the same directory with its own previous dist tree.
"""
from pathlib import Path
import json
import shutil
import subprocess
import sys
import tempfile


def snapshot(base):
    return {p.relative_to(base): p.read_bytes() for p in base.rglob("*") if p.is_file()}



def render_probe(root):
    """Instrument a temporary compiler copy at the actual preflight render call."""
    repo = Path(__file__).resolve().parents[1]
    marker = b"BORIS_TEST_PREFLIGHT_RENDER\n"
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp) / "compiler"
        shutil.copytree(repo, work, ignore=shutil.ignore_patterns(".git", ".blood", "__pycache__"))
        source = work / "packages/cli/compiler_cli.blood"
        text = source.read_text()
        signature = ") -> Result<Vec<boris.core.HeadingPage>, Vec<boris.core.Diagnostic>> {"
        assert text.count(signature) == 1
        text = text.replace(signature, signature[:-1] + "needs { std.sys.Stdio } {")
        call = "            match boris.core.render_boris_body(plans[index].bootstrap.clone()"
        assert text.count(call) == 1
        text = text.replace(call, '            std.sys.Stdio.eprintln("BORIS_TEST_PREFLIGHT_RENDER")\n' + call)
        source.write_text(text)
        binary = Path(tmp) / "boris-instrumented"
        subprocess.run(["blood", "build", "boris.main", "-o", binary], cwd=work, check=True)
        site = Path(tmp) / "site"
        site.mkdir()
        shutil.copytree(root / "themes", site / "themes")
        shutil.copytree(root / "static", site / "static")
        (site / "content").mkdir()
        content = site / "content"
        (content / "includes").mkdir()
        (content / "start.md").write_text("# Start\n\n[[target#intro]] [[target#details]] [[target#intro]]\n")
        (content / "target.md").write_text("# Intro\n\n{{include includes/outer.md}}\n\n[Other](other.md)\n")
        (content / "other.md").write_text("# Other\n\n[[target#intro]]\n")
        (content / "includes/outer.md").write_text("{{include includes/inner.md}}\n")
        inner = content / "includes/inner.md"
        inner.write_text("## Details\n\n## Details\n")
        counts = {}
        old_rows = {}
        for step in ("cold", "warm", "changed-heading", "warm-edited", "doclink-change",
                     "stale-row", "bad-key", "bad-digest", "duplicate-row", "missing-row", "bad-json", "missing-cache", "removed-heading", "missing-fragment"):
            if step == "changed-heading":
                inner.write_text("## Details\n\n## Details\n\n## Extra\n")
            if step == "doclink-change":
                (content / "other.md").write_text("---\nid: renamed\n---\n# Other\n")
            if step == "removed-heading":
                inner.write_text("## Gone\n")
            if step == "missing-fragment":
                inner.write_text("## Details\n\n## Details\n\n## Extra\n")
                (content / "start.md").write_text("# Start\n\n[[target#absent]]\n[[target#also-absent]]\n")
            results = []
            for compiler, out in ((root / "zig-out/bin/boris", "zig"), (binary, "blood")):
                if step != "cold":
                    (site / out).rename(site / "dist")
                cache = site / "dist/.boris-cache/heading-harvest.json"
                if step == "stale-row":
                    data = json.loads(cache.read_text())
                    data["entries"][0] = old_rows[out]
                    cache.write_text(json.dumps(data))
                if step == "bad-key":
                    data = json.loads(cache.read_text())
                    data["entries"][0]["harvest_key"] = "stale"
                    cache.write_text(json.dumps(data))
                if step == "bad-digest":
                    data = json.loads(cache.read_text())
                    data["entries"][0]["ids_digest"] = "corrupt"
                    cache.write_text(json.dumps(data))
                if step in ("duplicate-row", "missing-row"):
                    data = json.loads(cache.read_text())
                    if step == "duplicate-row":
                        data["entries"].append(data["entries"][0])
                    else:
                        data["entries"] = []
                    cache.write_text(json.dumps(data))
                if step == "bad-json":
                    cache.write_text("{")
                if step == "missing-cache":
                    cache.unlink()
                before = snapshot(site / "dist") if step in ("removed-heading", "missing-fragment") else None
                timings = [] if step in ("removed-heading", "missing-fragment") else ["--timings"]
                run = subprocess.run([compiler, "build", "--incremental", *timings], cwd=site,
                                     capture_output=True, timeout=30)
                if out == "blood":
                    counts[step] = run.stderr.count(marker)
                stderr = run.stderr.replace(marker, b"")
                if step in ("removed-heading", "missing-fragment"):
                    assert run.returncode != 0
                    assert snapshot(site / "dist") == before, (out, "last-good output changed")
                    valid_before = snapshot(site / "dist")
                    validate = subprocess.run([compiler, "validate"], cwd=site, capture_output=True, timeout=30)
                    assert validate.returncode != 0
                    assert snapshot(site / "dist") == valid_before, (out, "validate wrote output")
                    results.append((run.returncode, run.stdout, stderr, validate.returncode, validate.stdout, validate.stderr.replace(marker, b"")))
                else:
                    assert run.returncode == 0, (out, step, stderr)
                    counters = json.loads(run.stdout)["counters"]
                    keys = ("dirty_pages", "cached_page_skips", "staged_page_writes", "unchanged_page_reuses")
                    results.append((run.returncode, stderr, {key: counters[key] for key in keys}))
                    if step == "warm":
                        before = snapshot(site / "dist")
                        validate = subprocess.run([compiler, "validate"], cwd=site, capture_output=True, timeout=30)
                        assert validate.returncode == 0, validate.stderr
                        assert snapshot(site / "dist") == before, (out, "validate wrote output")
                if step == "cold":
                    old_rows[out] = json.loads(cache.read_text())["entries"][0]
                (site / "dist").rename(site / out)
            assert results[0] == results[1], (step, results)
            if step not in ("removed-heading", "missing-fragment"):
                zig, blood = snapshot(site / "zig"), snapshot(site / "blood")
                for path in sorted(zig.keys() | blood.keys()):
                    assert zig.get(path) == blood.get(path), (step, path)
                clean = subprocess.run([binary, "build", "--incremental"], cwd=site, capture_output=True, timeout=30)
                assert clean.returncode == 0, (step, clean.stderr)
                published = lambda tree: {p: data for p, data in tree.items() if ".boris-cache" not in p.parts}
                assert published(snapshot(site / "dist")) == published(blood), (step, "clean rebuild")
                shutil.rmtree(site / "dist")
        expected = {"cold": 1, "warm": 0, "changed-heading": 1, "warm-edited": 0,
                    "doclink-change": 1, "stale-row": 1, "bad-key": 1, "bad-digest": 1,
                    "duplicate-row": 1, "missing-row": 1, "bad-json": 1, "missing-cache": 1, "removed-heading": 1, "missing-fragment": 0}
        assert counts == expected, (counts, expected)
        print(f"preflight body renders: {counts}")
        print("probe byte parity: cold, warm, edited, damaged-cache and failing builds match Zig")



def compare_preflight_failures(candidate, root):
    """Check graph rejection and the first fragment error after a warm build."""
    with tempfile.TemporaryDirectory() as tmp:
        site = Path(tmp)
        shutil.copytree(root / "themes", site / "themes")
        shutil.copytree(root / "static", site / "static")
        content = site / "content"
        content.mkdir()
        (content / "target.md").write_text("# Present\n")
        (content / "a.md").write_text("# A\n\n[[target#present]]\n")
        (content / "a-z.md").write_text("# Z\n\n[[target#present]]\n")
        for step in ("cold", "warm", "duplicate-page-id", "source-order"):
            if step == "duplicate-page-id":
                (content / "duplicate.md").write_text("---\nid: target\n---\n# Duplicate\n")
            if step == "source-order":
                (content / "duplicate.md").unlink()
                (content / "a.md").write_text("# A\n\n[[target#first-missing]]\n")
                (content / "a-z.md").write_text("# Z\n\n[[target#second-missing]]\n")
            results = []
            for binary, name in ((root / "zig-out/bin/boris", "zig"), (candidate, "blood")):
                if step != "cold":
                    (site / name).rename(site / "dist")
                before = snapshot(site / "dist") if step not in ("cold", "warm") else None
                build = subprocess.run([binary, "build", "--incremental"], cwd=site, capture_output=True, timeout=30)
                if before is None:
                    assert build.returncode == 0, (name, step, build.stderr)
                    results.append((build.returncode, build.stdout, build.stderr))
                else:
                    assert build.returncode != 0 and snapshot(site / "dist") == before, (name, step)
                    validate = subprocess.run([binary, "validate"], cwd=site, capture_output=True, timeout=30)
                    assert validate.returncode != 0 and snapshot(site / "dist") == before, (name, step, "validate")
                    if step == "duplicate-page-id":
                        assert b"EDUPLICATEID" in build.stderr and b"target" in build.stderr, build.stderr
                    else:
                        assert b"a.md:3:1" in build.stderr and b"target#first-missing" in build.stderr, build.stderr
                        assert b"second-missing" not in build.stderr, build.stderr
                    results.append((build.returncode, build.stdout, build.stderr,
                                    validate.returncode, validate.stdout, validate.stderr))
                (site / "dist").rename(site / name)
            assert results[0] == results[1], (step, results)
            assert snapshot(site / "zig") == snapshot(site / "blood"), step
        print("duplicate page ID and source-order failures match Zig; last-good output and validate preserved")


def compare(candidate, root, case):
    with tempfile.TemporaryDirectory() as tmp:
        site = Path(tmp)
        args = ["build", "--incremental", "--timings"]
        if case == "starter":
            subprocess.run([root / "zig-out/bin/boris", "init", "site", "--quiet"], cwd=site, check=True)
            site = site / "site"
            shutil.copytree(root / "docs/contracts/fixtures/theme-site/experimental-theme",
                            site / "experimental-theme")
            args.extend(["--theme", "experimental-theme"])
        elif case == "theme":
            shutil.copytree(root / "docs/contracts/fixtures/theme-site", site, dirs_exist_ok=True)
            args.extend(["--theme", "experimental-theme"])
        else:
            shutil.copytree(root / "themes", site / "themes")
            shutil.copytree(root / "static", site / "static")
            if case in ("semantic-relations", "wiki-heading-fragments"):
                shutil.copytree(root / "docs/contracts/fixtures" / case / "content", site / "content")
            elif case == "valid":
                shutil.copytree(root / "fixtures/content/valid", site / "content")
            else:
                (site / "content").mkdir()
                (site / "content/start.md").write_text("# Start\n\n[[target#intro]]\n")
                (site / "content/target.md").write_text("# Intro\n\n## Details\n\n[Back](start.md)\n")

                if case == "include":
                    (site / "content/includes").mkdir()
                    (site / "content/start.md").write_text("{{include includes/outer.md}}\n")
                    (site / "content/includes/outer.md").write_text("{{include includes/inner.md}}\n")
                    (site / "content/includes/inner.md").write_text("[[target#intro]] and [[target]]\n")

        steps = ("cold", "warm", "refresh", "edit", "corrupt", "missing", "bad-manifest", "bad-doctor", "bad-proof")
        for step in steps:
            results = []
            if step == "edit":
                source = {"valid": "satellite-child", "theme": "index", "starter": "index",
                          "fragment": "target", "include": "includes/inner",
                          "semantic-relations": "guides/cache-v1", "wiki-heading-fragments": "guides/target"}[case]
                with (site / f"content/{source}.md").open("a") as page:
                    page.write("\n## More\n")
            for binary, out in ((root / "zig-out/bin/boris", "zig"), (candidate, "blood")):
                flags = []
                if step == "refresh":
                    flags.append("--refresh-evidence")
                    for rel in ("_boris/proof/checks.json", ".boris-cache/doctor-analysis/default.bin"):
                        path = site / out / rel
                        assert path.is_file(), path
                        path.write_bytes(b"stale")
                if step in ("corrupt", "missing"):
                    page = sorted(p for p in (site / out).rglob("*.html") if "_boris" not in p.parts)[0]
                    if step == "corrupt":
                        page.write_bytes(b"!" + page.read_bytes()[1:])
                    else:
                        page.unlink()
                if step == "bad-manifest":
                    (site / out / ".boris-cache/manifest.json").write_bytes(b"{")
                if step == "bad-doctor":
                    doctor = site / out / ".boris-cache/doctor-analysis/default.bin"
                    data = bytearray(doctor.read_bytes())
                    data[-1] ^= 1
                    doctor.write_bytes(data)
                if step == "bad-proof":
                    (site / out / "_boris/proof/claims.json").write_bytes(b"stale")
                if step != "cold":
                    (site / out).rename(site / "dist")
                result = subprocess.run([binary, *args, *flags], cwd=site,
                                        capture_output=True, check=True, timeout=15)
                (site / "dist").rename(site / out)
                counters = json.loads(result.stdout)["counters"]
                keys = ("dirty_pages", "cached_page_skips", "staged_page_writes", "unchanged_page_reuses")
                results.append((result.stderr, {key: counters[key] for key in keys}))
            assert results[0] == results[1], (case, step, results)
            if step == "bad-doctor":
                for out in ("zig", "blood"):
                    assert (site / out / ".boris-cache/doctor-analysis/default.bin").read_bytes() == data
            if step == "bad-manifest":
                before_damage = snapshot(site / "zig")
            if step == "bad-proof":
                assert snapshot(site / "zig") == before_damage
            if step == "refresh":
                for out, previous in (("zig", zig), ("blood", blood)):
                    if snapshot(site / out) != previous:
                        raise AssertionError(f"{case}: {out} failed to restore warm output")
            zig, blood = snapshot(site / "zig"), snapshot(site / "blood")
            paths = zig.keys() | blood.keys()
            for path in sorted(paths):
                if zig.get(path) != blood.get(path):
                    raise AssertionError(f"{case} {step}: {path}")
        print(f"{case}: diagnostics, render counters and full trees match across {len(steps)} builds")




def compare_adapted(candidate, root, mode):
    """Exercise pre-render reuse and compare every publication with a cold build."""
    with tempfile.TemporaryDirectory() as tmp:
        site = Path(tmp)
        shutil.copytree(root / "themes", site / "themes")
        shutil.copytree(root / "static", site / "static")
        (site / "content").mkdir()
        layout = site / "themes/boris/layouts/main.html"
        layout.write_text('<html><head><title>Site</title>{{head}}</head><body>{{content}}</body></html>\n')
        if mode == "head":
            ext, body, flag = "md", "# Home\n", []
            profile = {"format": "boris-publication-profile", "schema_version": 1,
                       "targets": [{"name": "default", "output": "dist", "theme": "themes/boris",
                                    "head": {"enabled": True, "base_url": "https://example.test", "ogp": "optional"}}]}
            (site / "profile.json").write_text(json.dumps(profile))
            flag = ["--profile", "profile.json"]
        else:
            ext, body = ("textile", "h1. Home\n") if mode == "textile" else ("cook", "Add @salt{1%g}.\n")
            flag = ["--" + mode]
        page = site / f"content/index.{ext}"
        page.write_text(f"---\ntitle: Home\nsummary: Original\n---\n{body}")
        (site / f"content/other.{ext}").write_text(f"---\ntitle: Other\n---\n{body}")
        if mode == "cooklang":
            page.write_text(page.read_text() + "\nServe with @./other{1%g}.\n")
        args = ["build", "--incremental", "--timings", *flag]
        for step in ("cold", "warm", "metadata", "adapter", "target", "profile", "xhtml", "html", "refusal"):
            if step == "metadata":
                page.write_text(page.read_text().replace("summary: Original", "summary: Updated"))
            if step == "adapter":
                page.write_text(page.read_text() + ("\nMore text.\n" if mode != "cooklang" else "\nAdd @pepper{2%g}.\n"))
            if step == "target" and mode == "cooklang":
                other = site / "content/other.cook"
                other.write_text(other.read_text().replace("title: Other", "title: Changed"))
            if step == "profile" and mode == "head":
                profile["targets"][0]["head"]["base_url"] = "https://changed.test"
                (site / "profile.json").write_text(json.dumps(profile))
            if step in ("xhtml", "html") and mode == "head":
                profile["targets"][0]["html_profile"] = step
                (site / "profile.json").write_text(json.dumps(profile))
            if step == "refusal":
                page.write_text(page.read_text().replace("title: Home", "parentEntry: forbidden"))
            results = []
            for binary, out in ((root / "zig-out/bin/boris", "zig"), (candidate, "blood")):
                if step != "cold":
                    (site / out).rename(site / "dist")
                before = snapshot(site / "dist") if (site / "dist").exists() else None
                result = subprocess.run([binary, *args], cwd=site, capture_output=True, timeout=15)
                if step == "refusal":
                    assert result.returncode != 0 and snapshot(site / "dist") == before
                    results.append((result.returncode, result.stderr))
                else:
                    assert result.returncode == 0, result.stderr.decode()
                    counters = json.loads(result.stdout)["counters"]
                    if step == "warm":
                        assert counters["cached_page_skips"] == 2, (mode, counters)
                    if step in ("metadata", "adapter"):
                        assert counters["cached_page_skips"] == 1, (mode, step, counters)
                    results.append((result.returncode, result.stderr, counters["cached_page_skips"]))
                (site / "dist").rename(site / out)
            assert results[0] == results[1], (mode, step, results)
            assert snapshot(site / "zig") == snapshot(site / "blood"), (mode, step)
            if step != "refusal":
                clean = subprocess.run([candidate, *args], cwd=site, capture_output=True, timeout=15)
                assert clean.returncode == 0, clean.stderr.decode()
                published = lambda tree: {p: data for p, data in tree.items() if ".boris-cache" not in p.parts}
                assert published(snapshot(site / "dist")) == published(snapshot(site / "blood")), (mode, step, "clean")
                shutil.rmtree(site / "dist")
        print(f"{mode}: warm reuse, edits, profile and refusal match Zig and clean publications")


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--render-probe":
        render_probe(Path(sys.argv[2]).resolve())
        sys.exit()
    compare_preflight_failures(Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve())
    for fixture in ("valid", "theme", "starter", "fragment", "include", "semantic-relations", "wiki-heading-fragments"):
        compare(Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve(), fixture)
    for mode in ("textile", "cooklang", "head"):
        compare_adapted(Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve(), mode)
    render_probe(Path(sys.argv[2]).resolve())
