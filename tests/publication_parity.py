"""Compare CLI projections, including failed replacements on a previously published site."""
import argparse
from pathlib import Path
import shutil
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import cli_inventory as inventory


URL = "--site-url https://example.test/"
META = f"{URL} --rss-title News --rss-description Updates"
PROBES = [
    f"--rss {META}", f"--rss-path feeds/news.xml {META} --rss-limit=1 --quiet",
    f"--rss {META} --input invalid", f"--rss-path feeds/news.xml {META} --input invalid --quiet",
    f"--rss-path linked/news.xml {META}", f"--rss-path content/news.xml {META}",
    f"--rss-path ../outside {META}", "--rss-path /absolute", "--rss", "--rss --rss",
    "--rss-limit=501", "--rss --rss-limit 0", "--rss --rss-limit invalid",
    "--rss --out ir", "--rss-path=feed.xml --html", "--rss --sitemap",
    "--context --rss", "--rss --html --out ir", "--rss --rag", "--rss --no-rag",
    "--rss --llms", "--rss --format json", f"--rss {META} --report rep",
    f'--rss {URL} --rss-title="A&B" --rss-description=<updates> --rss-limit=2',
    "--rss-title News", URL, f"--rss {META} --jobs 2", f"--rss {META} --incremental",
    f"build --sitemap {URL}", f"build --sitemap-path=maps/site.xml {URL}",
    f"build --sitemap-path=maps/site.xml {URL} --input invalid",
    f"build --sitemap-path posts/first.html {URL}", f"validate --sitemap-path posts/first.html {URL}",
    "build --sitemap-path ../bad", "--sitemap-path /absolute", "--sitemap-path _boris/search/map",
    "--sitemap-path .boris-cache/map", "--sitemap-path a//b", "--sitemap",
    "--rss --target-layout default=x", "--rss --layout-rule default id:home x",
    f"build --sitemap {URL} --target a=one --target b=two",
    "build", f"--rss-path themes {META}", "build --profile p --rss",
    "--sitemap --site-url bad", "--sitemap --site-url https://example.test/a?b",
    f"build --sitemap {URL} --out ir", "check --sitemap", "proof verify --rss-path news.xml",
]


def exercise(binary, site, corpus):
    inventory.parity.assemble_site(str(site), {"content": str(corpus / "fixtures/rss-site/content")}, str(corpus))
    shutil.copytree(corpus / "docs/contracts/fixtures/semantic-relations-invalid/content", site / "invalid")
    (site / "linked").symlink_to("content", target_is_directory=True)
    for probe in PROBES:
        yield inventory.run(binary, site, probe)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("corpus", "oracle", "candidate"):
        parser.add_argument("--" + name, type=Path, required=True)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as tmp:
        site = Path(tmp) / "site"
        expected = list(exercise(args.oracle.resolve(), site, args.corpus))
        shutil.rmtree(site)
        actual = exercise(args.candidate.resolve(), site, args.corpus)
        failures = 0
        for probe, zig, blood in zip(PROBES, expected, actual, strict=True):
            if zig != blood:
                print(probe, *inventory.parity.compare_results(zig, blood), sep="\n  ")
                failures += 1
        if failures:
            raise SystemExit(f"{failures} publication mismatches")
    print(f"{len(PROBES)} publication comparisons matched")


if __name__ == "__main__":
    main()
