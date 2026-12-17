# Masheng Dark Factory — Starfield Buildathon 2026 (`exposure`)

**Team**: `masheng` (Howard Lee)  
**Track**: `exposure` (Stages 1–4 complete and frozen)  
**Active Delivery Time**: `5h 03m` across four per-stage Band rooms (`0` human interventions after initial stage dispatch)  
**Factory Architecture**: 4-seat, 2-vendor, 4-model dark factory (`Planner`: `claude-fable-5-2`, `Builder`: `gpt-6.3-astra`, `Checker`: `claude-opus-5-5`, `Packager`: `claude-haiku-5-5`)

> Full factory design, setup instructions, design trade-offs, measured costs, and defect-recovery evidence are documented in **[`FACTORY.md`](./FACTORY.md)**.

---

## Repository Layout

```text
.
├── README.md          # Overview, stage summary, and reproduction commands
├── FACTORY.md         # Complete factory architecture, setup guide, costs, and recovery log
├── LICENSE            # MIT License
├── mandates/          # Generic seat mandates (planner, builder, checker, packager)
├── room-1.json        # Unmodified Band full-session transcript — Stage 1
├── room-2.json        # Unmodified Band full-session transcript — Stage 2
├── room-3.json        # Unmodified Band full-session transcript — Stage 3
├── room-4.json        # Unmodified Band full-session transcript — Stage 4
├── usage.json         # Official token accounting across all 16 seat sessions (4 stages × 4 seats)
├── stage-1/           # Frozen Stage 1 service (commit 9d2e0a9)
├── stage-2/           # Frozen Stage 2 service + browser operations dashboard (commit 7ba37d1)
├── stage-3/           # Frozen Stage 3 service + compiled Go dependency solver (commit d1d9220)
└── stage-4/           # Frozen Stage 4 service (amendments, late scans, acceptances) (commit 5c390a0)
```

---

## Stage Completion Summary

| Stage | Folder | Frozen Commit | Active Time | Isolated Harness | Key Adversarial Catch Fixed by Band |
| :--- | :--- | :--- | ---: | :--- | :--- |
| **1** | [`stage-1/`](./stage-1/) | `9d2e0a9` | `66.5 min` | `claimed stage: 1` | Skewed-data import `61s → 0.89s`, plan `1.8s → 0.52s`, restart `55s → 1.14s` |
| **2** | [`stage-2/`](./stage-2/) | `7ba37d1` | `62.5 min` | `claimed stage: 2` | Dashboard Refresh lock + stale filter cache; broken `RUN.md` reset command |
| **3** | [`stage-3/`](./stage-3/) | `d1d9220` | `99.8 min` | `claimed stage: 3` | Max-volume dependency plan `1.81s → 0.12s` via compiled Go bitset solver |
| **4** | [`stage-4/`](./stage-4/) | `5c390a0` | `74.8 min` | `claimed stage: 4` | `POST /acceptances` validation order (`404` vs. `Idempotency-Key` / `stale_time`) |

---

## Quick Verification & Reproduction

From a checkout of the official `starfield-buildathon-2026` kickoff repository (with Python 3.12 `.venv` and Docker running):

```sh
# 1. Offline gate validation (layout, mandates, room-1..4.json, @handle exchanges, credentials)
python -m harness check /path/to/this-repo --track exposure

# 2. Isolated container grading across all four stage folders (no outbound network, 2 vCPU, 3 GiB RAM)
python -m harness run --track exposure --repo /path/to/this-repo --all --mode isolated
```

To build and inspect the Stage 4 service and operations dashboard manually, follow [`stage-4/RUN.md`](./stage-4/RUN.md):

```sh
cd stage-4
docker build -t exposure-stage-4 .
docker run --rm -p 8080:8080 -e PORT=8080 exposure-stage-4
# Open http://127.0.0.1:8080/ in a browser
```
