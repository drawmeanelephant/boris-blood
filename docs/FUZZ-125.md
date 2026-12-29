# Deterministic regression coverage

The reference is `src/fuzz.zig` at the revision in `docs/ORACLE.md`. The
Blood direct-seam test uses Park–Miller seed 185987133 (the Zig seed
`0xB0B15F027` reduced modulo 2147483647), not Zig's PRNG or its exact input
sequence. Replay it with:

```sh
BLOOD_NO_VERDICT_CACHE=1 blood test -k 'bounded deterministic frontmatter parser and component renderer properties'
blood build boris.main -o /tmp/boris-fuzz
python3 tests/fuzz_ingest.py /tmp/boris-fuzz
python3 tests/graph_properties.py /tmp/boris-fuzz
python3 tests/hostile_invariants.py --oracle EXPORT/zig-out/bin/boris --candidate /tmp/boris-fuzz --corpus EXPORT
```

| Zig property | Blood evidence |
| --- | --- |
| Frontmatter never crashes; successful body is an input suffix | 256 direct calls, bounded printable ASCII and valid multibyte UTF-8, plus structured templates; success checks the body suffix. Another 257 CLI inputs include arbitrary bytes and check invalid UTF-8 is rejected. |
| Component tokenizer never crashes for valid UTF-8 and rejects invalid UTF-8 | 256 direct component scans with structured and random valid strings; all returned spans are checked. Invalid bytes are checked at CLI ingestion, before the string-only scanner. |
| Renderer does not crash for bounded arbitrary bytes or structured Markdown | 128 direct renderer calls on bounded valid UTF-8 and structured inputs; errors are accepted. Arbitrary bytes do not reach this string-only seam. |
| Graph topology matches an independent model | `graph_properties.py` checks 125 three-page topologies, four larger graphs, and duplicate IDs. |

The CLI byte generator uses Python's seeded `random.Random` with seed
`0xB0B15F027`; each of 256 inputs has at most 512 bytes, followed by the
explicit invalid UTF-8 component example. On a failure the runner deletes
chunks while preserving the failure category, writes the reduced bytes under
`tests/fixtures/fuzz-failures/`, and prints a `--replay` command. No failures
were found in this run, so no failure fixture is claimed.

The five pinned hostile trees run through HTML, IR, context, working RAG and
complete RAG. The independent checks inspect JSON/JSONL, titles, metadata,
context digests, paths and generated table shape, and require EUNICODE with
no published artifacts for the rejected tree (IR writes a failure report).
Each run also compares output snapshots and diagnostics with Zig. The test
corrupts a temporary result for every mode and requires the checks to reject
it. These checks do not constitute a general YAML or HTML validator; they
check the fixture-specific containers and properties documented in the test.

Remaining gaps relative to the pinned Zig fuzz test: direct arbitrary-byte
frontmatter and renderer inputs, tokenizer invalid-UTF-8 at its own seam,
Zig-identical PRNG streams and component mutations, injected allocation or
writer failures, and random 1–12 node graph generation. The current graph
suite uses exhaustive small graphs and fixed larger examples instead. The
Blood PRNG generator is not a shrinking framework for direct-seam failures;
minimize a failing direct input into a named regression test and record the
replay command before treating it as fixed.
