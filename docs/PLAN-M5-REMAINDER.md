# M5 remainder · #25 · TL;DR

> **Historical (2026-12-30):** M5 is complete and its milestone is
> closed; the risks and slices below were the plan of record while the
> work was open. Kept as the design record. Current status: [PLAN.md](PLAN.md).
1. **Risk 1 — source coordinates.** Split once and scan adapted bytes while retaining original offsets (Z/pipeline.zig:1189–1254).
2. **Risk 2 — graph loss.** Recipe wins version selection while relations remain independent (Z/ir_emit.zig:16–39, C/README.md:7).
3. **Risk 3 — arithmetic drift.** Preserve checked widths, reduction order and overflow fallback (O/cooklang_scale.zig:104–154,282–300).
4. Start at `a09467c`. Both Textile goldens and all three Textile errors passed isolated probes (section 1).
5. Finish mode selection and whole-tree refusal before exposing Cooklang (Z/scanner.zig:185–259).
6. Port Oliver’s typed parser into pure Blood. Keep filesystem effects in the host (B/package.blood:1–5).
7. Emit one reference edge and one separate `pairs_with` relation (C/content/carbonara.cook:6,26).
8. Lock both timers and compare both envelopes byte for byte (C/expected/recipe-scale-carbonara-x2.json:1–26).
9. Ship three gated slices, preserving all dependency and corpus pins (section 6, R/AGENTS.md:5–14).

## 1. Baseline and coverage

### Reading the evidence

Paths below are relative to these exact source trees.
A citation applies to its paragraph, list or table.
Function signatures and checklists describe proposed changes.
Captured output is evidence from the named input, never an additional fixture.

| Prefix | Root |
|---|---|
| R | `drawmeanelephant/boris-blood@ccec46e` |
| B | `drawmeanelephant/boris-blood@a09467c/packages/core` |
| H | `drawmeanelephant/boris-blood@a09467c/packages/cli` |
| Z | `drawmeanelephant/boris@b19bccc3/src` |
| D | `drawmeanelephant/boris@b19bccc3/docs/contracts` |
| C | `D/fixtures/cooklang-compatibility` |
| T | `D/fixtures/textile-compatibility` |
| O | `drawmeanelephant/oliver@8ce7c34/src` |

The source pin is `b19bccc3b3acb8be20692d6c7c32750affc982be`.
The matching Oliver revision is `8ce7c34d4a57a67a8ebce6115dd26077f30e639b`, package 1.3.1.
See R/docs/ORACLE.md:3–16 and Boris `build.zig.zon:9–11`.
Use clean exports and Zig 0.17.1. The local development binary is a different build.
R/docs/ORACLE.md:18–39,51–58 explains why source and behavior determine acceptance.

The Blood workspace pins 0.0.24 at R/workspace.blood:1–4.
Treat the older Blood version in R/docs/ORACLE.md:13 as historical.
The scope comes from R/docs/MILESTONES.md:49–56 and R/docs/REPLACEMENT.md:45–48,95–112.
Keep Standard.site, Nostr and all unaudited crypto/TLS work outside these changes.
No new dependencies, runtime subprocesses or hosted conversion services (R/AGENTS.md:8–14).

### PR evidence and real failures

[PR #73](https://github.com/drawmeanelephant/boris-blood/pull/73) was open as a draft at
`a09467c5af31948a7b469a01be76040d28615ced` during inspection.
The requested `5b4e998429c426e26a4077e2cebec8272d995f47` precedes that change.
The intervening diff touches only B/textile.blood, including lines 425–490.
Use the newer head to avoid repeating the unsupported-block work.

I read the historical failed Blood job logs on both platforms.
Line numbers below count lines in the downloaded job text, including setup.

| Revision | Ubuntu warning lines | macOS warning lines |
|---|---|---|
| 53f0217 | [331–337](https://github.com/drawmeanelephant/boris-blood/actions/runs/52001273265/job/160781847020) | [315–321](https://github.com/drawmeanelephant/boris-blood/actions/runs/52001273265/job/160781847328) |
| c46bf69 | [332–338](https://github.com/drawmeanelephant/boris-blood/actions/runs/52005667338/job/160795943914) | [318–324](https://github.com/drawmeanelephant/boris-blood/actions/runs/52005667338/job/160795944107) |
| 2697f7b | [333–339](https://github.com/drawmeanelephant/boris-blood/actions/runs/52020130836/job/160842312141) | [319–325](https://github.com/drawmeanelephant/boris-blood/actions/runs/52020130836/job/160842311852) |
| 167108c | [334–340](https://github.com/drawmeanelephant/boris-blood/actions/runs/52022172870/job/160848827271) | [318–324](https://github.com/drawmeanelephant/boris-blood/actions/runs/52022172870/job/160848827002) |

All four pairs report six `unused_local` warnings at the historical
`packages/core/textile.blood:263–266,348–350` and `empty_catch_swallow` at 431.
The repair at `5b4e998` removed the unused bindings and made conversion failure explicit.
Preserve the current diagnostic branch at B/textile.blood:448.
No parser change follows from those old lint failures.

[Run 52031126988](https://github.com/drawmeanelephant/boris-blood/actions/runs/52031126988)
passed both Blood jobs and Ubuntu parity.
The cancelled macOS parity job returned HTTP 404 `BlobNotFound` for its log.
I could not verify its cause. Exclude runner availability from implementation work.
[Run 52036096291](https://github.com/drawmeanelephant/boris-blood/actions/runs/52036096291)
passed both Blood jobs and Ubuntu parity. GitHub’s [macOS parity annotation](https://github.com/drawmeanelephant/boris-blood/actions/runs/52036096291/job/160893789810)
reports hosted runner acquisition failure and macOS arm64 capacity constraints.
No job log was produced. Exclude this infrastructure failure from the code changes.
R/.github/workflows/ci.yml:118–148 and R/scripts/parity.py:96–107 describe existing gates.

### Fixture inventory and notation

R/scripts/parity.py:40–41 pins the contract fixture root.
R/docs/oracle-corpus.sha256:75–83,277–286 enumerates all 19 paths below.
I verified the export against the checksum file and built the pinned Zig CLI.
Only the two named families supply adapter input.
Use the pinned site assets for host runs (R/docs/ORACLE.md:59–69).

- **Yes** means observed Blood behavior in an isolated core test at the PR head.
- **No** means missing or unverified end-to-end Blood coverage.
- **—** means no such artifact is prescribed for this row.
- **Spec** identifies a README or expected file, with coverage shown beside it.
- **Body** is in-memory Markdown or a body-relative diagnostic.
- **Host** covers command selection, paths, exit status, streams and publication.
- **IR** covers the full output directory, including the graph facet.
- **Scale** covers stdout and the optional output copy.

I ran five temporary assertions in a disposable export of `a09467c`.
They used the exact post-fence bytes and compared the two complete Textile
goldens plus line, column and message for the three invalid bodies.
`blood test` reported 224 passed including those five probes.
The tracked index test is shorter (B/textile.blood:508–517).
Commit durable coverage in slice 1 using the original files.
No probe files belong in the corpus.

### Cooklang matrix

| Pinned C path | Body | Host | IR | Scale | Required observation |
|---|---|---|---|---|---|
| README.md | — | — | — | — | Spec for the three trees and simultaneous facets |
| content/carbonara.cook | No | No | No | No | Sections, list, note, hard break, 7/3/2, reference and relation |
| content/index.cook | No | No | No | — | Method only, trunk, explicit null in 0.4 |
| content/sauces/pepper-oil.cook | No | No | No | — | Folded step, satellite, 2/1/1 |
| invalid/content/traversal.cook | No | No | — | — | ECOOKLANG at 6:16, no successful projection |
| mixed/content/index.cook | — | No | — | — | One tree-level ECOOKLANG with legacy.md |
| mixed/content/legacy.md | — | No | — | — | Offender under explicit Cook mode |
| expected/recipe-scale-carbonara-servings-4.json | — | No | — | No | Spec for target 4 with authored count |
| expected/recipe-scale-carbonara-x2.json | — | No | — | No | Spec for factor 2 without servings member |

B/cooklang.blood:20–78 contains data structures and a body echo.
B/recipe_scale.blood:40–82 has a classifier placeholder, constant target,
unreduced ratio, rejected factors and an unchanged amount.
B/graph.blood:178–233 still excludes adapter pages.
B/ir.blood:96–109,217–250 selects only base or semantic IR.
These are the reasons for the open cells, even where a type already exists.

### Textile matrix

| Pinned T path | Body | Host | IR | Scale | Required observation |
|---|---|---|---|---|---|
| README.md | — | — | — | — | Spec for accepted, rejected and mixed trees |
| content/index.textile | Yes | No | No | — | Full quote, phrases, entities and separated lists |
| content/guides/intro.textile | Yes | No | No | — | Derived nested ID and parent index |
| expected/adapted/index.md | Yes | — | — | — | Spec for complete index body including final LF |
| expected/adapted/guides/intro.md | Yes | — | — | — | Spec for heading, blank line and paragraph |
| invalid/content/attributes.textile | Yes | No | — | — | ETEXTILE 4:1, heading attributes |
| invalid/content/malformed.textile | Yes | No | — | — | ETEXTILE 4:3, unclosed modifier |
| invalid/content/table.textile | Yes | No | — | — | ETEXTILE 4:1, declaration precedes pipe rows |
| mixed/content/index.textile | — | No | — | — | One tree-level ETEXTILE with legacy.md |
| mixed/content/legacy.md | — | No | — | — | Offender under explicit Textile mode |

T/README.md:5–10 specifies the in-memory goldens.
C/README.md:5–14 provides no adapted Markdown files.
Use the live Zig seam for those bytes and the CLI for graph, HTML and diagnostics.
Do not create an `adapted/` directory in site output.
The valid trees produce the following observed paths under `dist/`.

| Input | Page HTML from the pinned build | Graph from the pinned IR run |
|---|---|---|
| C/content | `carbonara.html`, `index.html`, `sauces/pepper-oil.html` | 0.4.0, three nodes, three edges, one relation |
| T/content | `guides/intro.html`, `index.html` | 0.2.0, two nodes, one parent, no recipe key |

Compare every other generated file as well, including search and proof output.
The page list is a debugging aid (R/docs/REPLACEMENT.md:78–93).

### Terminal diagnostics

These are quiet IR stderr captures with each tree copied to `content/`.
Each command returned 1. Preserve the terminal LF.
See Z/pipeline.zig:1197–1254 and Z/scanner.zig:228–259.

**T/invalid/content**, selected with `--textile`

```text
error: ETEXTILE: attributes.textile:4:1: malformed heading or unsupported Textile heading attributes/CSS [Use only the bounded Textile compatibility subset]
error: ETEXTILE: malformed.textile:4:3: unclosed Textile phrase modifier [Use only the bounded Textile compatibility subset]
error: ETEXTILE: table.textile:4:1: Textile tables and table modifiers are unsupported [Use only the bounded Textile compatibility subset]
```

**C/invalid/content**, selected with `--cooklang`

```text
error: ECOOKLANG: traversal.cook:6:16: Cooklang recipe reference is not a valid page id: use `./` plus a content-root-relative path without traversal, whitespace, or `|`, `[`, `]`, `#`, `?`, `%` [Use only the bounded Cooklang subset]
```

**T/mixed/content**, selected with `--textile`

```text
error: ETEXTILE: content root mixes Markdown and Textile page extensions, or uses the wrong explicit input mode [Use Markdown-only input by default, or pass --textile for a .textile-only tree]
```

**C/mixed/content**, selected with `--cooklang`

```text
error: ECOOKLANG: content root mixes Cooklang and non-Cooklang page extensions, or uses the wrong explicit input mode [Use a .cook-only tree with --cooklang, or drop --cooklang for Markdown input]
```

The mixed pairs are indivisible tests. Both lose their meaning if filtered by suffix.
The three invalid Textile files also produced the same individual errors in isolation.
The Cooklang invalid file’s authored ID is `unterminated`.
Report its source path, as shown above (C/invalid/content/traversal.cook:1–6).

## 2. Cooklang seam

### Decision and boundary

Port the needed behavior from O/cooklang.zig and O/cooklang_scale.zig into Blood.
Keep Boris policy in B/cooklang.blood and B/recipe_scale.blood.
Z/cooklang_seam.zig:1–35,199–205 delegates syntax to Oliver and owns adaptation.
O/oliver.zig:42–51 exports the syntax and scaling modules separately.
This separation makes the two responsibilities independently testable.

**Production FFI surface is empty.**
No C ABI, native handles, callback allocator, retained Zig slices or shared library.
No shell command in an adapter. No Zig dependency on a packaged Blood site.
The oracle runs only in the external comparison harness.
Its interface is input bytes, argv, process status, streams and output files.
Use a test-only Zig seam invocation in a disposable export for Markdown inspection.
R/AGENTS.md:3–14 and R/docs/REPLACEMENT.md:63–87,104–112 motivate that choice.

Vendoring Oliver would keep the parser aligned at the cost of a second toolchain,
an ownership protocol for spans and warnings, and a new consumer dependency.
A direct port needs careful Unicode classification and checked wide arithmetic.
Make those two costs explicit in review and retain source references.
Check licensing before copying any implementation text (R/docs/ORACLE.md:41–50).
No additional Oliver test corpus enters this plan.

### File map and proposed interfaces

Names below are design signatures, with private helper types local to their module.
Keep B/package.blood:1–5 capability-free.
Keep the existing host effects at H/compiler_cli.blood:804–845.

| File | Responsibility | Existing anchor |
|---|---|---|
| B/identity.blood | Page kind, mode acceptance, suffix length, entity validation | 6–42,83–114 |
| B/frontmatter.blood | Count and authored servings, alias collision, u32 range | 80–81,315–330,494–509 |
| B/graph.blood | Discovery, page promotion, offsets, ordered diagnostics | 29–44,178–301,348–361 |
| B/cooklang_parse.blood (new) | Pure typed steps, spans, sections, notes, structural warnings | O/cooklang.zig:239–307,503–530,711–1103 |
| B/cooklang.blood | Safety checks, Markdown, flat ordered facet | 11–78 and Z/cooklang_seam.zig:445–857 |
| B/dependencies.blood | Resolve generated wikilinks on adapted page body | 532–562,661–682 |
| B/textile.blood | Keep accepted output and finish rejection precedence | 256–448,452–490 |
| B/ir.blood | Shared version choice, recipe writer, relation independence | 96–111,217–309,364–369 |
| B/recipe_scale.blood | Checked arithmetic and immutable view | 9–82 and Z/recipe_scale.zig:63–115 |
| B/recipe_scale_view.blood (new) | Ordered JSON bytes | Z/recipe_scale_view.zig:44–216 |
| H/compiler_cli.blood | Option validation, directory walk, compile dispatch, file and stdout | 24–65,804–845,1728–1784 |

```blood
pub fn accepts_kind(format: InputFormat, kind: PageKind) -> bool
pub fn strip_page_ext(path: str) -> str
pub fn compile_with_format(inputs: Vec<SourceInput>, format: InputFormat,
                           check_components: bool) -> Compiled

fn parse_cook_body(body: str) -> CookDocument
fn adapt_recipe(doc: CookDocument) -> CookOutcome
pub fn cooklang_to_markdown(body: str) -> CookOutcome
fn recipe_reference(name: str) -> Option<CookReference>
fn reference_id_safe(id: str) -> bool
fn cook_recipe_empty(recipe: CookRecipe) -> bool
fn append_cook_text(mut out: std.bytes.Bytes, text: str)
fn append_line_start_guard(mut out: std.bytes.Bytes, text: str) -> u64
```

Replace `CookOutcome.Ok(str)` with an owned success payload.
Keep the refusal arm body-relative (B/cooklang.blood:48–69).
Define the following records alongside B/cooklang.blood:20–46.

```blood
pub struct CookAdapted {
    pub markdown: str
    pub recipe: CookRecipe
    pub warnings: Vec<CookDiagnostic>
}

pub enum CookOutcome {
    Ok(CookAdapted)
    Err(CookDiagnostic)
}

pub struct RecipeServings {
    pub count: u32
    pub authored: str
}

struct CookReference {
    id: str
    display: str
}
```

Use a short-lived `CookDocument` retaining body bytes, line starts,
ordered blocks and warnings (O/cooklang.zig:239–307, O/source.zig:44–60).
For each part store start-inclusive, end-exclusive byte spans.
Retain distinct name, quantity, unit and preparation spans.
Keep normalized text apart from the span when comments or joins change length.
Promote owned strings into `CookRecipe` before dropping the parse buffers.
Z/cooklang_seam.zig:480–562,826–857 and Z/pipeline.zig:1216–1254 define lifetimes.

### Frontmatter and page promotion

1. Validate UTF-8 on the original page before parser dispatch.
2. Call `parse_frontmatter` once on the original text.
3. Compute `body_offset = text.len() - fm.body.len()` before adaptation.
4. Compute `body_line_base` from those original bytes.
5. Pass exactly `fm.body` to the selected adapter.
6. Give component scanning the adapted Markdown.
7. Put that same Markdown into `Page.body` for dependency and HTML work.
8. Retain the original source in `Compiled.sources` and its path on the page.

Trace B/graph.blood:73–90,246–300,348–361 against Z/pipeline.zig:1189–1258.
B/dependencies.blood:661–675 already reads `page.body`.
Audit host expansion and render passes at H/compiler_cli.blood:1008–1050,1124–1149.
Z/html_body.zig:206–220 re-adapts when rereading the source.
In Blood, reuse the adapted page whenever it is already available.
Never feed emitted Markdown back to the Cooklang parser.

**Servings** belongs to Boris frontmatter.
C/content/carbonara.cook:1–8 has count 2 and authored string `"2"`.
Keep both through page promotion. B/graph.blood:29–44 currently carries neither.
Use `Option<RecipeServings>` on `Page`. Absence stays absent through graph emission.
The default count of one is local to target scaling (Z/main.zig:451–459).

| Rule | Oracle | Blood action |
|---|---|---|
| Aliases `servings`, `serves`, `yield` | Z/page.zig:162–166 | Keep B/frontmatter.blood:328–330 |
| At most one across all aliases | Z/parser.zig:652–657 | Preserve B/frontmatter.blood:494–500 |
| At most 64 bytes | Z/page.zig:40, Z/parser.zig:657–659 | Retain B/frontmatter.blood:9,501–503 |
| Leading positive ASCII integer | Z/page.zig:168–178 | Bound B/frontmatter.blood:315–326 to u32 |
| Optional space/tab then units | Z/page.zig:174–177 | Preserve authored value, parse digit prefix only |
| Unknown keys including both legacy parent forms | Z/parser.zig:664–669 | EFRONTMATTER, only `parent` affects topology |

**Proposed `recipeFrontmatterStillPresent` guard.**
I found no symbol of this name in the pinned Boris, Oliver or PR sources.
Implement it as a test invariant at the adaptation call site.
Compare the supplied bytes and start offset against the parser’s original body slice.
Check that the consumed metadata range cannot be part of that slice.
For Carbonara, assert offset 138 and a separate servings record.
Check the rendered method against the capture below, including the initial blank body line’s effect.
Do not reject arbitrary body text containing `servings` or a fence.
Oliver’s default prepass can itself recognize a leading closed fence,
or warn on an unclosed one (O/cooklang.zig:253–263, O/frontmatter.zig:75–129).
Preserve that behavior independently of Boris metadata parsing.
No new user-facing error code or graph property follows from the guard.

### Parsing in source order

Follow O/cooklang.zig:239–307,342–379,393–475 for the first pass.

- Index physical lines with original byte positions (O/source.zig:87–131).
- Recognize closed block comments before deciding paragraph boundaries.
- Ignore blank and section boundaries inside a spanning comment.
- Flush a pending paragraph at a real blank line, section start or EOF.
- An initial equals byte opens a section and closes the previous section.
- Consume the leading equals run and horizontal space.
- Trim trailing horizontal space, optional trailing equals run, then space again.
- Keep both the whole header and trimmed name spans for diagnostics.
- Any number of marker bytes maps to the same section level.

O/cooklang.zig:503–530,602–626,711–769 defines paragraphs and joins.

- A paragraph beginning with `>` becomes one note.
- Strip each note line’s marker and at most one following space or tab.
- Join note lines with a single space. Preserve the note’s original extent.
- Build ordinary paragraphs as ordered steps.
- Apply a pending join only when another part emits content.
- Preserve an authored space immediately before a removed comment.
- A synthetic join may therefore leave two spaces in output.
- A pending forced break wins over an ordinary join.
- Drop a comment-only step with no emitted parts.

O/cooklang.zig:771–895 defines the line scanner.

- Handle the two-dash line comment and the longer dash-run exception.
- Resume after the first closing `-]` of an opaque block comment.
- Report an unclosed block comment as a warning while retaining literal text.
- Consume a pair of tildes as text so its second byte cannot start a timer.
- Attempt tokens only at ingredient, cookware and timer sigils.
- On a failed token match, advance without dropping the literal marker.
- A backslash followed solely by ASCII whitespace to line end forces a break.
- Preserve that part through the method writer.

### Token decisions

O/cooklang.zig:927–1017,1022–1103 is the authority for token recognition.

| Stage | Decision |
|---|---|
| Name search | Stop at an intervening sigil or the first candidate opening brace |
| Adjacency | The brace must touch the name. Check the previous Unicode scalar |
| Braced name | Keep internal spaces and punctuation. Retain trimmed name span |
| First scalar | Reject whitespace or punctuation except path-leading dot or slash |
| Anonymous token | Only a timer with an immediate brace may omit its name |
| Close | Search on the same physical line. Missing close warns and degrades |
| Nested brace | A second opener inside the quantity makes the token literal |
| Ingredient/timer | Split once at the first percent sign, trim each region |
| Cookware | Keep percent and following text in amount. Its unit is empty |
| Preparation | Capture only an immediate closed ingredient parenthesis group |
| Nested parenthesis | Leave the group literal and retain the ingredient |
| Missing parenthesis | Keep literal trailing text and warn |
| Single word | Stop at Unicode whitespace, P-category punctuation or any sigil |
| Empty single word | Leave the marker literal |
| Reference candidate | Braced path starts with `./`, `../` or `/` |

Use equivalent Unicode predicates for name termination.
Keep ASCII-only checks confined to the reference whitelist and numeric grammar.
Review the predicate implementation against O/cooklang.zig:953–979,1063–1095.
A port limited to ASCII can pass both valid trees and still diverge.
There is no additional Unicode fixture in C/README.md:5–14.

### Reference resolution

Z/cooklang_seam.zig:376–383,403–411,480–523 defines two failure paths.

1. Start only from Oliver’s `is_recipe_reference` marker.
2. Require an exact `./` prefix. Remove those two bytes once.
3. Remove one terminal `.cook` if present. Preserve case and inner dots.
4. Require a nonempty ID and nonempty final slash-separated display segment.
5. On failure use the message at Z/cooklang_seam.zig:493.
6. Run B/identity.blood:19–39 `validate_entity_id` on the entire stripped ID.
7. Independently allow only ASCII letters, digits, slash, underscore, hyphen and dot.
8. On either gate’s failure use Z/cooklang_seam.zig:502.
9. Anchor both errors at the token marker, before stripping.
10. Store the basename as `name` and the complete ID as `recipe_ref`.

The gates serve different consumers.
The 255-byte ID and segment rules guard graph identity (B/identity.blood:4–39).
The stricter alphabet protects raw wikilink syntax (Z/cooklang_seam.zig:403–411).
Do not normalize traversal, resolve relative to the containing directory,
decode percent escapes, or escape invalid IDs into apparently valid links.

C/content/carbonara.cook:26 resolves to `sauces/pepper-oil`.
Emit `[[sauces/pepper-oil]]` once in Ingredients.
Emit escaped `pepper\-oil` in Method.
Let B/dependencies.blood:532–562,661–675 resolve the generated link.
Do not push a duplicate edge in the adapter.
C/invalid/content/traversal.cook:6 fails step 2, before graph lookup.

### Refusals and warnings

Check names before shortening reference displays.
Limit counts per page across every section.
Reject on the first excess insertion and discard all partial output.
See Z/cooklang_seam.zig:39–55,445–475,548–561,587–651,705–745,762–770.

| Condition | Anchor | Exact message |
|---|---|---|
| Ingredient count >512 | offending token | too many ingredients in one recipe |
| Cookware count >128 | offending token | too many cookware items in one recipe |
| Timer count >128 | offending token | too many timers in one recipe |
| Token name >256 bytes | token start | Cooklang token name is too long |
| Section name >256 bytes | name start | Cooklang token name is too long |
| Empty section | header start | Cooklang section needs a name between its `=` markers |
| Timer has neither name nor amount | token start | Cooklang timer needs a name or a `{duration}` |
| Forbidden C0 byte | field span start plus byte index | control characters are unsupported in Cooklang bodies |

The timer test examines amount, so a unit alone cannot save an anonymous timer.
Reject bytes below 0x20 except tab, LF and CR.
Apply to step text, names, quantities, ingredient/timer units, preparation,
notes and section names at the points where the seam consumes them.
Do not pre-scan removed comments for a different first failure.
Z/cooklang_seam.zig:461–475,587–641,674–687,707–716 gives the scan order.

Translate positions once using `fileLine = body_line_base + localLine - 1`.
Preserve the one-based byte column and source-relative path.
On refusal, keep metadata, substitute an empty body and block publication.
On successful degradation, retain warnings in encounter order with
`code: message` text, ECOOKLANG severity warning and the exact remediation
`Fix or remove the malformed Cooklang syntax`.
See Z/cooklang_seam.zig:831–838 and Z/pipeline.zig:1197–1254.

Keep warnings distinct from the current error-only diagnostic vector.
B/graph.blood:348–356 and H/compiler_cli.blood:854,1417,1784 gate on emptiness.
A separate warning list avoids suppressing dependency resolution on success.
Route it through the command’s existing quiet and reporting policy.

### Markdown escape policy

The pinned switch has 21 unconditional input bytes. I found no 35-entry table.
Z/cooklang_seam.zig:249–261 has four entity cases and 17 backslash cases.
Colon handling and line-start checks are stateful (lines 277–327).
Use this byte inventory for review. Hex codes describe the input byte.

| Hex | Input | Output |
|---|---|---|
| 26 | ampersand | `&amp;` |
| 3C | less-than | `&lt;` |
| 3E | greater-than | `&gt;` |
| 22 | double quote | `&quot;` |
| 5C | backslash | `\\` |
| 60 | grave accent | backslash followed by byte 60 hex |
| 2A | asterisk | `\*` |
| 5F | underscore | `\_` |
| 7B | opening brace | `\{` |
| 7D | closing brace | `\}` |
| 5B | opening bracket | `\[` |
| 5D | closing bracket | `\]` |
| 23 | hash | `\#` |
| 2B | plus | `\+` |
| 2D | hyphen | `\-` |
| 21 | exclamation | `\!` |
| 7C | vertical bar | backslash followed by byte 7C hex |
| 7E | tilde | `\~` |
| 5E | caret | `\^` |
| 3D | equals | `\=` |
| 24 | dollar | `\$` |

For all remaining bytes, apply the contextual checks below and otherwise copy.
Run the writer once over authored fields. Generated markers use literal writes.
This prevents braces, brackets and heading syntax from creating new structure.
Keep the JSON writer separate so these Markdown escapes never enter IR.
See Z/cooklang_seam.zig:249–295,775–819 and Z/ir_emit.zig:152–218.

**Colon handling**, Z/cooklang_seam.zig:277–295,313–327

- A colon is live if the next byte of this input slice is a colon,
  or if the last byte already emitted is a literal colon.
- Emit `&#58;` for a live colon. The output now ends in a semicolon.
- Preserve an ordinary interior colon, including Carbonara’s final note.
- Encode a line-initial colon and consume exactly that one input byte.
- Do not replace all colons and do not perform a global double-colon substitution.

**Line starts**, Z/cooklang_seam.zig:313–352,587–599,648–651,681–690

- On a leading ASCII digit run followed by period or right parenthesis,
  copy the digits and insert a backslash before the punctuation.
- Consume both the run and punctuation. Escape the remaining slice normally.
- Apply to the first text part when its part index is zero and to note text.
- Do not reset the first-part condition after every forced break.
- Split embedded LF in step text and join the segments with a space.
- Trim space, tab and CR at internal boundaries. Remove one final CR.
- Preserve the spaces between tokens. They carry authored word separation.

### Rendering order

Build Method in scratch storage while collecting the flat lists.
Assemble final sections only after validation succeeds.
Z/cooklang_seam.zig:356–362,579–730,747–821 gives this order.

| Output region | Emission |
|---|---|
| Ingredients | Only for a nonempty list, heading then a blank line |
| Ordinary ingredient | Dash-space and escaped name |
| Referenced ingredient | Dash-space and one validated raw wikilink |
| Quantity suffix | Space, em dash, space, amount and unit when present |
| Preparation | Space, open parenthesis, escaped text, close parenthesis |
| Cookware | Same list shape without references or preparation |
| Method | Only when method bytes exist |
| Section | Three hashes, space, escaped title, two LFs, reset counter |
| Step | Increment first, decimal number, period, space, parts, two LFs |
| Ingredient or cookware in step | Escaped display name only |
| Timer in step | Quantity when present, otherwise name |
| Forced break | One backslash byte followed by LF |
| Note | Greater-than and space, guarded escaped text and two LFs |

Separate amount and unit by one space only when both are nonempty.
Terminate each bullet with LF and each list with one further LF.
Never synthesize an empty ingredients section for C/content/index.cook.
Do not add a Timers section (Z/cooklang_seam.zig:775–821).

### Captured seam output for review

I called Z/cooklang_seam.zig:199–205 from a temporary Zig driver
against O/oliver.zig:42 on each pinned body after the closing fence.
The following blocks show the returned bytes, including trailing blank lines.
Regenerate them from the pin in tests. These excerpts are explanatory only.
The two spaces before `reserving` and the escaped display hyphen are intentional
(C/content/carbonara.cook:22–26, O/cooklang.zig:602–626, Z/cooklang_seam.zig:601–616).

**C/content/carbonara.cook**

```markdown
## Ingredients

- spaghetti — 400 g
- eggs — 3
- pecorino — 60 g
- black pepper
- guanciale — 150 g (cut into strips)
- pasta water — 1 cup
- [[sauces/pepper-oil]] — 1 tbsp

## Cookware

- large pot
- bowl
- frying pan

## Method

### Preparation

1. Bring a large pot of salted water to the boil and add spaghetti.

2. Beat eggs with pecorino and black pepper in a bowl.

### Cooking

1. Fry guanciale in a frying pan for 5 minutes.

2. Cook the pasta for 9 minutes, then drain it,  reserving pasta water.

3. Combine everything off the heat so the egg thickens without scrambling.\
Serve immediately with pepper\-oil.

> Off the heat is the whole trick: carbonara is emulsified, never cooked.

```

**C/content/index.cook**

```markdown
## Method

1. Pick a recipe from the collection.

```

**C/content/sauces/pepper-oil.cook**

```markdown
## Ingredients

- olive oil — 100 ml
- black peppercorns — 2 tbsp

## Cookware

- small pan

## Method

1. Warm olive oil with black peppercorns in a small pan for 10 minutes, then strain.

```

## 3. IR 0.4.0 and relation coexistence

### Representations and selection

Extend B/graph.blood:29–44 with `recipe: CookRecipe` and
`servings: Option<RecipeServings>`. Use `empty_recipe()` for all empty pages.
The wire representation is nullable. Keep one internal empty value.
Z/cooklang_seam.zig:115–117 tests all three list lengths.
Z/ir_emit.zig:16–39,292–303 distinguishes omission, null and object.

Proposed helpers in B/ir.blood:96–111,217–250

```blood
fn has_recipes(pages: Vec<Page>) -> bool
fn schema_version(pages: Vec<Page>) -> str
fn compiler_id(pages: Vec<Page>) -> str
fn w_cook_quantity(mut b: std.bytes.Bytes, q: CookQuantity)
fn w_recipe(mut b: std.bytes.Bytes, recipe: CookRecipe, level: u64)
```

Compute `has_recipes` once per graph serialization.
Select the highest active facet before writing any header.
Use a separate boolean for `has_semantic_relations`.
See D/cooklang-compatibility.md:395–409 and Z/pipeline.zig:36–37.

| Any nonempty recipe | Any relations | Version | Compiler suffix | Node recipe | Root relations |
|---|---|---|---|---|---|
| No | No | 0.2.0 | none | omitted | omitted |
| No | Yes | 0.3.0 | `+semantic-relations` | omitted | present |
| Yes | No | 0.4.0 | `+cooklang` | required | omitted |
| Yes | Yes | 0.4.0 | `+cooklang` | required | present |

Append the suffix to `boris/2026.12.3`.
Neither the file extension nor the flag alone selects the new version.
The third row follows the source rule. C/content exercises the fourth row.
T/content exercises the first. Do not manufacture a relation-free Cooklang tree.

### Artifact writers

Compare all four files from the same `--out ir` invocation.
Observed C/content output and Z/ir_emit.zig:16–39,59–76,224–240,620–630
give the following checks against B/ir.blood:103–116,217–250,309–321,364–369.

| File | Header and payload rule |
|---|---|
| `manifest.json` | 0.4.0 and Cooklang compiler, original source paths, ordinary page summary |
| `graph.json` | 0.4.0, frozen, nodes, edges, reverseIndex, nav, then optional relations |
| `build-report.json` | 0.4.0 and Cooklang compiler, pageCount 3 and errorCount 0 on success |
| `completion.json` | Numeric `schema_version` stays 1, `compiler_id` gets Cooklang suffix |

The graph node closes after `bodyOffset` in older versions.
In 0.4 append comma, newline and `recipe` immediately after that offset.
Keep source bytes, metadata and the adapted document out of the recipe object.
D/schemas/ir-graph-0.4.0.schema.json:83–96,154–165 requires the key even for null.
Use B/ir.blood:8–63 for quoted strings, numbers and null.
Keep the explicit indentation and compact per-item records of Z/ir_emit.zig:152–219.

### Wire field map

D/schemas/ir-graph-0.4.0.schema.json:260–373 and Z/ir_emit.zig:152–219
define the structure. Enforce count and byte limits before writing (section 2).

| Path under `nodes[].recipe` | Wire value |
|---|---|
| `ingredients` | Ordered array, up to 512 occurrences |
| `ingredients[].name` | Display string, final path segment for a recipe |
| `ingredients[].quantity.amount` | String, empty when omitted |
| `ingredients[].quantity.unit` | String, empty when omitted |
| `ingredients[].preparation` | String, empty when omitted |
| `ingredients[].recipeRef` | Complete validated ID or JSON null |
| `cookware` | Ordered array, up to 128 occurrences |
| `cookware[].name` | Authored name |
| `cookware[].quantity.amount` | String including any authored percent segment |
| `cookware[].quantity.unit` | Empty string |
| `timers` | Ordered array, up to 128 occurrences |
| `timers[].name` | Empty string for an anonymous timer |
| `timers[].quantity.amount` | Authored duration string |
| `timers[].quantity.unit` | Authored unit string |

Keep all three arrays on a nonempty recipe, including empty arrays.
Emit every occurrence without merging, sorting by name or converting units.
Keep `class`, `scaled`, `scaling`, `servings` and factors in the separate view.
A missing reference uses JSON null even though B/cooklang.blood:25–30 uses `str`.
The empty string sentinel is safe after Z/cooklang_seam.zig:376–383 rejects empty IDs.

### Expected graph walk

These are direct observations from C/content and T/content under `--out ir`.
Use Z/ir_schema_conformance_test.zig:238–259 as the conformance procedure.
It runs the Cooklang tree through the pipeline and checks the emitted graph.
A shape-only test cannot establish byte identity (R/docs/REPLACEMENT.md:82–87).

| Input | Index | ID | Original bodyOffset | Parent index | Recipe |
|---|---|---|---|---|---|
| C/content/carbonara.cook | 0 | carbonara | 138 | 1 | 7 ingredients, 3 cookware, 2 timers |
| C/content/index.cook | 1 | index | 33 | null | null |
| C/content/sauces/pepper-oil.cook | 2 | sauces/pepper-oil | 62 | 1 | 2 ingredients, 1 cookware, 1 timer |
| T/content/guides/intro.textile | 0 | guides/intro | 74 | 1 | omitted |
| T/content/index.textile | 1 | index | 87 | null | omitted |

For C/content/sauces/pepper-oil.cook:7–8, expect olive oil `100` / `ml`,
black peppercorns `2` / `tbsp`, small pan with empty amount and unit,
and the anonymous timer `10` / `minutes`.
For Carbonara the complete ordered amounts appear in section 4 below.

| C/content edge index | From | To | Kind |
|---|---|---|---|
| 0 | carbonara | index | parent |
| 1 | carbonara | sauces/pepper-oil | reference |
| 2 | sauces/pepper-oil | index | parent |

The reverse index for `index` contains `[0, 2]`.
The reverse index for `sauces/pepper-oil` contains `[1]`.
Navigation siblings are `[2]` for Carbonara and `[0]` for pepper oil.
The trunk’s children are `[0, 2]`.
C/content/carbonara.cook:4,6,26 supplies three different graph facts.

The `pairs_with` edge-shaped record goes only in the separate relations array.
Its endpoints match dependency 1 but its kind belongs to the author.
D/schemas/ir-graph-0.4.0.schema.json:30–56,167–191,375–396 separates the definitions.
Do not index the semantic record as a fourth edge or count it twice in backlinks.
Keep B/ir.blood:202–215,296–307 independent of the version branch.
Check both arrays in one document before accepting the schema test.

## 4. Recipe scaling

### Pure API and ownership

Keep B/recipe_scale.blood:9–38 for class names, factor fields and scaled text.
Replace the placeholder bodies at lines 40–82.
Use the public string path of Z/recipe_scale.zig:1–8,35–43,63–115.
Oliver’s whole-recipe copy API at O/cooklang_scale.zig:171–230 is unnecessary.
A view consumes one immutable compiled page and returns complete JSON bytes.

```blood
pub fn classify(amount: str) -> QuantityClass
pub fn parse_factor(text: str) -> Result<Factor, ScaleErrorKind>
pub fn parse_servings_target(text: str) -> Result<u32, ScaleErrorKind>
pub fn factor_from_servings(current: u32, target: u32) -> Result<Factor, ScaleErrorKind>
pub fn scale_amount(amount: str, factor: Factor) -> Result<ScaledAmount, ScaleErrorKind>
pub fn scale_timer_amount(amount: str) -> ScaledAmount
fn rational_of(trimmed: str) -> Option<Rational>
fn multiply_checked(a: Rational, b: Rational) -> Option<Rational>
fn format_rational(value: Rational, family: AmountFamily) -> Option<str>
pub fn recipe_scale_json(page: Page, factor: Factor,
                         servings: Option<ServingsScale>,
                         vcs_revision: str) -> Result<str, ScaleErrorKind>
```

Use `ServingsScale` with current and target u32 plus nullable authored text.
Use `Factor` with unsigned 64-bit fields as in Z/recipe_scale.zig:35–43.
Use exact unsigned 128-bit semantics for internal `Rational`.
Verify the pinned compiler’s available operations during slice 3.
If it lacks native checked u128, use a private two-u64 representation.
Require checked multiply, addition, comparison, divmod, gcd and decimal output.
Do not lower the acceptance bound to u64 or add a package.
The width is observable at O/cooklang_scale.zig:127–154,390–414.

### Classification, in precedence order

O/cooklang.zig:1133–1139,1156–1218,1269–1275 defines the lexical rules.
Here `H` means only ASCII space or tab.
`N` means `0` or a nonzero ASCII digit followed by ASCII digits, fitting u64.
`D` means an N greater than zero. `digits` means a nonempty ASCII digit run.
Trim H at both ends for recognition. Retain the original bytes separately.

| Trimmed form | Class | Additional condition |
|---|---|---|
| Empty | empty | Includes all-H input |
| Starts with equals | fixed | Even when the suffix is numeric |
| N | scalable | Zero is valid as an amount |
| N H* / H* D | scalable | One slash, improper plain fraction allowed |
| A H+ N H* / H* D | scalable | A is canonical N, numerator strictly less than D |
| N . digits | scalable | Exactly one dot, fractional leading zeros allowed |
| Range | fixed | No interval arithmetic |
| Words or unit-bearing prose | fixed | Unit splitting already happened in the parser |
| Leading-zero whole component | fixed | Includes noncanonical fraction components |
| Denominator zero | fixed | Invalid as a factor |
| Improper mixed number | fixed | Distinct from an improper plain fraction |
| Signs, exponent, grouping, decimal comma | fixed | No locale-sensitive parsing |
| Anything else | fixed | Preserve every original byte |

The fractional digit run is checked lexically here.
Its width and numeric conversion are checked later.
A scalable amount can therefore be unrepresentable.
Do not convert that classification to fixed on arithmetic failure.
See O/cooklang.zig:1196–1199 and O/cooklang_scale.zig:282–300,390–408.

### Exact conversion and factor normalization

Use O/cooklang_scale.zig:104–114,149–162,390–443.
Trim only H for a factor. Try these conversions in order.

1. Canonical unsigned integer becomes `N/1`.
2. Decimal with k fractional digits uses `p = 10^k`.
3. Require canonical u64 integer part, decimal digits and a u64 fractional value.
4. Reject k greater than 38 before computing p.
5. Check `integer * p` and then addition of the fractional value in u128.
6. Reduce the resulting numerator over p.
7. For spaced mixed input, require `N < D` and positive denominator.
8. Compute `A * D` then add N, checking both operations in u64.
9. Reduce the resulting improper fraction over D.
10. Otherwise split a plain fraction and trim H around the slash.
11. Parse canonical u64 components and reject denominator zero.
12. Reduce before applying any public factor cap.

Euclid’s algorithm repeatedly replaces `(a,b)` with `(b,a mod b)` until b is zero.
Divide both components by the resulting gcd.
Canonical zero has denominator one. It is valid for amounts only.
Text factors require a positive numerator and both reduced components ≤4,294,967,295.
Thus the CLI accepts decimal factors too, subject to the same checks.
O/cooklang_scale.zig:104–114,122–134 distinguishes parsed and directly built factors.
Reject zero in either field of a directly constructed factor before classification.

**Target servings**, Z/recipe_scale.zig:68–81 and Z/main.zig:451–459

- Parse the entire argument as positive u32 without trimming or units.
- Require a first digit in 1 through 9 and only ASCII digits thereafter.
- Read the compiled count when present. Otherwise use one and authored null.
- Reject zero current or target in the helper.
- Reduce `target/current`. Keep the unreduced counts for the servings object.
- Carbonara yields `4/2 → 2/1`. Direct factor 2 yields the same ratio.

### Multiplication, overflow and formatting

O/cooklang_scale.zig:137–154,282–314,326–375 is the exact operation order.

1. Preserve `original` for every branch.
2. For empty or fixed amounts return that string unchanged as `scaled`.
3. Convert the trimmed scalable form. On failure copy original with class scalable.
4. Use reduced operands and a positive factor.
5. Test numerator against `max_u128 / factor.num`.
6. Test denominator against `max_u128 / factor.den`.
7. On either overflow copy original, preserving class.
8. Multiply numerator and denominator separately, then reduce.
9. Avoid cross-cancellation before these checks. It changes which inputs overflow.
10. Select the formatting family from the trimmed amount, independently of factor.
11. Denominator one emits an unsigned integer in every family.
12. Nonwhole integer, plain fraction and mixed sources emit reduced `num/den`.
13. For a decimal source, count factors of two and five in the reduced denominator.
14. Any residual factor other than one selects reduced fraction output.
15. Set `k = max(twos, fives)`. Above 12 digits use a reduced fraction.
16. Compute `scale = 10^k / den` and check `num * scale` in u128.
17. If that formatting multiplication overflows, fall back to reduced fraction.
18. Otherwise divide by `10^k` for the whole part and remainder.
19. Pad remainder to k digits, strip trailing zeros, omit an empty decimal tail.
20. Match the 96-byte formatting bound. Failed final formatting copies original.

These paths use neither binary floats nor locale-dependent decimal formatting.
The public prose mentions content failure for overflowing amounts
(D/cooklang-compatibility.md:348–369).
The actual string operation copies through on representability failures.
Keep the outer error mapping for an explicitly returned `AmountOverflow`
(Z/recipe_scale_view.zig:199–216, Z/main.zig:463–476).
Do not manufacture it for Oliver’s successful copy-through result.
Document the distinction in the slice review.

### Timers and expected rows

Z/recipe_scale.zig:108–113 classifies each timer and copies its original bytes.
Z/recipe_scale_view.zig:147–195,199–207 adds `"scaling": "locked"`.
No factor reaches the timer helper.
Ingredients and cookware both use `scale_amount`.
Retain names, order, preparations, units and references without aggregation.

Both C/expected/recipe-scale-carbonara-x2.json:7–26 and
C/expected/recipe-scale-carbonara-servings-4.json:8–27 prescribe these values.
Here `""` denotes an empty JSON string. All amount values are strings.

| Row | Original | Unit | Class | Scaled | Extra assertion |
|---|---|---|---|---|---|
| spaghetti | 400 | g | scalable | 800 | null ref |
| eggs | 3 | `""` | scalable | 6 | null ref |
| pecorino | 60 | g | scalable | 120 | null ref |
| black pepper | `""` | `""` | empty | `""` | null ref |
| guanciale | 150 | g | scalable | 300 | preparation `cut into strips` |
| pasta water | 1 | cup | scalable | 2 | null ref |
| pepper-oil | 1 | tbsp | scalable | 2 | ref `sauces/pepper-oil` |
| large pot | `""` | `""` | empty | `""` | cookware |
| bowl | `""` | `""` | empty | `""` | cookware |
| frying pan | `""` | `""` | empty | `""` | cookware |
| unnamed timer | 5 | minutes | scalable | 5 | empty name, locked |
| pasta | 9 | minutes | scalable | 9 | locked |

### Envelope difference

The clean export’s stdout matched each committed file with `cmp`.
The only added line when moving from x2 to servings-4 follows `factor`.
C/expected/recipe-scale-carbonara-{x2,servings-4}.json:1–8 and
Z/recipe_scale_view.zig:60–114 prescribe the ordering.

```diff
   "factor": { "num": 2, "den": 1 },
+  "servings": { "current": 2, "target": 4, "authored": "2" },
   "page": "carbonara",
```

Emit `format` = `boris-recipe-scale`, then `schemaVersion` = `0.2.0`,
then `compiler` = `boris/2026.12.3+cooklang`, then `vcsRevision`.
Use the build’s opaque provenance, empty for the clean fixture build.
Never read the site’s Git repository or strip provenance during comparison.
Write `factor` with numeric `num` followed by numeric `den`.
Omit the entire servings key for factor mode.
Then write page, ingredients, cookware, timers and a final LF.
See D/cooklang-compatibility.md:376–393 and Z/recipe_scale_view.zig:13–24,60–113.

The goldens establish integer doubling, empty fields and timer locks.
Neither exercises fractional inputs, overflow, ranges or a locale change.
Review those branches against the pinned functions above.
Do not claim fuzz coverage or add a generated quantity corpus.

## 5. CLI, host and remaining Textile work

### Route the flags before walking

H/compiler_cli.blood:24–65,82–169 currently routes compiler and Bloodmark arguments.
Add explicit adapter switches and `recipe-scale` to the compiler entry predicate.
Preserve the independent Bloodmark inspect, syntax and build paths.
Carry `InputFormat` through every ordinary configuration constructor.
Reuse B/identity.blood:86–114. The internal variant is `.Cook`.
The CLI token is `--cooklang` (Z/cli.zig:853–857,869,911–912).

Track sightings independently so the last flag cannot silently win.
Reject both modes before command-specific option building (Z/cli.zig:513–521).
Observed usage failure on C/content with both flags, exit 2

```text
error: --textile conflicts with --cooklang (try --help)
usage: boris <command> [options] (run boris --help for the full option list)
```

Retain ordinary duplicate-option handling (Z/cli.zig:1023–1024,1334–1360).
Ensure both separated and equals forms work for value flags.
Do not let profile defaults override an explicit adapter selection.
See Z/cli.zig:1987–1990,2003–2023 and H/compiler_cli.blood:1700–1729.

### Whole-tree selection and output paths

Keep H/compiler_cli.blood:804–834 walking the full tree and rejecting symlinks.
Move mode acceptance into B/graph.blood:178–237 before adapter execution.
Preserve the ordinary Markdown wrappers at B/graph.blood:168–178.
Thread explicit mode through H/compiler_cli.blood:1399–1406,1747–1762.

| Selected mode | Accepted page suffixes | Foreign evidence |
|---|---|---|
| Default Markdown | `.md` and `.mdx` | T/content or C/content without its flag |
| Textile | `.textile` | T/mixed/content, or Cooklang tree |
| Cooklang | `.cook` | C/mixed/content, or Textile tree |

Use Z/identity.zig:44–52,77–97 and Z/scanner.zig:185–259.
Skip the root `includes/` library and directories ending in `.assets`.
Collect all recognized families before choosing the offender.
Prefer Cooklang, then Textile, then MDX, then Markdown, skipping accepted kinds.
B/graph.blood:183–194 currently records the first foreign path encountered.
The priority rule must be independent of sorted path order.

- A foreign Cooklang page selects ECOOKLANG and the `Pass --cooklang` hint.
- A foreign Textile page selects ETEXTILE and the `Pass --textile` hint.
- An ordinary Markdown offender under explicit Cook mode selects the Cook fallback.
- An ordinary Markdown offender under Textile selects the Markdown/Textile fallback.
- The last two strings are captured in section 1.
- Emit one root error without a synthetic page location.
- Keep this failure distinct from a body refusal after metadata parsing.

Z/identity.zig:85–97,158–181,263–280 governs suffix handling.
B/graph.blood:99–110 recognizes more kinds than it strips.
Replace both that stripping helper and H/compiler_cli.blood:1174–1178
with one shared function used for path-derived IDs and source ordering.
Remove exactly one terminal suffix using lengths 8, 5, 4 or 3 bytes for
`.textile`, `.cook`, `.mdx` or `.md` respectively.
Validate the result, retaining the original extension in `sourcePath`.
Validate authored IDs independently without silently correcting a bad ID.

Keep B/identity.blood:41–43 `html_output_path(page_id)` as ID plus `.html`.
The stripping belongs upstream of that function.
H/html_layout.blood:135 and H/html_slots.blood:80 already pass IDs.
H/compiler_cli.blood:1035 sorts page source paths separately.
T/content/guides/intro.textile has no explicit ID and exposes missed stripping.
C/content/sauces/pepper-oil.cook proves nested paths remain intact.

### Failure artifacts

Z/pipeline.zig:830–858,1099–1107,1197–1254 and H/compiler_cli.blood:853–879,1784–1797
distinguish failed IR publication from a read-only command.
For the following quiet `--out ir` runs I observed only `ir/build-report.json`.
Each report has `ok: false`, base schema 0.2.0 and the base compiler ID.
The IR dash in the matrix means no graph. The report comparisons are still open.

| Fixture tree | pageCount | errorCount | Required comparison |
|---|---|---|---|
| T/invalid/content | 3 | 3 | Sorted full diagnostics and stderr |
| Each individual T/invalid/content file | 1 | 1 | Same individual message and coordinates |
| C/invalid/content | 1 | 1 | Traversal refusal, metadata retained |
| T/mixed/content | 0 | 1 | Root error before parsing |
| C/mixed/content | 0 | 1 | Root error before parsing |

Check stale graph-dependent files after a previously successful IR run.
Keep validate read-only and the prior HTML publication intact on failure.
R/docs/REPLACEMENT.md:78–87,104–106 requires snapshots including prior output.

### Recipe-scale option ownership

Proposed host entry at H/compiler_cli.blood:1725–1762

```blood
fn run_recipe_scale(config: CliConfig, request: ScaleRequest) -> u8
    needs { std.sys.Fs, std.sys.Stdio } fails { std.sys.IoError }
```

Model the request as page ID, either validated factor or target count,
and an optional file path. Keep shared input root, mode and quiet in config.
Require exactly one selector and an ID before discovery.
Z/cli.zig:1328–1362,2206–2235 owns the option checks.

| Invocation property | Required result |
|---|---|
| Missing ID or both selectors absent | Usage, exit 2 |
| Both selectors present | Conflicting options, exit 2 |
| Invalid factor or target | Invalid value for recipe-scale, exit 2 |
| Repeated scale output option | Duplicate option for recipe-scale, exit 2 |
| Projection, HTML, jobs, watch, timings, profile or report selector | Conflict, exit 2 |
| Recognized tree under wrong mode | Family diagnostic, exit 1 |
| Missing page after successful compile | `error: recipe page not found: <id>`, exit 1 |
| View file write fails | File error, exit 3, no successful stdout |
| Success without output path | Exactly one envelope on stdout, exit 0 |
| Success with output path | Same bytes in file and stdout, exit 0 |

See Z/main.zig:186–189,426–495 for execution and exit mapping.
Use the normal quiet compilation without entering HTML or IR publication.
Find a page by exact ID. Do not require a nonempty recipe to find it.
The C/content/index.cook scale run returned three empty arrays.
Z/recipe_scale_view.zig:25–42 simply looks up the page and passes its recipe.

**Resolve `--out` by command first.**
Ordinary build owns an IR directory. Graph has its own render file.
Recipe-scale consumes its own optional file before generic output parsing.
The recipe file must never set the IR selection bit.
`--no-rag` still conflicts with scaling (Z/cli.zig:1334–1366,2214–2235).
Render once, write the optional file first, then write and flush stdout.
Do not redirect or suppress stdout when that file is supplied.
I compared file and stdout bytes on C/content with `--factor 2 --out view.json`.

**Path collisions require an explicit compatibility note.**
Z/main.zig:479–485 writes the supplied file directly.
I found no source-alias rejection in that handler or Z/cli.zig:2206–2235.
D/cooklang-compatibility.md:326–331 and R/docs/MILESTONES.md:54 require unchanged inputs.
For Blood, reject a destination resolving to an input before opening it for write.
Check existing file identity as well as normalized paths and symlink aliases.
Treat this as proposed protection and record any divergence separately.
Do not attribute a collision message or exit code to Zig without evidence.
Use a distinct temporary view path for all byte comparisons.
Never direct an oracle write at a canonical fixture or working source.

### Textile audit

The valid list sequence in T/content/index.textile includes an intervening paragraph.
It verifies a reset. Neither invalid tree contains adjacent opposite list blocks
or isolated bare markers (T/README.md:5–10, T/invalid/content/*).
The following comparison is by source for those branches.

| State or input | Zig anchor | Blood anchor | Finding |
|---|---|---|---|
| Blank line between blocks | Z/textile.zig:579–612 | B/textile.blood:268–275 | Retains previous list kind |
| UL after OL | Z/textile.zig:612–630 | B/textile.blood:379–396 | Same rejection at block line, column 1 |
| OL after UL | Z/textile.zig:612–630 | B/textile.blood:401–420 | Same rejection at block line, column 1 |
| Non-list block | Z/textile.zig:630–642 | B/textile.blood:321–323,345,374,444 | Clears adjacency state |
| Bare `p.`, `bq.`, `*` or `#` | Z/textile.zig:566–575 | B/textile.blood:425–431 | Same empty-content message at column 1 |
| Invalid continuation of a list | Z/textile.zig:503–514 | B/textile.blood:385,408 | Missing specific unsupported-block lookup |
| Heading signature | Z/textile.zig:376–386 | B/textile.blood:154–160,452–460 | Different punctuation set and dot handling |
| Table declaration | Z/textile.zig:396–404,424–427 | B/textile.blood:471–476,483–485 | Matches the declaration before row handling |

Keep the exact opposite-list message from Z/textile.zig:625

```text
adjacent unordered and ordered Textile list blocks require an intervening paragraph
```

Keep the bare-block message from Z/textile.zig:572

```text
Textile block content must not be empty
```

Fix the two source discrepancies without changing successful bytes.

1. Call `unsupported_block_message` on a nonmatching continuation first.
   Fall back to `Textile list blocks require one flat item on every line`.
   Preserve the current physical line and column 1 in either case.
2. After valid heading dispatch, match `h` and one digit followed by EOF
   or a byte from `.({[<>=`. The dot alone qualifies at that position.
   Remove extra closing punctuation from B/textile.blood:458.
   Keep the existing attributes fixture refusal exactly as captured.

Also make the blank predicate explicit for ASCII space and tab
(Z/textile.zig:51–53, B/textile.blood:22).
Remove the unreachable nested-marker check and empty comparison at
B/textile.blood:288–301. Nested markers are already handled at lines 485–487.
Replace the unconditional `|| true` wrapper at lines 316–320 with the physical
line’s newline check. Retain B/textile.blood:448’s explicit UTF-8 failure.

## 6. Three incremental PR slices

### Common gate for every slice

Run from the Blood workspace on macOS and Linux, with absolute binary and corpus paths.
Use the locked dependencies and CI sequence at R/scripts/ci.sh:7–20,
R/.github/workflows/ci.yml:46–49,118–148 and R/docs/REPLACEMENT.md:95–99.

```sh
set -eu
BLOOD_NO_VERDICT_CACHE=1 blood test
blood check
blood lint
blood build boris.main -o "$RUNNER_TEMP/boris-blood"
git diff --exit-code -- workspace.blood package.lock docs/oracle-corpus.sha256 scripts/parity.py
python3 scripts/parity.py --self-test --oracle "$ORACLE" --corpus "$CORPUS"
python3 scripts/parity.py --skip-cases spike-validate --oracle "$ORACLE" \
  --candidate "$RUNNER_TEMP/boris-blood" --corpus "$CORPUS"
```

Require zero warnings, passing tests, check, lint and build. Count advice separately.
Keep the existing full-diff report and separately tracked spike gate visible.
Reject new regressions and any byte difference in a completed adapter slice.
Run `blood test` after edits, then the finish gate once per completed slice.
R/AGENTS.md:5–9 and R/.github/workflows/ci.yml:118–148 define the baseline.

Add a companion adapter test driver outside the pinned runner.
Reuse R/scripts/parity.py:411–432,515–569,614–645 for assembly, snapshots,
raw comparisons and pin verification. Supply command-specific argv separately.
Stage each tree at `content/` beside identical pinned themes and static assets.
Run Zig twice in fresh directories before comparing Blood.
Keep first differences and failed sites outside both checkouts.
Do not normalize stderr, parse and rewrite JSON, or filter files from the snapshots.

### Slice 1 · Textile through the host

- [ ] Add format-aware discovery, suffix stripping, flag conflict handling and routing.
- [ ] Preserve default refusals for unselected families. Keep Cooklang success disabled until slice 2.
- [ ] Resolve the two Textile branch discrepancies in section 5.
- [ ] Require both complete T/expected/adapted files to match in memory.
- [ ] Run `validate --textile`, `--textile --out ir` and `build --textile` on T/content.
- [ ] Repeat on T/invalid/content and T/mixed/content, with quiet and ordinary stderr.
- [ ] Check each invalid file independently, then all three in sorted order.
- [ ] Verify the section 5 failure reports, unchanged validation tree and failed HTML rollback.
- [ ] Finish the common gate with no open Textile host or IR cells.

### Slice 2 · Cooklang through graph and HTML

- [ ] Port the typed scanner, safety checks, warning channel and ordered Markdown writer.
- [ ] Carry original offsets, servings and the facet through graph promotion.
- [ ] Enable `--cooklang` and compare the three section 2 seam captures against live Zig.
- [ ] Run `validate --cooklang`, `--cooklang --out ir` and `build --cooklang` on C/content.
- [ ] Compare all four IR files, the full HTML tree and both output streams.
- [ ] Validate graph bytes against D/schemas/ir-graph-0.4.0.schema.json.
- [ ] Check the reference, relation, null trunk, reverse index and exact offsets together.
- [ ] Require the C/invalid/content and C/mixed/content failures from sections 1 and 5.
- [ ] Repeat slice 1 and the common gate. Only the scale cells may remain open.

### Slice 3 · Exact scaling and read-only host

- [ ] Review classification, checked arithmetic and formatting against section 4.
- [ ] Run `recipe-scale --cooklang --id carbonara --factor 2` on C/content.
- [ ] Run `recipe-scale --cooklang --id carbonara --servings 4` on the same input.
- [ ] Compare both stdout captures directly to their C/expected files.
- [ ] Repeat each with `--out view.json` and require file bytes equal to stdout.
- [ ] Validate both against D/schemas/recipe-scale-view-0.2.0.schema.json following Z/ir_schema_conformance_test.zig:261–300.
- [ ] Snapshot the entire site before and after. Allow only the explicitly named optional file.
- [ ] Check invalid argv, omitted mode, unknown ID, mixed tree and failed file writes.
- [ ] Verify the proposed source-alias policy separately from the golden comparisons.
- [ ] Repeat both adapter suites and the common gate on both platforms.

Close #25 only with all applicable matrix cells backed by recorded comparisons.
Keep source-only branches identified as such and report any remaining contract conflict.
This plan makes no cutover claim (R/docs/REPLACEMENT.md:95–99,116–129).
