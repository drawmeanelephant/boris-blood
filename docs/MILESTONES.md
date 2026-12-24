# Boris Blood milestones

Each heading defines a GitHub milestone. Its **Goal** is the parent issue.
Each bullet is a native sub-issue with an acceptance test. Assign both
levels to the milestone. Track completion in GitHub, not in two checklists.

Close a task with a linked change and a passing run or reproducible evidence.
Close the parent only when every child is complete and the goal holds on
both Linux and macOS. Link blocked work rather than counting it as passed.
Keep the two CI checks required on `main` once their first runs pass.
Use the [replacement spec](REPLACEMENT.md) for oracle and cutover rules.

## M1: Trust the comparison

**Goal:** Detect real regressions without touching the Zig checkout.

- **Pin the oracle and corpus.** Rebuild a reviewed Zig revision from a clean export. Record toolchain pins, binary digests, source licenses and fixture paths. Confirm the valid and invalid results in the spec.
- **Isolate the differential runner.** Compare two absolute binary paths in independent temporary sites with identical inputs. A failed build or missing executable must fail the run. Verify both source trees stay unchanged.
- **Prove exact comparisons.** Pass Zig against itself twice. Fail mutations to a byte, path, exit code, diagnostic order and sentinel file. Report the first difference and retain only public test artifacts.
- **Run parity checks in CI.** Require runner self-tests on pull requests. Show the full corpus result separately, including unsupported cases. Demonstrate the spike fails `validate` without reporting parity.

## M2: Compile the graph

**Goal:** Emit the same base IR and source diagnostics as Zig.

- **Discover sources deterministically.** Compare nested IDs, empty files, invalid paths and malformed UTF-8 against fixtures. Repeat with reversed file creation order.
- **Parse frontmatter with source locations.** Accept `parent`. Reject both legacy spellings at 2:1 in the minimal cases. Match duplicate-key and unclosed-block diagnostic bytes.
- **Validate graph topology.** Match the four-level hierarchy, duplicate IDs, missing parents, self-parent and cycles. Confirm inline Asides never create graph nodes.
- **Emit IR and graph health reports.** Compare the entire `--out ir --no-rag` directory byte for byte on valid, semantic-relations and repository inputs. Check base 0.2.0, relations 0.3.0 and `check` exit behavior on findings. See the [IR cases](REPLACEMENT.md#ir-cases).

## M3: Build the first compatible site

**Goal:** Build unchanged content into byte-identical HTML and assets.

- **Prove EventStream source ranges.** Start alongside M1. Test repeated URLs, UTF-8, CRLF, escaped syntax, code spans, includes and wiki fragments. Show only intended destination bytes change.
- **Render Boris Markdown.** Match the probe and Oliver compatibility fixtures, including duplicate heading IDs, literal tasks, tables, raw HTML, plain text and fenced-code newlines.
- **Assemble the complete output tree.** Compare default builds for valid fixtures and repository content. Include layout, navigation, themes and content-local assets. Reject extra files.
- **Share build preflight with validate.** Match all nine invalid suites and missing-layout failure. Prove `validate` creates nothing and leaves existing output intact on success and failure.

## M4: Rebuild and project safely

**Goal:** Keep clean, incremental and parallel builds equivalent across targets.

- **Invalidate dependencies correctly.** Edit an included file, rename a page and remove an asset. Compare every incremental result with a clean build and check stale paths disappear.
- **Match parallel builds.** Compare single-worker and multi-worker outputs and diagnostic order across repeated valid and failing builds.
- **Isolate target publication.** Exercise overlapping destinations and a failed target. Check exit status and each previously committed tree against the oracle.
- **Match projections and reports.** Compare RSS, sitemap, search, llms, context, RAG, graph and impact outputs. Check disabled projections create no artifacts.

## M5: Preserve publication contracts

**Goal:** Reproduce publication plans and evidence without accidental external writes.

- **Match profiles, Pages and proof verification.** Compare normalized plans and proof packs. Tamper with a binding and require the same refusal as Zig.
- **Port Standard.site.** Compare offline records, plans and verification. Test session handling, reconciliation and prune refusal against a controlled endpoint. Require TLS review before live use.
- **Port Nostr commands.** Verify library feasibility early. Compare offline plans and signing with public test vectors. Exercise publish reports against a local relay only. Require dependency review.
- **Preserve optional adapters.** Match Textile and Cooklang fixtures and `recipe-scale`. Check recipe IR 0.4.0, including recipes with relations. Verify adapters remain opt-in and scaling does not rewrite inputs.

## M6: Support existing hosts

**Goal:** Run existing authoring and embedding clients without a Zig process.

- **Match starter sites.** Compare `init` archetype trees and rejection of unsafe overwrites in temporary directories.
- **Restore the authoring loop.** Check watch NDJSON, loopback preview and reload through a valid edit, failed edit and recovery. Confirm the last good output survives.
- **Connect the editor host.** Use the existing Svelte client to open, edit, validate and preview a fixture. Compare diagnostics with the CLI rather than adding another parser.
- **Verify the Wasm ABI.** Start the feasibility probe early. Run the existing Worker against Blood `compileBundle` for successful and malformed bundles and compare results.

## M7: Retire Zig from delivery

**Goal:** Ship and roll back a release without requiring Zig on user machines.

- **Close the compatibility matrix.** Reconcile pinned CLI help, contracts and release tests. Pass the complete corpus, hostile fixtures and fuzz regressions with no omitted commands or unexplained differences.
- **Enforce resource budgets.** Agree on limits before measuring. Record cold builds, incremental edits and peak memory on identical hardware and inputs. Reject candidates over budget.
- **Package release candidates.** Build from a reviewed tag on standard runners. Verify checksums and run installed binaries on clean Linux and macOS hosts without Zig. Keep publishing manual until approved.
- **Rehearse cutover and rollback.** Dual-run the release inputs with one publisher. Restore the previous binary and assets, rebuild and compare. Record release approval before switching the default.
