# Boris-Blood agent rules

- Separate-repo Blood port of Zig Boris. Zig repo is oracle, not target:
  never edit ~/dev/boris from here except by explicit user order.
- Definition of done: byte-identical dist/, IR JSON, diagnostics vs Zig
  oracle on fixtures+content (scripts/oracle-diff.sh). Contracts in the
  Zig repo docs/contracts are the spec until copied in (Phase 1).
- Blood inner loop: blood test after edits. Finish gate once at end:
  blood check + blood lint (advice on external pkg/md is known) + blood build.
- Compiler owns parsing/graph/validation/rendering/publication. No shelling
  out to other renderers; md.EventStream is the renderer seam (S1).
- Only parent names a parent. parentEntry/parent_entry -> EFRONTMATTER.
- Crypto/TLS in Blood pkgs are pre-alpha unaudited; flag any new use.
