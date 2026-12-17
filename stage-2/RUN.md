# Exposure Stage 1

Run this command from this directory with Docker installed.

```sh
docker build -t exposure . && docker run --name exposure -d -e PORT=8080 -p 127.0.0.1:18080:8080 exposure
```

Check readiness with `curl http://127.0.0.1:18080/health`. Initialize with
`POST /_test/reset`. State is in /app/events on the container writable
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
python3 -B test_api.py
LOAD_TEST=1 python3 -B -m unittest -v test_api.API.test_volume
```

For the kill test, free port 18080 first. The following commands start and
remove the exact disposable container the test kills and restarts.

```sh
docker run -d --name exp-s1-b-cand --cpus 2 --memory 3g -e PORT=8080 -p 127.0.0.1:18080:8080 exposure
curl --retry 6 --retry-all-errors --retry-connrefused http://127.0.0.1:18080/health
KILL_TEST=1 python3 -B -m unittest -v test_api.API.test_kill
docker rm -f exp-s1-b-cand
```

## Storage and policy

A synchronized append log records the original reset and each first keyed
operation, including refusals and the policy in force. Successful plans
include their selected upgrades. Restore checks the recorded day, slots,
windows, versions, unique pairs and completeness without reevaluating the
ranking. Older records without saved choices still use the original policy. Replaying this ordered
history reconstructs exposures (including their close transitions), plans,
token history and response bytes. Only the latest incomplete line can be
discarded on startup. Replacements use a synced temporary file and rename.
Snapshots encode the same history with zlib, base64 and SHA-256. Treat exports
as sensitive because reset and token requests are recoverable.

The default policy estimates the risk avoided through the next maintenance
window, multiplying expected exploitation cost by the exact number of
ordinary and overdue days. Likelihood is treated as a per-mille probability
over this interval. For each pair, compare every newer release that closes
an exposure, charging for newly opened ones too. Prefer the latest version
on equal benefit, then allocate slots by criticality times net benefit.
