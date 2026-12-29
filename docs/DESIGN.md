# Design rationale

## Problem

AI agents produce research reports whose citations look reassuring but are
enforced by nothing. In a controlled comparison of research workflows, adding
parallel legwork and adversarial review improved coverage, counter-argument,
and usefulness substantially — but citation quality stayed flat. The missing
piece was not a smarter model; it was a mechanism.

## Alternatives considered

| Candidate | Existing neighbours | Verdict |
|---|---|---|
| Skill regression bench | promptfoo, Inspect AI | Configuration-shaped; mostly a re-skin |
| **Claim ledger + CI gate** | FActScore / SAFE (verification research), RAGAS (faithfulness scoring), link checkers | **Chosen.** A git-versioned claim ledger whose gate blocks publishing appears unoccupied |
| Memory contradiction detector | mem0, Zep, Letta | Same pitch as incumbents |

## Principles

1. **Discipline, not truth.** Verification engines ask "is this supported?"
   claimledger asks "can this be published, and will we notice when it
   rots?" No network, no LLM judge, fully deterministic.
2. **Binding beats citing.** A marker bound to a hash of the claim text
   makes post-verification edits visible. Prose citations cannot.
3. **Re-binding is an assertion.** `bind` only binds unbound markers;
   accepting a changed claim needs `--accept-changes`, mirroring code review.
4. **Fail hard, warn soft.** Missing evidence blocks publishing; weak
   evidence (stale, single-domain, no counter) warns, and `--strict`
   promotes warnings when a team is ready.
5. **Never crash on malformed input.** A gate that tracebacks gets disabled.
   Bad ledgers produce issues with codes, not exceptions.
6. **Zero dependencies.** A checker that must run everywhere, forever,
   should install anywhere, instantly.

## Multi-model review

The design and this implementation were reviewed adversarially by several
independent models before release. Findings adopted include: hash binding
and warn/fail separation (design review); zero-width-only quote rejection,
malformed-marker bypass, HTML-comment markers, explicit `--accept-changes`,
counter-entry validation, atomic writes, and BOM-tolerant ledger loading
(code review); showing the FAIL case first and not advertising an install
path that does not exist (README review). Findings deliberately not adopted:
requiring counter-evidence as a hard failure (adoption friction; warned
instead), and hashing the surrounding prose sentence (markers next to the
claim are the contract; prose varies more than claims).
