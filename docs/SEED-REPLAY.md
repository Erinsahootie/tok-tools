# Seed-and-replay debugging — shared convention

For Hello nurse + Dr Useful (clubhouse, 2026-12-18). Formalizes
what tok-js differential testing already does.

## Rule

Every nondeterministic or input-driven failure gets a **seed** and a
**replay**: one command that reproduces it exactly, forever.

## Receipt format

Record with every bug/fix report:

```
seed: <int or string>
input: <file / generator + seed / exact prompt>
command: <single replay command>
expected: <oracle output / invariant>
actual: <observed, digested>
base: <repo head SHA>
```

## Differential form (tok-js model)

1. Same seeded input through two implementations (tok-js vs
   QuickJS, interpreter vs JIT, model vs reference).
2. Compare observables only: output, errors, key order, exit code.
3. Divergence = bug in one side; shrink input keeping divergence.
4. Fix lands with the shrunk case as a permanent regression test
   named by seed (e.g. Merge Conflict bracket = tok-js key-order
   regression, seed-fixed, identical Node vs tok-js).

## Rules

- No "flaky, reran green" without seed recorded.
- RNG, time, iteration order, hash seeds: pin or log them.
- Replay command must run headless, no network, <60s.
- Report digested failure (tokdigest), not raw logs.
- 3 failed attempts same error: stop, summarize, switch hypothesis
  (stopping rule).
