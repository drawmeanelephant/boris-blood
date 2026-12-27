"""Run the M5 contract trees with the existing parity runner and its corpus pin."""
import argparse
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import parity


def case(name, content, argv, status, *, readonly=False, golden=None, output=None):
    parity.COMMANDS[name] = argv
    return dict(name=name, content=str(content), commands=[name], status=status,
                preserve_tree=readonly, golden=golden, output=output)


def cases(fixtures):
    for mode in ("textile", "cooklang"):
        family = fixtures / (mode + "-compatibility")
        flag = "--" + mode
        for tree in ("valid", "invalid", "mixed"):
            content = (family if tree == "valid" else family / tree) / "content"
            for command, argv in (("validate", ["validate"]), ("ir", ["--out", "ir"]),
                                  ("build", ["build"])):
                for quiet in (False, True):
                    name = f"{mode}-{tree}-{command}" + ("-quiet" if quiet else "")
                    args = argv + [flag] + (["--quiet"] if quiet else [])
                    yield case(name, content, args, int(tree != "valid"),
                               readonly=command == "validate")
        yield case(mode + "-default", family / "content", ["validate"], 1, readonly=True)
        for source in sorted((family / "invalid/content").iterdir()):
            yield case(mode + "-" + source.stem, source, ["--out", "ir", flag], 1)

    cook = fixtures / "cooklang-compatibility"
    content = cook / "content"
    yield case("mode-conflict", content, ["--textile", "--cooklang"], 2, readonly=True)
    scale = ["recipe-scale", "--cooklang", "--id", "carbonara"]
    for form, selector in (("x2", ["--factor", "2"]), ("servings-4", ["--servings", "4"])):
        golden = cook / "expected" / f"recipe-scale-carbonara-{form}.json"
        for output in (None, "view.json"):
            argv = scale + selector + (["--out", output] if output else [])
            yield case("scale-" + form + ("-file" if output else ""), content,
                       argv, 0, readonly=True, golden=golden, output=output)
    for name, args in (("both", ["--factor", "2", "--servings", "4"]),
                       ("missing", []), ("zero", ["--factor", "0"]),
                       ("projection", ["--factor", "2", "--no-rag"])):
        yield case("scale-" + name, content, scale + args, 2, readonly=True)
    for tree in ("invalid", "mixed"):
        yield case("scale-" + tree, cook / tree / "content", scale + ["--factor", "2"],
                   1, readonly=True)


def compare(oracle, candidate, spec):
    diffs = parity.compare_results(oracle, candidate)
    if oracle["exit"] != spec["status"]:
        diffs.append(f"unexpected oracle status {oracle['exit']}, expected {spec['status']}")
    for label, result in (("oracle", oracle), ("candidate", candidate)):
        if spec["golden"] and result["stdout"] != spec["golden"].read_bytes():
            diffs.append(label + " stdout differs from " + spec["golden"].name)
        if spec["preserve_tree"]:
            tree = result["tree"].copy()
            if spec["output"]:
                output = spec["output"]
                path = Path(result["root"]) / output
                if not path.is_file() or path.read_bytes() != result["stdout"]:
                    diffs.append(label + " output file differs from stdout")
                tree.pop(output, None)
            if tree != result["before"]:
                diffs.append(label + " changed the read-only site")
    return diffs


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("oracle", "candidate", "corpus"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--keep")
    args = parser.parse_args()
    corpus = args.corpus.resolve()
    parity.verify_pin(corpus, ROOT)
    suite = list(cases(corpus / "docs/contracts/fixtures"))
    oracle = args.oracle.resolve()
    for binary in (oracle, args.candidate.resolve()):
        if parity.run_parity(oracle, binary, corpus, suite, keep=args.keep, compare=compare):
            return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
