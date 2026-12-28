"""Compare incremental output trees and Doctor caches with the pinned Zig build on cold and warm runs.

Usage: python3 tests/incremental_cache.py <candidate> <oracle-root>
The CLI inventory independently compares full output trees.
"""
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile


def snapshot(base):
    return {p.relative_to(base): p.read_bytes() for p in base.rglob("*") if p.is_file()}


def compare(candidate, root, case):
    with tempfile.TemporaryDirectory() as tmp:
        site = Path(tmp)
        args = ["build", "--incremental", "--quiet"]
        if case == "theme":
            shutil.copytree(root / "docs/contracts/fixtures/theme-site", site, dirs_exist_ok=True)
            args.extend(["--theme", "experimental-theme"])
        else:
            shutil.copytree(root / "themes", site / "themes")
            shutil.copytree(root / "static", site / "static")
            if case == "valid":
                shutil.copytree(root / "fixtures/content/valid", site / "content")
            else:
                (site / "content").mkdir()
                (site / "content/start.md").write_text("# Start\n\n[[target#intro]]\n")
                (site / "content/target.md").write_text("# Intro\n\n## Details\n\n[Back](start.md)\n")

        for step in ("cold", "warm", "refresh", "edit"):
            if step == "edit":
                source = {"valid": "satellite-child", "theme": "index", "fragment": "target"}[case]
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
                subprocess.run([binary, *args, *flags, "--html-dir", out], cwd=site, check=True, timeout=15)
            if step == "refresh":
                for out, previous in (("zig", zig), ("blood", blood)):
                    if snapshot(site / out) != previous:
                        raise AssertionError(f"{case}: {out} failed to restore warm output")
            zig, blood = snapshot(site / "zig"), snapshot(site / "blood")
            paths = zig.keys() | blood.keys()
            if case == "fragment":
                # Wiki source fingerprints still use Blood's rendered-output fallback.
                paths.discard(Path(".boris-cache/manifest.json"))
            for path in sorted(paths):
                if zig.get(path) != blood.get(path):
                    raise AssertionError(f"{case} {step}: {path}")
        print(f"{case}: cold, warm, refreshed and edited cache artifacts match")


if __name__ == "__main__":
    for fixture in ("valid", "theme", "fragment"):
        compare(Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve(), fixture)
