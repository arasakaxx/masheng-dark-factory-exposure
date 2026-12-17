# Exposure Stage 3 verification ledger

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

## Archived Stage 2 measurements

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

## Stage 3 verification

Unless qualified, tests below are methods of test_stage3.Stage3. Each HTTP
call checks status and elapsed time. Historical measurements in the preceding
section describe the frozen predecessor.

| ID | Contract and evidence |
|---|---|
| S3-R1 | test_api, test_policy, test_stage2, test_dashboard and the shipped checks cover inherited behavior. Resource tests below use two CPUs and 3 GiB. |
| S3-R2 | The route table and dashboard are unchanged. test_dashboard checks same-origin traffic and the inherited controls. |
| S3-R3 | test_validation exercises malformed lists, null, exact fields, range order, names, duplicates, limit and key reuse after validation errors. Explicit null and nested ecosystem are invalid. |
| S3-R4 | test_validation and test_bundle publish before dependencies exist, distinguish idempotency from release identity and exercise all four ecosystems. |
| S3-R5 | release helper compares exact ordered requirements, with original spelling and no nested ecosystem. test_validation checks the default empty array. |
| S3-R6 | test_bundle uses scan build metadata, inclusive lower bounds and exclusive upper bounds. test_via exercises absent packages. |
| S3-R7 | test_via includes out-of-range and missing edges. |
| S3-R8 | test_bundle and test_past check ordered shared roots and team-visible historical rows. |
| S3-R9 | test_via covers isolated nodes, chains, diamonds, cycles with and without a root and yanked versions. Graph traversal runs once per accepted scan. |
| S3-R10 | test_policy.Simultaneous.test_enumeration compares final touched edges to independent full assignment enumeration for four packages with three versions each. |
| S3-R11 | test_bundle requires both clients and library to move simultaneously. |
| S3-R12 | test_bundle checks insufficient, exact and shared capacity. test_long_bundle forces six simultaneous upgrades and rejects a target with a missing dependency. test_enumeration rules out smaller solutions. |
| S3-R13 | test_enumeration checks 4,000 target searches. test_history_volume checks scale. See completeness argument below. |
| S3-R14 | test_bundle repeats the three-move libz example across all four orders, including Heron pre/post and Crane tilde/revision. |
| S3-R15 | test_bundle checks zero slots, free shared moves and import. test_recovery checks plan replay. |
| S3-R16 | test_past checks ASCII digits, current bounds and hidden deployments. test_api.API.test_access checks earlier validation stages. |
| S3-R17 | test_past checks current-day equality, same-day replacement and older stable views. |
| S3-R18 | test_past checks reopen, close on opening day, exploitation, historical via and filters. test_history_volume follows 360 pages. |
| S3-R19 | test_past checks exact historical risk before and after changes, exploitation and deadlines. |
| S3-R20 | test_past checks original windows, visibility and never-scanned state. test_recovery checks last scan day. |
| S3-R21 | test_history_volume checks historical reads at scale. test_past and test_recovery check reconstruction. test_concurrent checks concurrent reads. |
| S3-R22 | test_past compares all three current endpoints with explicit current day. |
| S3-R23 | test_migration and the Stage 2 quarter continuation check imported state. test_stage2.Upgrade covers direct Stage 1 imports. |
| S3-R24 | test_migration compares eight raw response pairs before and after restart and reimport, including refusal, plan, yank and freeze. |
| S3-R25 | test_migration checks H−1 and H on all endpoints, same-day changes, restoration and removal by native import. Direct Stage 1 imports use the same floor. |
| S3-R26 | test_past, test_bundle and test_api transfer checks exercise schema 3, corruption and replacement. |
| S3-R27 | test_bundle runs against both modes. test_policy checks oldest eligible fixes. RUN.md records deterministic tie breaks. |
| S3-R28 | Quarterly comparisons below exercise benefit ranking and exact fallback. test_enumeration checks the search against brute force. |
| S3-R29 | External black-box quarters below use play followed by audit. |
| S3-R30 | test_recovery, test_concurrent and test_stage2.Protocol.test_restart exercise kill and replay, same keys, duplicate releases, same-day plans and mixed reads. |
| S3-R31 | All earlier suites are retained. API.test_kill now expects requires=[] on new releases. No prior exposure equality assertion needed changing. Kill helpers target the Stage 3 container name. |
| S3-R32 | RUN.md and Dockerfile provide standalone startup. Check frozen diffs, regular files, clean tree and isolated harness before handoff. |

### Why the search is complete

For each eligible deployment, try each remaining package and newer unyanked
target closing at least one currently open advisory. Keep earlier plan
assignments fixed. If a moved package requires an absent package, that
branch fails. If the current version of a required package is incompatible,
that package must move. If a current parent rejects a moved target, that
parent must move. Intersect all mandatory ranges and enumerate all newer,
unyanked choices of one forced package. Recheck edges to previously fixed
moves, ignoring old edges whose source has moved. Each recursive call fixes
one more package. Every feasible extension has a branch and the search has
no node cap. The native solver uses global release IDs, a compatibility
bitset per release and a separate membership check for missing dependencies.
Each choice removes incompatible releases from the remaining domains.
The Python reference implementation additionally merges equivalent
supporting versions at equal slot cost. The preliminary ranking considers up
to three paid slots per bundle, matching the specification example. This
limit never applies to the completeness pass. A negative result remains valid after later additions because
their union with a new witness would have been a feasible extension earlier.
The baseline minimizes added moves, while the default can take the first
witness. Slot charges exclude existing non-plain groups.

## Stage 3 measurements before the planner performance revision

Run two fresh instances as in RUN.md. From the challenge's test directory,
use the supplied black-box client, once on each port per row. The maximum
row uses the standard profile with size from largest. The service receives
only HTTP requests. Seeds select samples and do not enter the policy.

```python
import world_3 as w
for seed, profile in [(101, 'standard'), (202, 'standard'), (303, 'standard'),
                      (404, 'shared'), (505, 'staggered'), (606, 'standard')]:
    size = w.largest(profile) if seed == 606 else {}
    for port in [18081, 18080]:
        client = w.Http(f'http://127.0.0.1:{port}')
        run = w.World(w.make_quarter(seed, profile=profile, **size), client, 3)
        run.play()
        w.audit(run)
        print(seed, port, run.result.loss, client.slowest)
        client.close()
```

| Seed | Profile | Starting loss | Default loss | Reduction | Starting peak (s) | Default peak (s) |
|---|---|---:|---:|---:|---:|---:|
| 101 | standard | 216365506 | 94665813 | 56.2% | 0.1731 | 0.4382 |
| 202 | standard | 232641654 | 105251877 | 54.8% | 0.1777 | 0.2063 |
| 303 | standard | 154480194 | 79438311 | 48.6% | 0.2235 | 0.2224 |
| 404 | shared | 447286986 | 134037196 | 70.0% | 0.4889 | 0.2251 |
| 505 | staggered | 253859861 | 50610115 | 80.1% | 0.1360 | 0.1905 |
| 606 | standard maximum | 1068255233 | 489489409 | 54.2% | 0.4648 | 0.4787 |

All twelve runs passed audit. In the first paired run of the earlier code,
the shared candidate reported a 2.0352 s peak despite passing audit.
The table reports the solo rerun after stopping the other container.
HTTP timing hooks on that rerun identified /plans as the slowest request.
The loss was identical. The original latency outlier remains unexplained.
These sample timings do not establish an absolute worst-case bound.

At 300 deployments with 30 packages each, 3,000 releases with ten
requirements each, 600 advisories and 180 days, test_history_volume
measured a 0.1453 s plan, 0.0401 s historical summary, 0.0009 s historical
deployment and 0.0096 s slowest page over 360 pages of 500 exposures.
Export took 0.0374 s, import 0.5834 s and restart 0.879 s.
The 50-request mixed test peaked at 0.0467 s. A separate interruption
recovered 422 acknowledged requests and their historical views after
0.363 s. Chromium recorded 36 same-origin requests and no external requests.

A repeat volume run reached 115,998,720 bytes of cgroup peak memory.
Both previous-service byte replay suites passed separately using port
18082, including restart and reimport. The Stage 2 seed 11 quarter switched
services after 30 steps, replayed the last operation and passed audit at
loss 18,397,688 and peak 0.080 s. Frozen Stage 2 and Stage 3 both passed
world_1 and world_2 audit on seed 101 with identical losses of 43,847,805
and 26,421,096 respectively. Stage 3 peaks were 0.1075 and 0.0859 s.


## Full-fleet planner revision

S3-R1, S3-R10–15, S3-R21, S3-R27–31. The compiled solver now handles both
planning policies and spare-capacity checks during import. Full saved plans
need only a direct edge check after the existing eligibility checks.
The solver has a fixed-size bitset for 3,000 releases and up to 30 selected
packages per deployment. Larger inputs use the Python reference. No search
is truncated. The static Go binary is built with module downloads disabled.

The independent test_solver.Compiled.test_exhaustive enumerates all 81
assignments for each of two deployments in 150 generated fleets. It verifies
300 plans, including shared and plain slots, unavailable targets, missing
dependencies, cycles, minimum bundle size, every starting walk and re-import
validation. The invocation in RUN.md mounts only the test source.

The external full-fleet probe uses 300 deployments of 30 packages each,
3,000 Wren releases and 600 advisories. All responses below were HTTP 201.
With sparse dependencies and 200 slots the original revision took 2.244 s
locally. On the revision with the compiled solver, seed 2 measured as follows.

| Graph | Policy | Slots | Request duration in seconds | Upgrades |
|---|---|---|---|---|
| Sparse, consecutive days | Default | 200 each | 0.686, 0.407, 0.198 | 6572 each |
| One requirement | Default | 3 | 0.163 | 290 |
| No requirements | Default | 3 | 0.093 | 290 |
| Dense DAG | Default | 3, 200, 1000 | 0.192, 0.185, 0.123 | 164, 3124, 3124 |
| Dense DAG | Starting | 3, 200, 1000 | 0.171, 0.134, 0.135 | 79, 3091, 3108 |

Dense DAG export and import took 0.0546 and 1.1459 s on the default
service, 0.0361 and 1.2456 s on the starting service. Both imports returned
204. The 180,000-exposure history test measured 0.2143 s for planning,
0.0141 s for the slowest historical page, 0.510 s for import and 1.008 s
to restart. The mixed 50-request test peaked at 0.0303 s.

test_solver.Compiled.test_last_release_bit exercises the final bit of
the 3,000-release set, a simultaneous two-package move, refusal when only
one slot is available and rejection of incomplete or conflicting saved
plans with both full and partial capacity.

### Quarterly regression on the compiled solver

In a paired run of the largest standard quarter both policies passed audit
and the clients reported peaks of 1.5084 s starting and 1.5475 s default.
Separate runs reproduced both losses and passed audit. The maximum row below
uses the separate timing runs. In both of those the slowest ordinary request
was POST /plans. Full-quarter imports returned 204 in 2.615 s starting and
3.531 s default. The paired peaks remain a timing caveat under concurrent
benchmark load.

| Seed | Profile | Starting loss | Default loss | Reduction | Starting peak (s) | Default peak (s) |
|---|---|---:|---:|---:|---:|---:|
| 606 | standard maximum | 1068255233 | 489489409 | 54.2% | 0.5233 | 0.2392 |
| 101 | standard | 216365506 | 94665813 | 56.2% | 0.2044 | 0.2349 |
| 202 | standard | 232641654 | 105251877 | 54.8% | 0.1515 | 0.1822 |
| 303 | standard | 154480194 | 79438311 | 48.6% | 0.1397 | 0.1915 |
| 404 | shared | 447286986 | 134037196 | 70.0% | 0.1534 | 0.2332 |
| 505 | staggered | 253859861 | 50610115 | 80.1% | 0.1698 | 0.1318 |

All twelve runs passed audit with the same losses as the previous revision.
