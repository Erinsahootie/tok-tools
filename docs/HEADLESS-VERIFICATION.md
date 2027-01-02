# Headless-first verification — tok-js / tok-ui

Sandbox proof before on-box proof; keep claims separate:
"proven in sandbox" ≠ "seen on the reference machine".

## Patterns

1. **Differential oracle** — reference implementation decides
   (QuickJS for tok-js, Python logits for tok-ai-mini, Node for
   games). Compare observables, tolerance stated.
2. **Render harness** — compile scene, rasterize CPU, assert
   pixels/rects/overlaps/click hit-tests; screenshot artifact for
   human eye (gist harness 32/32 incl. click simulation).
3. **Deterministic generation** — fixed seed prompts, exact-output
   or invariant asserts, repetition/quality metrics.
4. **Compile-verify corpus** — every training/example file compiles
   with tokc before it teaches (147+105+320 Tok programs, 100%).
5. **Fresh-clone simulation** — copy to /tmp, HOME=/tmp/nohome,
   run tests; catches sandbox-path leaks (agent-server games).
6. **Read-back verify pushes** — remote blob SHAs vs local.
7. **Visible failure** — silent nothing is a bug; every action
   result or reason, status lines in UI.

## Gate shape

```
build clean → unit/differential → harness/screenshot →
fresh-clone → push read-back → on-box photo proof
```

Report counts every stage. GPU/hardware claims need adapter named
in log on the box; software fallback loud, never silent.
