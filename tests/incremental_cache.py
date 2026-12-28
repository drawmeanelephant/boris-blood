"""Compare incremental JSON caches with the pinned Zig build on cold and warm runs.

Usage: python3 tests/incremental_cache.py <candidate> <oracle-root>
The CLI inventory independently checks whole trees including doctor-analysis.
"""
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile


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

        for step in ("cold", "warm", "edit"):
            if step == "edit":
                source = {"valid": "satellite-child", "theme": "index", "fragment": "target"}[case]
                with (site / f"content/{source}.md").open("a") as page:
                    page.write("\n## More\n")
            for binary, out in ((root / "zig-out/bin/boris", "zig"), (candidate, "blood")):
                subprocess.run([binary, *args, "--html-dir", out], cwd=site, check=True, timeout=15)
            paths = ["heading-harvest.json", "evidence-state/default.json"]
            # Wiki source fingerprints still use Blood's rendered-output fallback.
            if case != "fragment":
                paths.append("manifest.json")
            for name in paths:
                path = Path(".boris-cache") / name
                if (site / "zig" / path).read_bytes() != (site / "blood" / path).read_bytes():
                    raise AssertionError(f"{case} {step}: {path}")
        print(f"{case}: cold, warm and edited JSON caches match")


if __name__ == "__main__":
    for fixture in ("valid", "theme", "fragment"):
        compare(Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve(), fixture)
