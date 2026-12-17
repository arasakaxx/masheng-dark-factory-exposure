# Exposure Stage 4

Run this command from this directory with Docker installed.

```sh
docker build -t exposure . && docker run --name exposure -d -e PORT=8080 -p 127.0.0.1:18080:8080 exposure
```

Check readiness with `curl http://127.0.0.1:18080/health`. Once healthy,
initialize a disposable instance with the following example. **Reset
replaces all existing state.** The tokens below are local test values.

```sh
curl -sS -o /dev/null -w 'reset=%{http_code}\n' \
  -H 'Content-Type: application/json' \
  -d '{
    "teams": [{"team_id":"t1","token":"team-x"}],
    "deployments": [{"deployment_id":"d1","team_id":"t1","criticality":3,"windows":[0,3]}],
    "feed_token":"feed-x","scanner_token":"scan-x","ops_token":"ops-x"
  }' http://127.0.0.1:18080/_test/reset
```

Expect `reset=204`. Open http://127.0.0.1:18080/dashboard, enter `ops-x`
and select **Open fleet**. The new fleet starts on day 0 with no exposures.

State is in /app/events on the container writable
layer. Use `docker restart exposure` to retain it. Removing the container
discards it. The image uses the Python and Go standard libraries. Docker compiles
the planner from solver.go with module downloads disabled, then copies the
static binary into the Python image. No runtime
network access beyond inbound HTTP is required.

To measure §14 separately, run a second container.

```sh
docker run --name exposure-base -d -e PORT=8080 -e PLAN_POLICY=starting -p 127.0.0.1:18081:8080 exposure
```

## Tests

Tests require Python 3.10+ on the host and overwrite the selected instance.
Use a disposable container. Set TEST_PORT to change the default 18080.

```sh
python3 -B -m unittest -v test_policy
python3 -B -m unittest -v test_api test_stage2
LOAD_TEST=1 python3 -B -m unittest -v test_api.API.test_volume
```

For the kill test, free port 18080 first. The following commands start and
remove the exact disposable container the test kills and restarts.

```sh
docker run -d --name exp-s4-b-cand --cpus 2 --memory 3g -e PORT=8080 -p 127.0.0.1:18080:8080 exposure
curl --retry 6 --retry-all-errors --retry-connrefused http://127.0.0.1:18080/health
KILL_TEST=1 python3 -B -m unittest -v test_api.API.test_kill test_stage2.Protocol.test_restart
docker rm -f exp-s4-b-cand
```

For browser checks use a host Python with Playwright and its Chromium
installed. Run `python3 -B test_dashboard.py`. The test resets the service.
For migration checks start the Stage 1 image on port 18082 and the
disposable candidate as exp-s4-b-cand on 18080 as above. Run
`UPGRADE_TEST=1 python3 -B -m unittest -v test_stage2.Upgrade` with
httpx installed. This resets both services and kills and restarts the candidate.
Run the protocol checks on the baseline with
`TEST_PORT=18081 python3 -B -m unittest -v test_stage2.Protocol`.

## Storage and policy

A synchronized append log records the original reset and each first keyed
operation, including refusals and the policy in force. Successful plans
include their selected upgrades. Restore checks the recorded day, slots,
windows, versions, unique pairs and completeness without reevaluating the
ranking. Schema 2 records a boundary after a schema 1 history. Before that
boundary, responses use the original wire shape. All internal package
identities include the ecosystem, defaulting to plain. Replaying this ordered
history reconstructs exposures (including their close transitions), plans,
token history and response bytes. Only the latest incomplete line can be
discarded on startup. Replacements use a synced temporary file and rename.
Snapshots encode the same history with zlib, base64 and SHA-256. Treat exports
as sensitive because reset and token requests are recoverable.

The default policy estimates the risk avoided through the next maintenance
window, multiplying expected exploitation cost by the exact number of
ordinary and overdue days. Likelihood is treated as a per-mille probability
over this interval. Known freezes extend the gap to the next eligible day. For each pair, compare every newer release that closes
an exposure, charging for newly opened ones too. Equivalent advisory sets
use the newest allowed release. For non-plain packages a single slot earns
the summed positive benefit across deployments. Process bundles by that
benefit, weighted by criticality, skipping pairs already assigned. Use
remaining capacity for required fixes even when the estimated gain is low.
The starting policy walks the complete daily weight order and searches
for the oldest eligible fix, restricting choices to selected shared targets
once the slot budget runs out.

## Stage 3

Schema 3 appends a second boundary. Import from either previous service
sets the earliest readable day to the day at that boundary. This survives
another export and restore. Native histories start at day zero. Historical
reads use the last deployment snapshot on or before the requested day.
Snapshots share immutable scan data, graph roots and unchanged opening-day
maps. A new day copies a deployment’s opening-day map on the first mutation.
Advisory exploit dates are compared to the requested day.

For releases with dependencies, the default mode estimates benefit for each
compatible target using the same risk model above, divided by the number of
moves in a feasible bundle. The scoring pass considers up to three paid
slots per bundle, following the size of the example in the specification.
It ranks shared targets by combined benefit and
checks compatibility again against committed choices. A final exhaustive
pass uses the entire remaining slot budget, including larger bundles. With no requirements, the earlier
algorithm remains applicable.

Starting mode walks exposures in descending weight order with deployment
and advisory ids as ascending tie breaks. It repeats whole single-upgrade
walks until stuck, adds a minimum-size bundle for the first fixable exposure
and restarts. Equal-size bundles use the first encountered solution, trying
oldest target first and then the most constrained required package first
(ties follow the order of packages in the scan).
Supporting versions are tried oldest first.

Run the Stage 3 tests on the disposable candidate.

```sh
python3 -B -m unittest -v test_stage3
KILL_TEST=1 LOAD_TEST=1 python3 -B -m unittest -v test_stage3.Stage3.test_recovery test_stage3.Stage3.test_history_volume
MIGRATE_TEST=1 python3 -B -m unittest -v test_stage3.Stage3.test_migration
TEST_PORT=18081 python3 -B -m unittest -v test_stage3
```

The kill and volume command uses the named candidate from the kill test
above. The migration command requires httpx and a disposable Stage 2
service on port 18082. The older UPGRADE_TEST command uses Stage 1 on that
port. Stop the baseline while running either migration.

## Compiled solver verification

From this folder, run the exhaustive reference check against the image.
It tests both strategies and revalidates their saved plans.

```sh
docker run --rm --network none -v "$PWD/test_solver.py:/app/test_solver.py:ro" exposure python -B -m unittest -v test_solver
```

The service sends a compact snapshot to the local solver over standard
input. Each release gets one bit in a global set of up to 3,000 releases.
Moving a package removes incompatible versions in both directions, including
rules on the upgraded package. If a running version becomes incompatible,
the solver searches every permissible replacement for that package.
The starting policy skips a deployment on later single-upgrade walks until
its own choices change. A shared target added elsewhere consumes the very
slot it saves, so this cannot make an earlier rejected choice affordable.
The Python implementation remains available for source-only checks without
the compiled helper and for inputs beyond the stated size limits.

## Stage 4

Schema 4 adds a boundary for the oldest permitted scan and knowledge day.
The existing schema 3 boundary still governs historical reads. A request's
position in the log breaks ties within a day. A late scan rewrites snapshots
of one deployment over at most 14 days. For each affected date the server
retains the previous snapshot once per receipt day. A historical read
selects the first replacement strictly after the knowledge cutoff and uses
its saved predecessor, or the latest state if none exists. The service
stores opening days and computes deadlines using the revision on the day
read. It checks both discovery day and effective day for exploitation.
Acceptance intervals use a prefix maximum of expiry dates per pair.

The default and starting policies both exclude accepted exposures from
their lists of required fixes. A failed upgrade needs no special signal.
Plans never install packages, so an unconfirmed upgrade can be selected
again at a later window. The original risk model still ranks joint fixes
and the last pass still searches for any required feasible extension.

Use the named disposable candidate above for these additional tests.
The last command needs a disposable Stage 3 instance on port 18082 and
httpx. The volume check also invokes Docker to report memory.

```sh
python3 -B -m unittest -v test_stage4
KILL_TEST=1 LOAD_TEST=1 python3 -B -m unittest -v test_stage4.Revisions.test_crash test_stage4.Revisions.test_volume
UPGRADE_3=1 python3 -B -m unittest -v test_stage4.Revisions.test_upgrade
```
