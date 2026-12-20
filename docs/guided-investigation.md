# Guided Investigation

Guided Investigation explains one investigation finding step by step: what happened, what
it means, how to check it on the machine now, how to read the output, and what could be
done about it. It is **deterministic and evidence-based**: every piece of text is written
in advance and reviewed, chosen from the stored finding by fixed rules, and filled only with
values Montra actually measured. There is no AI, no text generation and no command
execution.

## Principles

- **The engine decides what is true.** Guidance never changes a finding's status,
  measurements or summary, and never re-runs a rule. It is chosen from the stored finding.
- **Measured, interpreted and possible are kept apart.** Measured values come from the
  finding, never from prose. Meaning is stated plainly. Causes are hypotheses, each with
  ways to confirm it and ways to rule it out.
- **History is not the present.** Commands show the machine as it is now; they cannot show
  what happened during the investigation window. Every set of steps says so.
- **Unknown is about evidence, never a fault.** An `unknown` finding explains which evidence
  was missing and how to get it back. It shows no measurements and suggests no change to
  the machine.
- **Montra never runs anything.** Read-only commands can be copied; commands that change
  the system are shown only as labelled examples without a copy button; disruptive actions
  are described in prose only.

## The five stages

| Stage | Answers | Contents |
|---|---|---|
| **Understand** | What happened? | Plain-language meaning of the engine's conclusion and the key measured values (from the finding). Open by default. |
| **Learn** | What does it mean technically? | Short, finding-specific framing; terms with definitions; links to lessons; related findings in the same investigation. |
| **Investigate** | How do I check it now? | Up to five ordered steps, each a read-only lesson command with why to run it and how to read what it shows. |
| **Interpret** | What could the output mean? | Hypotheses (each with confirm / rule out) and limitations: what the evidence cannot establish. |
| **Resolve** | What could I do? | A summary and up to four conditional actions with prerequisites, risks, side effects, rollback and how to verify. Not shown for `ok` findings. |

Below the stages, **Technical evidence** shows the finding's full record: every
measurement, each rule condition (Yes / No / Not evaluated) and the evidence references.

In the UI, Understand starts open and the other stages and Technical evidence start
collapsed. "Expand all" opens everything. The browser remembers only two preferences in
`localStorage`: whether everything is expanded, and whether Technical evidence is open.

A finding without guidance (one stored by an older rule version) shows its lesson's short
status guidance and a link to the lesson instead.

## How it works

```text
stored finding ──► guide for (rule_id, rule_version) ──► first matching variant
   (status, checks,        app/guidance/registry.py          app/guidance/selection.py
    observations,                                                    │
    evidence refs)                                                   ▼
                              resolver: measured values from the finding, lessons, terms
                              and commands by id, placeholders filled when safe
                                         app/guidance/resolve.py
                                                     │
                                                     ▼
              GET /api/v1/investigations/{id}/findings/{finding_id}/guidance
```

### Content model

Content lives in `backend/app/guidance/content/` (`evidence.py`, `cpu.py`, `memory.py`,
`disk.py`, `network.py`), one `FindingGuide` per rule. The model is in
`app/guidance/schemas.py` and validated when the module is imported.

- A **guide** names its rule, the rule versions it was written for, its own revision
  number and the statuses it covers. Every current rule has a guide covering every status
  the rule can report.
- A guide holds ordered **variants**. A variant's condition is a set of statuses plus,
  optionally, required outcomes of named rule checks: `met`, `not_met`, `not_evaluated`
  or `absent`. The **first matching variant wins**, and every declared status has a
  fallback variant with no check conditions, so every finding gets guidance.
- Guidance refers to lessons, lesson commands and terms **by id** and never copies their
  text, so each correction is made in one place. References are checked when the registry
  loads; a missing lesson, command or term fails at import.
- **Per-subject checks.** The network rule names its checks and observations per interface
  (`interface.eth0.errors`). Content refers to them with one wildcard segment
  (`interface.*.errors`). A condition on a pattern is met when any interface has the
  outcome. Measured values then show the interface that satisfied the condition; for
  status-only variants, the rule's first interface, which is the most severe and the one
  the finding's title names.

### Resolution

- **Measured values** come from the finding's stored observations, in the order the variant
  lists them. A key missing from an older finding is left out, never shown as a value.
- **Commands** are resolved against the lesson's latest version. A placeholder
  (`{device}`, `{mount}`, `{interface}`) is filled only when the finding names exactly one
  value and that value passes the placeholder's pattern. Otherwise the UI shows a marked
  example (`sda`, `/`, `eth0`) with "is an example: replace it with the … you are
  investigating".
- **Selection is deterministic:** the same stored finding always gets the same variant and
  the same response. Nothing depends on live data or on other findings, except that
  "related findings" link to other findings of the same investigation.

## Safety model

| Kind | Example | Shown as | Copyable |
|---|---|---|---|
| Read-only command (Investigate steps, action verification) | `free -h`, `ip -s -s link show eth0` | Command card from a lesson | Yes |
| Advice | "Find what used the space before removing anything" | Prose | No command |
| Runtime change | `renice` (the only runtime example allowed) | "Example only" block | No |
| Configuration change | none currently | "Example only" block | No |
| Disruptive action | restarting a service, replacing a cable | Prose with prerequisites, risks, side effects | No command |

- **Read-only allowlist.** Every lesson command is checked against
  `backend/app/learning/safety.py` when lessons load: only allowlisted programs, each with
  argument rules (for example `cat` only under `/proc` and `/sys`, `ethtool` only
  statistics, `du` must stay on one filesystem), no redirection, chaining, substitution,
  variables or `sudo`; pipes only into `grep`, `head`, `tail` and `sort`. An unsafe
  command fails at import and in tests.
- **Actions** are validated by the content model (`app/guidance/schemas.py`) and
  `app/guidance/action_safety.py`: runtime and configuration
  actions must carry prerequisites, risks, side effects, an example and a rollback;
  disruptive actions must not carry a command; `ok` findings have no actions; `unknown`
  findings have advice only.
- Montra has no endpoint that executes anything, and the agent only reads metrics.

## Versioning

| What | Versioned how | Old versions |
|---|---|---|
| Rule | `rule_version` stored with each finding | A guide lists the rule versions it fits; findings from other versions get lesson fallback |
| Guide | `version` in the response: a revision marker, bumped when guidance changes meaning | Not kept: every finding is resolved against the current text when opened |
| Lesson | Versions 1..N; the latest is served by default | Kept and served with `?version=N` |

## Writing and changing content

Rules for content (enforced by `tests/test_guidance_content.py` where possible):

- Base every variant on checks and observations the rule really emits; never imply Montra
  measured something it does not collect.
- Keep measured values out of prose, so text never drifts from what was measured; show
  them through `understand.measured`. Prose may not contain braces (there is no
  templating).
- Word causes as possibilities; certainty words such as "definitely" or "root cause" fail
  the tests. Each hypothesis needs ways to confirm and to rule it out.
- Explain every command step: why it is run, and for each reading what it could mean.
- Qualify environment-specific claims (containers, virtual machines, WSL2) and anything
  that depends on kernel or driver behaviour.
- Point to lessons instead of repeating them: sentences of 60 or more characters copied
  from a lesson fail the tests.

Tests that guard guidance:

- `test_guidance_model.py`: the content model, variant selection, wildcard matching.
- `test_guidance_content.py`: a scenario for every variant of every rule (built with the
  real rules), fallbacks for every status, references, wording and safety rules.
- `test_guidance_api.py`: the endpoint, measured values, placeholders, fallbacks.
- `test_guidance_action_safety.py`: action kinds and example commands.
- Frontend: `src/components/guidance/*.test.tsx`, `use-guidance.test.tsx` and the
  investigation page tests.
