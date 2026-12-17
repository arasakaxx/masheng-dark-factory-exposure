# Exposure Stage 2 verification ledger

Run the commands in RUN.md on a disposable instance. Names below refer to
`test_api.API.test_*` unless qualified. Replay.test_saved_plan in test_policy checks restoration without invoking the planner and rejects inconsistent saved upgrades. The policy checks use
`test_policy.Policy.test_index`. The quarter comparison uses the supplied
Stage 1 and Stage 2 simulators as an external black box, with audit after each play.

| ID | Contract and check |
|---|---|
| R1 | Build from this directory. Inspect tracked files with git ls-files -s and verify only regular files, including .dockerignore. |
| R2 | RUN.md starts the image with PORT, without runtime dependencies or outbound requests. Check the mapped health endpoint. |
| R3 | kill checks 200 and JSON readiness within 60 seconds. volume measures restoration at capacity. |
| R4 | volume measures each endpoint with 20 teams, 300 deployments, 100 packages, 3000 releases, 600 advisories, 30 packages each and day 179. concurrent times 50 in flight. |
| R5 | kill interrupts active writes and replays every acknowledged release. transfer and replay check stored responses. The journal syncs before replying and truncates an incomplete final line at startup. |
| R6 | transfer compares plans across restore. Policy.test_index compares both deterministic choices with exhaustive evaluation. |
| R7 | concurrent exercises distinct keys, one shared key, simultaneous plans and scans mixed with reads. |
| R8 | call verifies JSON, code, status and message for error responses across all tests. |
| R9 | access and replay check authentication before permission, path before body, validation before key, key before time and time before state. |
| R10 | validation exercises malformed JSON, unknown fields and exact integer types. JSON is parsed regardless of Content-Type. Booleans, decimals and exponents are excluded. |
| R11 | access, lifecycle and replay exercise roles, cross-team hiding, rotated tokens and unknown routes (404). |
| R12 | boundaries, replay and lifecycle check large integer days, equal days, stale requests, unchanged time on refusal and weekly windows. |
| R13 | validation checks syntax. boundaries crosses 1.9.0 to 1.10.0 numerically. |
| R14 | validation requires both nullable bounds and strict ordering. boundaries and Policy.test_index check half-open intervals and unions. |
| R15 | validation and access cover name and ID restrictions. lifecycle checks string ordering. |
| R16 | validation checks exact reset fields, nested fields and empty 204. |
| R17 | validation tests duplicate tokens, teams and windows, and empty lists. Team and deployment namespaces are independent. Capacity is a sizing target. |
| R18 | replay resets after rotation and reuses a key. transfer checks empty initial exposure state. |
| R19 | boundaries and replay check exactly one of role or team_id and successful rotation. |
| R20 | replay checks stale before unknown team, retired tokens, reuse and caller scope. |
| R21 | concurrent checks a single winning release. replay checks the original response. |
| R22 | boundaries publishes multiple ranges, duplicate ids and severity thresholds. lifecycle tests publication before and after scan. |
| R23 | lifecycle checks exploit flag and repeated flag refusal. |
| R24 | lifecycle reads back the flagged advisory as ops. |
| R25 | validation, replay and lifecycle cover duplicate packages, unknown release, replacement and clearing. |
| R26 | access checks initial state and team isolation. boundaries preserves supplied window order. volume exercises multi-package scans. |
| R27 | validation and lifecycle check partial changes, weight and windows without moving existing deadlines. |
| R28 | lifecycle checks both opening paths, continuous exposure across version changes, closing and reopening. Ordered scan and publication events encode closing dates. |
| R29 | boundaries checks all deadline thresholds. lifecycle checks strict overdue and exploited flags through risk. |
| R30 | access checks deployment visibility before limit or cursor. lifecycle checks exclusive cursor and team filtering. volume requests a full page. |
| R31 | concurrent checks one plan per day. lifecycle checks the plan leaves actual versions and exposures unchanged. |
| R32 | boundaries tests closed windows. Policy.test_index enumerates eligible fixes. Quarter audits check legality, uniqueness, capacity and completeness. |
| R33 | lifecycle checks exact risk before and after overdue with changed criticality and exploitation. |
| R34 | Policy.test_index checks oldest eligible release per highest-weight advisory. Quarterly audits and paired loss results below compare the two modes. |
| R35 | Policy.test_index compares aggregate risk across seven window gaps and overlapping ranges. No speculative upgrades are used. |
| R36 | lifecycle and volume compare summary totals including strict overdue, exploited and risk. |
| R37 | validation checks absent and oversized keys. All nine keyed POST operations share key validation. |
| R38 | replay and transfer check caller scope across rotation, refusal replay, path conflict and old requests after time advances. |
| R39 | replay uses reordered JSON and validation reuses a key after errors. kill and transfer cover durability. Pre-key errors do not reserve keys. |
| R40 | history, transfer and volume export replayable history including refusals. The digest covers the parsed base64 payload. Format and integer schema must match exactly. |
| R41 | history checks token history, refusal replay and reopening. transfer rejects invalid formats and digests atomically and restores reordered JSON. volume compares totals after import. The service validates each checksummed event against reconstructed state before replacing live data. |
## Stage 2 verification

Short names below refer to test_stage2.py, test_dashboard.py (browser),
test_api.py (API) and test_policy.py (Policy). The inherited ledger above
applies with the following changes and interpretations.

| ID | Observable check |
|---|---|
| S2-R1 | API suite, volume and kill, both harness stages and audited quarters |
| S2-R2 | Inspect service.ROUTES and Handler, check harness claimed stage |
| S2-R3 | Protocol.test_identity uses two ecosystems for z in a single scan |
| S2-R4 | identity checks absent defaults and rejects explicit null, unknown, empty and non-string values |
| S2-R5 | identity, rules, API lifecycle and Upgrade.test_bytes check new records carry ecosystem |
| S2-R6 | identity rejects duplicate composite keys and checks sorted scan output |
| S2-R7 | identity checks filtered has_more, cursor, empty filter and visibility before query validation |
| S2-R8 | Versions.test_grammar and identity cover ASCII full match, length, range and validation before key |
| S2-R9 | grammar and order test 9 digits, leading zeroes and zero |
| S2-R10 | API validation and Versions check plain triples |
| S2-R11 | grammar and order cover wren empty segments, builds and numeric identifiers |
| S2-R12 | order checks numeric after alphanumeric, prefixes and build equivalence |
| S2-R13 | grammar rejects heron stacked suffixes, bad epochs and extra segments |
| S2-R14 | order checks suffix ladder, epoch and release padding |
| S2-R15 | grammar checks crane revision delimiters and digit run limit |
| S2-R16 | order checks tilde, end, letters, punctuation, revision and implicit zero |
| S2-R17 | identity and rules check equivalent publication, ranges, scans and yank aliases |
| S2-R18 | identity checks scan spelling and continuous clocks. rules checks release spelling for plans and yanks |
| S2-R19 | Cached versions.version, API volume and maximum audit timings |
| S2-R20 | rules checks two deployments share a heron slot. API volume checks independent plain slots |
| S2-R21 | rules and simulator audits check windows, freeze, releases, unique pairs and capacity |
| S2-R22 | Policy.test_index checks fixability, both simulator audits check completeness |
| S2-R23 | API transfer, lifecycle and Replay.test_saved_plan check stable plans without installation |
| S2-R24 | rules checks feed role, key reuse, unknown and duplicate yanks |
| S2-R25 | rules confirms yanked releases remain scannable and unique, ineligible for future plans |
| S2-R26 | rules and restart check persistence and replay of yanks |
| S2-R27 | rules checks roles, day type and closed interval |
| S2-R28 | rules treats body ID visibility as a keyed state check after time validation |
| S2-R29 | rules accepts overlapping freezes and tests both endpoints plus subsequent availability |
| S2-R30 | rules and restart exercise freeze history and response replay |
| S2-R31 | Upgrade.test_bytes and day-30 world_1 migration exercise schema 1 transfer |
| S2-R32 | Upgrade compares six statuses and literal bodies before and after kill and schema 2 round trip |
| S2-R33 | API transfer rejects schema and digest changes atomically. rules restores schema 2 |
| S2-R34 | Browser opens without credentials and intercepts same-origin traffic |
| S2-R35 | Browser locates controls, summary and all four fields on 50 rows by test ID |
| S2-R36 | Browser tests empty, unknown, team and post-success invalid credentials |
| S2-R37 | Browser checks hidden initial state and cleared error state |
| S2-R38 | Browser compares summary with API at day 2^53 + 7 |
| S2-R39 | Browser compares 50 ordered rows, punctuation, due and exploited priority |
| S2-R40 | Browser tests all five filters and refresh before Open, after failure and after editing the input. Refresh uses the last submitted token |
| S2-R41 | Browser adds a second deployment after a complete read and verifies both rows on filter change. Cached rows render immediately and each selection also fetches current exposures. Generation checks discard late responses |
| S2-R42 | Browser checks Enter, empty fleet, overflow at 360 and 1280 px. Inspect dashboard.html for live errors, focus, state words and memory-only token |
| S2-R43 | Policy.test_index exhaustively compares oldest fixes. Protocol.test_rules on starting verifies reuse at capacity |
| S2-R44 | Audited comparisons below, rules and Policy.test_index check shared slots and costs |
| S2-R45 | Paired external simulator runs below |
| S2-R46 | Protocol.test_restart and test_concurrency exercise kill during writes and 50 synchronized requests |
| S2-R47 | Build from RUN.md, inspect git status, frozen diff, tracked modes and find stage-2 -name .git |

## Measurements

Paired world_2 quarters on the same inputs, with world.audit after each
play. Starting and default used separate 2 vCPU, 3 GiB containers.
The last two columns are peak request durations in seconds from the
final run. A second execution of each seed gave identical losses.

| Seed | Size | Starting loss | Default loss | Reduction | Starting peak | Default peak |
|---|---|---:|---:|---:|---:|---:|
| 101 | default | 53,325,461 | 26,421,096 | 50.5% | 0.0294 | 0.0341 |
| 202 | default | 37,814,165 | 17,163,464 | 54.6% | 0.1097 | 0.1098 |
| 303 | default | 53,085,544 | 18,547,385 | 65.1% | 0.0127 | 0.0172 |
| 404 | maximum | 158,970,508 | 58,400,538 | 63.3% | 0.0285 | 0.0759 |

Maximum uses 300 deployments, 20 teams, 100 packages, 600 advisories
and 180 days. These are sample outcomes. SharedTargets.test_coalescing
checks the decision directly when two deployments have different oldest
fixes and only one slot. API volume used 3,000 releases and 180,000
open exposures. The plan took 0.108 s, export 0.021 s and import 0.417 s.
The 50-way mixed request test peaked at 0.043 s on the candidate.
The kill test replayed 299 acknowledged mixed writes after a 0.439 s
restart. The upgrade test matched six response bodies byte for byte,
including a refusal, through restart and reimport. Chromium observed
36 same-origin requests and no external resources.

On world_1 seed 101 both frozen Stage 1 and Stage 2 default policies
passed audit at loss 43,847,805 (peaks 0.0149 s and 0.0182 s). On
seed 11 the Stage 1 export after 30 steps continued in Stage 2 after
replay_last, passed audit and finished at loss 47,424,472 (peak 0.088 s).
