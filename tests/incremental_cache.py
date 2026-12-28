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


if __name__ == "__main__":
    for fixture in ("valid", "theme", "starter", "fragment", "include", "semantic-relations", "wiki-heading-fragments"):
        compare(Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve(), fixture)
