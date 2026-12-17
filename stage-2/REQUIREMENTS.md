# Exposure Stage 1 verification ledger

Run the commands in RUN.md on a disposable instance. Names below refer to
`test_api.API.test_*` unless qualified. Replay.test_saved_plan in test_policy checks restoration without invoking the planner and rejects inconsistent saved upgrades. The policy checks use
`test_policy.Policy.test_index`. The quarter comparison uses the supplied
Stage 1 simulator as an external black box, with audit after each play.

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
| R37 | validation checks absent and oversized keys. All seven POST operations share key validation. |
| R38 | replay and transfer check caller scope across rotation, refusal replay, path conflict and old requests after time advances. |
| R39 | replay uses reordered JSON and validation reuses a key after errors. kill and transfer cover durability. Pre-key errors do not reserve keys. |
| R40 | history, transfer and volume export replayable history including refusals. The digest covers the parsed base64 payload. Format and integer schema must match exactly. |
| R41 | history checks token history, refusal replay and reopening. transfer rejects invalid formats and digests atomically and restores reordered JSON. volume compares totals after import. The service validates each checksummed event against reconstructed state before replacing live data. |

## Quarter loss

| Seed | Size | Starting | Default | Reduction |
|---|---|---:|---:|---:|
| 101 | default | 60,511,049 | 43,847,805 | 27.5% |
| 202 | default | 87,380,700 | 49,471,857 | 43.4% |
| 303 | default | 62,589,056 | 33,131,174 | 47.1% |
| 404 | 300 deployments, 20 teams, 100 packages, 600 advisories, 180 days | 291,357,951 | 141,150,223 | 51.6% |

These samples measure performance on the same quarter per pair. They do
not imply a guaranteed reduction for every possible input.

## History and skew regression (R3, R4, R5, R32, R41)

The Checker replay scenario builds up to day 179 with daily plans, 300
deployments, seven-day availability and 600 advisories. The skewed case
concentrates 3000 releases in one package with ten ranges per advisory.
The wide case spreads releases over 100 packages. Measurements in seconds
on a 2 vCPU, 3 GiB container include the full HTTP round trip.

| Distribution | Slowest plan | Import | Restart to healthy |
|---|---:|---:|---:|
| Skewed, original 65888fb | 1.503 | 59.47 | 57.27 |
| Skewed, saved plans | 0.362 | 0.77 | 0.94 |
| Wide, saved plans | 0.054 | 1.23 | 1.06 |

The release index shares each version's advisory mask and minimum future
base risk across deployments. Only continuing exposures need individual
overdue adjustments. Replay validates completeness using the intersection
of all later advisory masks. A release or publication invalidates that
package's cached eligibility.
