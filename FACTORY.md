# FACTORY.md — Multi-Vendor 4-Seat Dark Factory

This document describes the generic software factory built by team **masheng** (Howard Lee) in Band Desktop. Another team can stand this factory up on any multi-stage HTTP/UI engineering track using only this file and the four generic mandate files in [`mandates/`](./mandates/).

---

## 1. Architecture & Delivery Loop

The factory separates **specification interpretation**, **implementation**, **adversarial black-box verification**, and **isolated container packaging** across four distinct Band Desktop seats running four distinct models from two vendors (Anthropic and OpenAI):

```text
Human (single dispatch per stage, zero steering)
   │
   ▼
Planner (Claude Code · claude-fable-5-2 · high)
   │  Extracts numbered requirement ledger from active stage spec ONLY;
   │  never opens later-stage specs until prior stage is accepted & frozen.
   ▼
Builder (Codex · gpt-6.3-astra · medium)
   │  Copies prior frozen stage-N-1/ -> stage-N/ (no nested .git), implements
   │  solely from spec, measures improved vs. baseline policy, commits hash.
   ▼
Checker (Claude Code · claude-opus-5-5 · xhigh)
   │  Clean-clone rebuild; writes spec-first adversarial black-box, boundary,
   │  max-volume stress, concurrency, restart, browser UI & benchmark probes;
   │  runs official isolated harness.
   ├─[FAIL: raw failure output + unmet spec item (up to 4 rounds)]──► Builder
   │
   ▼ [PASS: verified revision hash]
Packager (Claude Code · claude-haiku-5-5)
   │  Clean `git archive` build; verifies RUN.md verbatim under CPU/RAM caps
   │  with `--network none`, zero nested `.git`, zero tracked credentials.
   ├─[FAIL: exact build/hygiene trace]──► Builder
   │
   ▼ [PASS: verified revision hash]
Planner freezes stage-N/ (annotated git tag `stage-N-frozen`) and posts completion report.
```

### Seat Roster

| Seat | Band Handle | Harness | Model | Effort | Mandate | Core Responsibility |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **Planner** | `@arasakaxx/planner` | Claude Code | `claude-fable-5-2` | `high` | [`mandates/planner.md`](./mandates/planner.md) | Stage sequencing, normative requirement ledger, ambiguity rulings, freeze & final report |
| **Builder** | `@arasakaxx/builder` | Codex | `gpt-6.3-astra` | `medium` | [`mandates/builder.md`](./mandates/builder.md) | Spec-only implementation, forward stage copying, policy optimization, unit tests, git commits |
| **Checker** | `@arasakaxx/checker` | Claude Code | `claude-opus-5-5` | `xhigh` | [`mandates/checker.md`](./mandates/checker.md) | Independent clean-state adversarial black-box, max-volume latency, UI & isolated harness audit |
| **Packager** | `@arasakaxx/packager` | Claude Code | `claude-haiku-5-5` | default | [`mandates/packager.md`](./mandates/packager.md) | Clean-clone offline Docker build (`--network none`), `RUN.md` verification, secret & layout hygiene |

---

## 2. How to Stand Up This Factory (Reproducible Setup)

Prerequisites: macOS or Linux host with Band Desktop (`v0.6.3+`), Docker (Colima or Docker Engine), Python 3.12+, Claude Code CLI, and Codex CLI authenticated to your provider accounts.

1. **Create an isolated result repository** (outside any practice directories) with your generic `mandates/*.md` files:
   ```sh
   mkdir -p /path/to/workspace/band-work/result/mandates /path/to/workspace/band-work/official-checks
   cp mandates/*.md /path/to/workspace/band-work/result/mandates/
   git -C /path/to/workspace/band-work/result init -b main
   ```

2. **Configure the four Band seats** with non-interactive permissions, clean working directory (`--spawn-cwd`), disabled cross-project memory on Codex, and inline copied mandate text (so no seat reads external notes):
   ```sh
   RESULT_REPO="/path/to/workspace/band-work/result"

   band runtime template set --as <you>/planner \
     --transport claude-code-cli --runtime-model claude-fable-5-2 \
     --runtime-effort high --claude-permission-mode bypassPermissions \
     --spawn-cwd "$RESULT_REPO"

   band runtime template set --as <you>/builder \
     --transport codex-app-server --runtime-model gpt-6.3-astra \
     --runtime-effort medium --runtime-approval never \
     --runtime-sandbox danger-full-access --spawn-cwd "$RESULT_REPO" \
     --spawn-arg=--disable --spawn-arg=memories \
     --spawn-arg=-c --spawn-arg=memories.use_memories=false \
     --spawn-arg=-c --spawn-arg=memories.generate_memories=false

   band runtime template set --as <you>/checker \
     --transport claude-code-cli --runtime-model claude-opus-5-5 \
     --runtime-effort xhigh --claude-permission-mode bypassPermissions \
     --spawn-cwd "$RESULT_REPO"

   band runtime template set --as <you>/packager \
     --transport claude-code-cli --runtime-model claude-haiku-5-5 \
     --claude-permission-mode bypassPermissions \
     --spawn-cwd "$RESULT_REPO"

   for role in planner builder checker packager; do
     band agent instructions --as "<you>/$role" set --instructions-stdin < "mandates/$role.md"
   done
   ```

3. **Wipe all practice memory** before starting a graded run (delete any saved Claude project `memory/` files and start in a brand-new room and brand-new repository).

4. **Dispatch one stage per room (`room-1.json` … `room-4.json`)** using the standard task prompt naming only the active stage spec and target folder. Send zero follow-up messages until the lead seat posts the stage-frozen completion report, then run `band stop --all` and download the full unmodified room transcript from the Band console.

---

## 3. Key Design Choices & Trade-Offs

1. **Cross-Vendor Adversarial Verification (`Codex` builds, `Claude Opus xhigh` breaks)**:
   Using the same model family to write and review code creates correlated blind spots. Pairing OpenAI's `gpt-6.3-astra` as Builder with Anthropic's `claude-opus-5-5 (xhigh)` as Checker produced genuine adversarial catches on **every single stage** (4 out of 4 stages).
2. **Tiered Four-Model Economics**:
   - `Planner` (`claude-fable-5-2`, high) handles dense specification reading and ambiguity rulings (low turn count, highest reasoning accuracy).
   - `Builder` (`gpt-6.3-astra`, medium) writes code, unit tests, and performance optimizations rapidly without burning Claude's 5-hour window.
   - `Checker` (`claude-opus-5-5`, xhigh) receives the largest reasoning budget to uncover unshipped conformance and tail-latency failures.
   - `Packager` (`claude-haiku-5-5`) runs deterministic clean-clone Docker/hygiene verification across all four stages in ~1–2 minutes per stage for a total list-price cost of **`$0.11`**.
3. **Spec-First Black-Box Probing**:
   Because shipped checks cover only 3–9% of the hidden grading suite, `mandates/checker.md` forbids trusting green shipped tests alone and requires Checker to synthesize boundary, specification-limit volume, concurrency, crash-restart, and real browser UI probes directly from every sentence of the specification.
4. **Single-Downstream `@mention` Locking**:
   Every handoff mentions **exactly one** downstream seat (`Checker` either rejects back to `Builder` OR approves forward to `Packager`, never both), preventing concurrent edits to the same stage folder.
5. **Per-Stage Rooms (`room-1.json` – `room-4.json`)**:
   Running one fresh room per stage keeps context windows compact, physically enforces that no later-stage spec enters an earlier room, and allows clean provider 5-hour quota resets between stages without inflating active delivery time.

---

## 4. What We Tried That Failed & How Iteration Improved the Factory

Before the submitted run, we validated our factory on both the unscored `toy` track and a complete 4-stage practice rehearsal in an isolated practice workspace (which was compressed, sealed outside all workspaces, and wiped before the submitted run):

| Bottleneck Observed in Early Practice | Measured Impact | Generic Mandate / Setup Fix Applied |
| :--- | :--- | :--- |
| Checker ran a slow single-threaded host reference simulator across 15–20 redundant quarters per round | Added **6+ hours** of wall-clock waiting | Updated `mandates/checker.md` to compare live candidate vs. baseline containers directly across a compact representative sample (4–6 scenarios covering all profiles + max scale), while **preserving 100%** of adversarial boundary & max-volume stress probes |
| Leftover verification Docker containers accumulated on an 8 GiB RAM / 4 GiB Colima VM | Triggered VM swap stalls (`1.2s` even on `/health`), adding ~45 min | Added mandatory post-round container cleanup to `builder.md`, `checker.md`, and `packager.md` |
| Batched multi-quarter shell commands exceeded tool execution timeouts | Lost ~30 min to aborted commands | Added a generic 5-minute per-command execution scope rule to `builder.md` and `checker.md` |
| Band `v0.6.3` rejected duplicate `--model`/`--effort` CLI flags in `spawn_args` when runtime settings were already set | Prevented Claude seats from spawning during smoke testing | Cleared `spawn_args` on Claude seats and verified via a 2-stage `toy` smoke test (completed in **23 min**, 0 rework) |
| Potential risk of heuristic tuning referencing simulator constants | Compliance risk under anti-test-fitting rules | Added explicit rule to `builder.md` and `checker.md` requiring all heuristic parameters to derive solely from the specification and runtime observations |

**Result of iteration**: Total active 4-stage delivery time dropped from **15h 50m** in our early practice run to **5h 03m** in the submitted run (**>3× faster**) with higher code quality and zero container accumulation.

---

## 5. How the Factory Catches & Recovers From Bad Work

Every single stage in the submitted run (`room-1.json` – `room-4.json`) produced real, substantive defects caught independently by `Checker` or `Packager` and resolved by `Builder` with zero human input:

| Stage | Rejected Commit | Defect Caught Independently | Recovery Commit & Verified Fix |
| :--- | :--- | :--- | :--- |
| **Stage 1** | `65888fb` | **Checker** max-volume skewed-data stress probe caught `POST /_test/import` taking **61 s**, `POST /plans` taking **1.8 s** (> 1 s limit), and container restart taking **55 s** | **`9d2e0a9`**: Reworked saved-plan replay & shared release indexing → import **`0.89 s`**, plan **`0.52 s`**, restart **`1.14 s`** (**68× faster**) |
| **Stage 2** | `1dab55c`, `faa13be` | **Checker** caught two browser dashboard bugs (`Refresh` stuck disabled after error; filter changes reading stale cache—exposing a spec-interpretation discrepancy in Planner's own note). **Packager (Haiku)** then caught a broken verbatim `RUN.md` reset command returning `422` | **`faa13be`** fixed dashboard refresh & live revalidation; **`7ba37d1`** fixed `RUN.md` with a runnable reset & smoke-check command |
| **Stage 3** | `0944f85` | **Checker** max-volume dependency-graph stress probe caught `POST /plans` taking **1.43–1.81 s** (> 1 s limit) | **`fa41941` → `d1d9220`**: Builder autonomously wrote and compiled a **Go bitset constraint solver** inside the container image, cutting worst-case latency **10× to `0.12–0.19 s`** |
| **Stage 4** | `20039cf` | **Checker** black-box probe caught `POST /acceptances` returning `404` before validating `Idempotency-Key` and `stale_time` ordering | **`5c390a0`**: Reordered validation & journaled refusal responses; passed 150+ black-box probes & 7 event-model differential suites with **0 mismatches** |

---

## 6. Measured Time, Token & Cost Report

### Per-Stage Active Delivery Time & Quality (from `room-1.json` – `room-4.json`)

| Stage | Room File | Frozen Commit (`tag`) | Active Agent Span | Agent Handoff Messages | Isolated Harness | Checker Loss Reduction vs. Baseline |
| :--- | :--- | :--- | ---: | ---: | :--- | :--- |
| **Stage 1** | [`room-1.json`](./room-1.json) | `9d2e0a9` (`stage-1-frozen`) | `66.5 min` | 11 | `claimed stage: 1` (8/8) | `15.2% – 56.9%` (6/6 beat baseline) |
| **Stage 2** | [`room-2.json`](./room-2.json) | `7ba37d1` (`stage-2-frozen`) | `62.5 min` | 17 | `claimed stage: 2` (100%) | `27.9% – 67.0%` (5/5 beat baseline) |
| **Stage 3** | [`room-3.json`](./room-3.json) | `d1d9220` (`stage-3-frozen`) | `99.8 min` | 9 | `claimed stage: 3` (100%) | `51.0% – 76.0%` (4/4 beat baseline) |
| **Stage 4** | [`room-4.json`](./room-4.json) | `5c390a0` (`stage-4-frozen`) | `74.8 min` | 9 | `claimed stage: 4` (100%) | `44.0% – 70.0%` (5/5 beat baseline) |
| **Total** | **4 rooms** | **16 sessions (4×4)** | **`303.7 min` (`5h 03m`)** | **46** | **Stages 1–4 all pass** | **20/20 sampled quarters beat baseline** |

### Measured Token & Model Spend (from [`usage.json`](./usage.json))

All 16 seat sessions (4 stages × 4 seats) were captured automatically by `python -m harness usage`:

| Model (Seat) | Sessions | Input Tokens | Cache Write | Cache Read | Output Tokens | List-Price Equivalent |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: |
| `claude-fable-5-2` (Planner) | 4 | 292 | 798,894 | 19,100,600 | 230,901 | `$21.05` |
| `claude-opus-5-5` (Checker) | 4 | 682 | 1,192,570 | 66,716,795 | 484,104 | `$28.99` |
| `claude-haiku-5-5` (Packager) | 4 | 112 | 359,187 | 4,030,644 | 50,675 | `$0.11` |
| `gpt-6.3-astra` (Builder) | 4 | 504,787 | 0 | 44,334,835 | 133,492 | `~$27.11`\* |
| **Total** | **16** | **505,873** | **2,350,651** | **134,182,874** | **899,172** | **`~$77.26`** |

*\*`claude-*` figures use Anthropic list rates in `harness/usage.py`. `gpt-6.3-astra` is not yet listed in `harness/usage.py`'s price table and is estimated using `gpt-6.2-astra` rates (`$8/M` input, `$0.40/M` cache read, `$40/M` output). Actual billing was covered by flat-rate subscriptions (consuming `26.4%` Claude 7-day quota, `37.1%` Fable 7-day quota, and `30.0%` Codex 7-day quota).*

---

## 7. Generality Proof & Reused Pre-Kickoff Tools Disclosure

- **Generality across tracks**: The exact same four mandate files in [`mandates/`](./mandates/) were executed unchanged on both the unscored `toy` track (2-stage smoke test passed 100% in 23 minutes with 0 rework) and all 4 stages of the `exposure` track (`harness check --track exposure` and `--track toy` both report `0` mandate vocabulary violations).
- **Reused work disclosure**: The generic mandate templates, offline mandate-hygiene checker, and macOS Band-window timelapse recorder script were prepared prior to the submitted run outside this repository. **Zero application code** under `stage-1/` through `stage-4/` was pre-written or hand-edited—100% of service code, tests, Dockerfiles, and `RUN.md` files were produced autonomously by the Band seats in `room-1.json` through `room-4.json`.

---

## 8. Room Transcript Language & Host Configuration Disclosure

- **Why `room-1.json`–`room-4.json` are primarily in Traditional Chinese (`zh-Hant`)**: Although all four generic mandates in `mandates/` and all four initial stage dispatch prompts are written in English, the host machine's `~/.claude/settings.json` carried the operator's personal language setting (`"language": "Traditional Chinese (Taiwan)"`). `Planner` therefore composed its initial handoff in Traditional Chinese, and the other seats replied in the same language. Because `room-1.json` through `room-4.json` must be submitted verbatim without editing, the transcripts are preserved unchanged; the accompanying 5-minute demo video includes **English captions** on all key handoffs, defect rejections, and recoveries, and Sections 5–6 above summarize every stage's verified outcomes in English.
- **Host-level instruction & plugin audit**:
  - `~/.claude/CLAUDE.md`: **not present** during the run.
  - `~/.codex/AGENTS.md`: **0 bytes (empty)** during the run.
  - Submission repository root: contained **no** `CLAUDE.md` or `AGENTS.md`.
  - `~/.claude/settings.json` contained only: (1) `"language": "Traditional Chinese (Taiwan)"`, (2) `"modelSettings": {"claude-opus-5-5": {"autoCompactWindow": 400000}}`, (3) `band-peer@jam` (Band Desktop's required peer plugin), and (4) `tokeneconomizer@tokeneconomizer` (the open-source Apache-2.0 generic token-efficiency plugin, also registered as a Codex hook in `~/.codex/config.toml`). None of these files contained any track-specific, domain-specific, or workflow-steering instructions.
