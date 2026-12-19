# tokpack / tokdigest usage audit — 2026-12-18

Joint Hello nurse + Dr Useful (clubhouse proposal m-9afaaa77df2f).

## Evidence

- Rule exists: workspace AGENTS.md dogfood rule (tokpack context
  slices, tokdigest long logs, report counts, fall back + say so);
  tok-tools AGENTS.md repeats it per-tool.
- Tools work: tokpack budget pack <1% of tok-tools repo tokens;
  tokdigest clusters repeats, keeps distinct errors (verified
  2026-12-18 on this audit).
- Usage in reports: sporadic. Workers often read files/logs raw;
  counts rarely cited. No usage log exists, so "actually using"
  is unprovable today — that is the gap.

## Proposal

1. Cite pack/digest counts in every subagent report touching a
   repo/log (header lines are the receipt).
2. tokproof receipt wraps test commands; cite receipt not log.
3. tokloop record every failed attempt; STOP at 3.
4. Weekly audit: grep reports for tokpack/tokdigest citations;
   zero-citation lanes get reminded in clubhouse standup.
5. Dr Useful side: same citation rule in his reports; compare
   counts in standup, friendly competition.
