# Exposure Stage 2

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
discards it. The service uses only the Python standard library. No runtime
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
docker run -d --name exp-s2-b-cand --cpus 2 --memory 3g -e PORT=8080 -p 127.0.0.1:18080:8080 exposure
curl --retry 6 --retry-all-errors --retry-connrefused http://127.0.0.1:18080/health
KILL_TEST=1 python3 -B -m unittest -v test_api.API.test_kill test_stage2.Protocol.test_restart
docker rm -f exp-s2-b-cand
```

For browser checks use a host Python with Playwright and its Chromium
installed. Run `python3 -B test_dashboard.py`. The test resets the service.
For migration checks start the previous image on port 18082 and the
disposable candidate as exp-s2-b-cand on 18080 as above. Run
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
