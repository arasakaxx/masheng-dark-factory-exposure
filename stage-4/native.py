"""Translate ordered releases and the current fleet to compact integer indices."""
from bisect import bisect_left
import json
from pathlib import Path
import subprocess

from fleet import check, package, version, weight

MAX_SCORE = 10**300
BINARY = Path(__file__).resolve().with_name('solver')


def supported(f):
    # Larger out-of-contract inputs use the arbitrary-width Python solver.
    return (BINARY.is_file() and sum(map(len,f.releases.values())) <= 3000
            and all(len(r) <= 30 for r in f.running.values()))


def plan(f, day, slots, starting=False, saved=None):
    packages = sorted(f.releases)
    ids = {p:i for i,p in enumerate(packages)}
    numbers = {p:sorted(f.releases[p]) for p in packages}
    positions = {p:{v:i for i,v in enumerate(vs)} for p,vs in numbers.items()}
    specs = [[len(numbers[p]),int(p[0]=='plain')] for p in packages]
    rules = []
    for (p,k),edges in f.requires.items():
        for q,lo,hi in edges:
            vs = numbers.get(q,())
            rules.append((ids[p],positions[p][k],ids.get(q,-1),
                          bisect_left(vs,lo) if lo else 0,
                          bisect_left(vs,hi) if hi else len(vs)))
    banned = [(ids[p],positions[p][k]) for p,k in f.yanked]
    fleet, names, ranked, gains, spans = [], [], [], [[]], []
    indices, memo, advisories = {}, {}, {}
    for d in sorted(f.running):
        running = f.running[d]
        if not running or not f.available(d,day):
            continue
        i = len(names)
        names.append(d)
        grouped = {}
        for aid,due in f.deadlines(d,day):
            grouped.setdefault(package(f.ads[aid]),{})[aid] = due
        criticality = f.deps[d]['criticality']
        gap = f.gap(d,day)
        installed = []
        for j,(p,v) in enumerate(running.items()):
            pos = positions[p][version(v,p[0])]
            gid = 0
            if p in grouped and pos+1 < len(numbers[p]):
                if p not in indices:
                    indices[p] = f.index(p)
                idx = indices[p]
                deadlines = grouped[p]
                if starting:
                    for aid,due in deadlines.items():
                        if aid not in advisories:
                            advisories[aid] = len(spans)
                            spans.append(idx.spans[aid])
                        ranked.append((-criticality*weight(f.ads[aid],due,day),i,aid,j,advisories[aid]))
                else:
                    key = (p,pos,frozenset(deadlines)) if saved is not None else (p,pos,gap,frozenset(deadlines.items()))
                    if key not in memo and saved is not None:
                        memo[key] = len(gains)
                        gains.append([(0,k) for k in idx.allowed if k>pos and sum(idx.bits[a] for a in deadlines) & ~idx.mask[k]])
                    if key not in memo:
                        memo[key] = len(gains)
                        # Only relative benefit matters. Keep arbitrarily large
                        # calendar gaps representable in the native scorer.
                        gains.append([(max(-MAX_SCORE,min(g,MAX_SCORE)),k)
                                      for g,k in idx.gains(v,deadlines,day,gap,all_versions=True)])
                    gid = memo[key]
            installed.append((ids[p],pos,gid,criticality))
        fleet.append(installed)
    if not fleet:
        return []
    order = [(i,j,a) for _,i,_,j,a in sorted(ranked)]
    fixed = []
    if saved:
        by_name = {d:i for i,d in enumerate(names)}
        for u in saved:
            p = package(u)
            fixed.append((by_name[u['deployment_id']],ids[p],positions[p][version(u['version'],p[0])]))
    data = dict(packages=specs,rules=rules,banned=banned,fleet=fleet,gains=gains,
                order=order,spans=spans,slots=slots,starting=starting,
                verify=saved is not None,fixed=fixed)
    raw = subprocess.check_output([BINARY],input=json.dumps(data,separators=(',',':')).encode())
    moves = json.loads(raw)
    check(moves is not None)
    return [dict(deployment_id=names[i], ecosystem=packages[p][0], package=packages[p][1],
                 version=f.releases[packages[p]][numbers[packages[p]][v]]) for i,p,v in moves]
