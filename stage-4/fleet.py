"""Deterministic transitions. The HTTP layer serializes calls to Fleet."""
import re
from bisect import bisect_left, bisect_right
from versions import version, ECOSYSTEMS

ID = re.compile(r'[A-Za-z0-9_.:-]{1,64}')
PACKAGE = re.compile(r'[a-z0-9][a-z0-9-]{0,63}')


def check(ok):
    if not ok:
        raise ValueError()


def fields(obj, names):
    check(type(obj) is dict and obj.keys() == set(names.split()))


def string(s, pattern=None):
    check(type(s) is str and s and (not pattern or pattern.fullmatch(s)))
    s.encode()
    return s


def package(b):
    return b.get('ecosystem', 'plain'), b['package']


def package_fields(b, names):
    fields(b, names + (' ecosystem' if 'ecosystem' in b else ''))
    eco, name = package(b)
    check(eco in ECOSYSTEMS)
    string(name, PACKAGE)
    return eco


def integer(n, low=0, high=None):
    check(type(n) is int and low <= n and (high is None or n <= high))
    return n


def items(xs):
    check(type(xs) is list)
    return xs


def settings(b):
    if 'criticality' in b:
        integer(b['criticality'], 1, 5)
    if 'windows' in b:
        w = items(b['windows'])
        check(w and len({integer(x, 0, 6) for x in w}) == len(w))


def bounds(r, eco):
    fields(r, 'introduced fixed')
    lo, hi = r['introduced'], r['fixed']
    if lo is not None:
        version(lo, eco)
    if hi is not None:
        version(hi, eco)
        check(lo is None or version(lo, eco) < version(hi, eco))
    return version(lo, eco) if lo else None, version(hi, eco) if hi else None


def exploited(a, day):
    return a['exploited_day'] is not None and a['exploited_day'] <= day


def validate(op, b):
    check(type(b) is dict)
    integer(b['day'])
    if op == 'tokens':
        if 'role' in b:
            fields(b, 'day role token')
            check(b['role'] in ('feed', 'scanner'))
        else:
            fields(b, 'day team_id token')
            string(b['team_id'], ID)
        string(b['token'])
    elif op == 'changes':
        check(2 <= len(b) and b.keys() <= {'day', 'criticality', 'windows'})
        settings(b)
    elif op == 'plans':
        fields(b, 'day slots')
        integer(b['slots'], 0, 1000)
    elif op == 'exploited':
        fields(b, 'day')
    elif op == 'freezes':
        fields(b, 'day deployment_id from until')
        string(b['deployment_id'], ID)
        integer(b['from'], b['day'])
        integer(b['until'], b['from'])
    elif op == 'advisories':
        eco = package_fields(b, 'day advisory_id package severity likelihood ranges')
        string(b['advisory_id'], ID)
        integer(b['severity'], 0, 100)
        integer(b['likelihood'], 0, 1000)
        check(1 <= len(items(b['ranges'])) <= 10)
        for r in b['ranges']:
            bounds(r, eco)
    elif op == 'releases':
        eco = package_fields(b, 'day package version' + (' requires' if 'requires' in b else ''))
        version(b['version'], eco)
        seen = {b['package']}
        check(len(items(b.get('requires', []))) <= 10)
        for req in b.get('requires', []):
            fields(req, 'package range')
            name = string(req['package'], PACKAGE)
            check(name not in seen)
            seen.add(name)
            bounds(req['range'], eco)
    else:
        seen = set()
        if op == 'scans':
            fields(b, 'day packages')
        for item in items(b['packages']) if op == 'scans' else [b]:
            eco = package_fields(item, 'package version' if op == 'scans' else 'day package version')
            p = package(item)
            check(p not in seen)
            seen.add(p)
            version(item['version'], eco)


def error(code, status=409):
    return status, dict(error=dict(code=code, message=code.replace('_', ' ')))


def deadline(a):
    s = a['severity']
    return 7 if s >= 90 else 30 if s >= 70 else 90 if s >= 40 else 180


def affected(a, v):
    eco = a.get('ecosystem', 'plain')
    current = version(v, eco)
    return any((r['introduced'] is None or version(r['introduced'], eco) <= current)
               and (r['fixed'] is None or current < version(r['fixed'], eco))
               for r in a['ranges'])


def weight(a, due, day):
    return a['severity'] * (10 if exploited(a, day) else 1) * (5 if day > due else 1)


class Fleet:
    def __init__(self, reset):
        fields(reset, 'teams deployments feed_token scanner_token ops_token')
        self.tokens = {role: string(reset[role + '_token']) for role in ('ops', 'feed', 'scanner')}
        for t in items(reset['teams']):
            fields(t, 'team_id token')
            caller = 'team/' + string(t['team_id'], ID)
            check(caller not in self.tokens)
            self.tokens[caller] = string(t['token'])
        self.auth = {v: k for k, v in self.tokens.items()}
        check(len(self.tokens) == len(self.auth))
        self.used = set(self.auth)
        self.deps = {}
        for d in items(reset['deployments']):
            fields(d, 'deployment_id team_id criticality windows')
            did = string(d['deployment_id'], ID)
            check(did not in self.deps and 'team/' + string(d['team_id'], ID) in self.tokens)
            settings(d)
            self.deps[did] = dict(d, packages=[], last_scan_day=None)
        self.day = 0
        self.planned = None
        self.releases = {}
        self.yanked = set()
        self.freezes = {d: [] for d in self.deps}
        self.ads = {}
        self.by_package = {}
        self.replay_index = {}
        self.running = {d: {} for d in self.deps}
        self.open = {d: {} for d in self.deps}
        self.keys = {}
        self.summary_cache = None
        self.requires = {}
        self.via = {d: {} for d in self.deps}
        self.floor = 0
        self.history = {d: {} for d in self.deps}
        self.days = {d: [] for d in self.deps}
        for d in self.deps:
            self.remember(d, 0)

    def remember(self, d, day):
        if self.days[d] and self.days[d][-1] == day:
            self.days[d].pop()
        self.days[d].append(day)
        self.history[d][day] = (self.deps[d].copy(), self.running[d], self.via[d], self.open[d])

    def writable(self, d, day):
        if self.days[d][-1] != day:
            self.open[d] = self.open[d].copy()
            self.remember(d, day)
        return self.open[d]

    def as_of(self, q):
        if 'as_of' not in q:
            return self.day
        value = q['as_of']
        check(re.fullmatch('[0-9]+', value))
        return integer(int(value.lstrip('0') or '0'), self.floor, self.day)

    def at(self, d, day):
        days = self.days[d]
        return self.history[d][days[bisect_right(days, day)-1]]

    def roots(self, packages):
        graph = {p: {q for q, _, _ in self.requires.get((p, version(v,p[0])), ())
                     if q in packages} for p,v in packages.items()}
        result = {p: [] for p in graph}
        for root in sorted(set(graph).difference(*graph.values())):
            pending, visited = [root], set()
            while pending:
                p = pending.pop()
                if p not in visited:
                    visited.add(p)
                    result[p].append(root[1])
                    pending.extend(graph[p])
        return result

    def visible(self, caller, did):
        return did in self.deps and (caller == 'ops' or caller == 'team/' + self.deps[did]['team_id'])

    def transition(self, op, ident, b, starting, caller):
        day = b['day']
        if day < self.day:
            return error('stale_time')
        if op == 'tokens':
            caller = b['role'] if 'role' in b else 'team/' + b['team_id']
            if caller not in self.tokens:
                return error('not_found', 404)
            token = b['token']
            if token in self.used:
                return error('token_taken')
            del self.auth[self.tokens[caller]]
            self.used.add(token)
            self.auth[token] = caller
            self.tokens[caller] = token
            return 200, dict(token={k: v for k, v in b.items() if k != 'token'})
        if op == 'freezes':
            d = b['deployment_id']
            if not self.visible(caller, d):
                return error('not_found', 404)
            self.freezes[d].append((b['from'], b['until']))
            self.freezes[d].sort()
            return 201, dict(freeze=b)
        if op in ('releases', 'yanks'):
            p = package(b)
            key = version(b['version'], p[0])
            vs = self.releases.get(p, {})
            if op == 'yanks':
                if key not in vs:
                    return error('unknown_release')
                if (p, key) in self.yanked:
                    return error('already_yanked')
                self.yanked.add((p, key))
                self.replay_index.pop(p, None)
                return 200, dict(yank=dict(b, ecosystem=p[0], version=vs[key]))
            if key in vs:
                return error('already_released')
            self.releases.setdefault(p, {})[key] = b['version']
            self.replay_index.pop(p, None)
            reqs = b.get('requires', [])
            if reqs:
                self.requires[p,key] = tuple(((p[0],r['package']), *bounds(r['range'],p[0]))
                                             for r in reqs)
            return 201, dict(release=dict(b, ecosystem=p[0], requires=reqs))
        if op == 'advisories':
            aid, p = b['advisory_id'], package(b)
            if aid in self.ads:
                return error('already_exists')
            a = dict(b, ecosystem=p[0], published_day=day, exploited_day=None)
            del a['day']
            self.ads[aid] = a
            self.by_package.setdefault(p, {})[aid] = a
            self.replay_index.pop(p, None)
            for d, packages in self.running.items():
                if p in packages and affected(a, packages[p]):
                    self.writable(d, day)[aid] = day + deadline(a)
            return 201, dict(advisory=a)
        if op == 'exploited':
            a = self.ads[ident]
            if a['exploited_day'] is not None:
                return error('already_exploited')
            a['exploited_day'] = day
            return 200, dict(advisory=a)
        if op == 'plans':
            if self.planned == day:
                return error('already_planned')
            upgrades = self.plan(day, b['slots'], starting)
            self.planned = day
            return 201, dict(plan=dict(b, upgrades=upgrades))
        dep = self.deps[ident]
        if op == 'changes':
            self.writable(ident, day)
            dep.update({k: v for k, v in b.items() if k != 'day'})
        else:
            packages = {package(i): i['version'] for i in b['packages']}
            if any(version(v, p[0]) not in self.releases.get(p, ()) for p, v in packages.items()):
                return error('unknown_release')
            old = self.running[ident]
            active = self.writable(ident, day)
            for p in old.keys() | packages.keys():
                if old.get(p) == packages.get(p):
                    continue
                for aid, a in self.by_package.get(p, {}).items():
                    if p in packages and affected(a, packages[p]):
                        active.setdefault(aid, day + deadline(a))
                    else:
                        active.pop(aid, None)
            self.running[ident] = packages
            self.via[ident] = self.roots(packages)
            dep.update(last_scan_day=day, packages=[dict(ecosystem=e, package=n, version=packages[e,n])
                                                      for e,n in sorted(packages)])
        self.remember(ident, day)
        return 200, dict(deployment=dep)

    def exposures(self, caller, q):
        did = q.get('deployment_id')
        if did is not None and not self.visible(caller, did):
            return error('not_found', 404)
        eco = q.get('ecosystem')
        limit = q.get('limit', '100')
        check(re.fullmatch('[0-9]+', limit))
        limit = integer(int(limit), 1, 500)
        after = ('', '')
        if 'after' in q:
            after = tuple(q['after'].split('/'))
            check(len(after) == 2 and all(ID.fullmatch(i) for i in after))
        check(eco is None or eco in ECOSYSTEMS)
        day = self.as_of(q)
        rows = []
        for d in [did] if did else sorted(self.deps):
            if d < after[0] or not self.visible(caller, d):
                continue
            _, running, via, active = self.at(d, day)
            for aid in sorted(active):
                if (d, aid) <= after:
                    continue
                if eco and self.ads[aid]['ecosystem'] != eco:
                    continue
                if len(rows) == limit:
                    return 200, dict(exposures=rows, has_more=True)
                due = active[aid]
                a = self.ads[aid]
                p = package(a)
                rows.append(dict(deployment_id=d, advisory_id=aid, ecosystem=p[0], package=p[1],
                                 version=running[p], via=via[p], opened_day=due-deadline(a),
                                 fix_by=due, exploited=exploited(a, day),
                                 overdue=day > due))
        return 200, dict(exposures=rows, has_more=False)

    def summary(self, day):
        if self.summary_cache is None or self.summary_cache['day'] != day:
            count = late = flagged = risk = 0
            for d in self.deps:
                dep, _, _, active = self.at(d, day)
                c = dep['criticality']
                count += len(active)
                for aid, due in active.items():
                    a = self.ads[aid]
                    late += day > due
                    flagged += exploited(a, day)
                    risk += c * weight(a, due, day)
            self.summary_cache = dict(day=day, open_exposures=count, overdue=late,
                                      exploited_open=flagged, risk=risk)
        return self.summary_cache

    def available(self, d, day):
        return day % 7 in self.deps[d]['windows'] and not any(
            start <= day <= end for start, end in self.freezes[d])

    def gap(self, d, day):
        def next_window(t):
            return t + min((w-t) % 7 for w in self.deps[d]['windows'])
        nxt = next_window(day+1)
        for start, end in self.freezes[d]:
            if start > nxt:
                break
            if nxt <= end:
                nxt = next_window(end+1)
        return nxt-day

    def index(self, p):
        return ReleaseIndex(self.releases[p].values(), self.by_package[p], p, self.yanked)

    def check_edges(self, upgrades):
        from planning import holds
        changes = {}
        for u in upgrades:
            p = package(u)
            changes.setdefault(u['deployment_id'], {})[p] = version(u['version'],p[0])
        for d,moved in changes.items():
            final = {p:version(v,p[0]) for p,v in self.running[d].items()}
            final.update(moved)
            for p,v in final.items():
                for q,lo,hi in self.requires.get((p,v),()):
                    if p in moved or q in moved:
                        check(holds(final.get(q),lo,hi))

    def accept_saved_plan(self, body, upgrades):
        day = body['day']
        check(day >= self.day and day != self.planned)
        seen, slots = set(), set()
        for u in items(upgrades):
            fields(u, 'deployment_id ecosystem package version')
            d, p, v = u['deployment_id'], package(u), u['version']
            check(self.available(d, day) and (d, p) not in seen)
            k = version(v, p[0])
            check(self.releases[p][k] == v and (p,k) not in self.yanked)
            check(k > version(self.running[d][p], p[0]))
            seen.add((d,p))
            slots.add((p, d if p[0] == 'plain' else k))
        check(len(slots) <= body['slots'])
        if self.requires:
            # Full plans need only a final-state edge check. Avoid rebuilding
            # a planning problem for every such day during import and restart.
            if len(slots) == body['slots']:
                self.check_edges(upgrades)
                self.planned = day
                return
            import native
            if native.supported(self):
                native.plan(self,day,body['slots'],saved=upgrades)
            else:
                from planning import Planner
                Planner(self,day,body['slots']).validate(upgrades)
        elif len(slots) < body['slots']:
            for d, packages in self.running.items():
                if not self.available(d, day):
                    continue
                for p, current in packages.items():
                    if p not in self.by_package or (d,p) in seen:
                        continue
                    if p not in self.replay_index:
                        self.replay_index[p] = self.index(p).fixable()
                    check(version(current,p[0]) not in self.replay_index[p])
        self.planned = day

    def plan(self, day, slots, starting):
        if not slots:
            return []
        if self.requires:
            import native
            if native.supported(self):
                return native.plan(self,day,slots,starting)
            from planning import Planner
            return Planner(self,day,slots).run(starting)
        indices, memo, bundles = {}, {}, {}
        ranked = []
        for d, active in self.open.items():
            if not active or not self.available(d, day):
                continue
            gap = self.gap(d, day)
            groups = {}
            for aid, due in active.items():
                p = package(self.ads[aid])
                groups.setdefault(p, {})[aid] = due
            for p, deadlines in groups.items():
                if p not in indices:
                    indices[p] = self.index(p)
                idx = indices[p]
                current = self.running[d][p]
                criticality = self.deps[d]['criticality']
                if starting:
                    for aid, due in deadlines.items():
                        ranked.append((-criticality*weight(self.ads[aid],due,day),d,aid,p))
                    continue
                key = p, current, gap, frozenset(deadlines.items())
                if key not in memo:
                    memo[key] = idx.gains(current, deadlines, day, gap)
                for gain, j in memo[key]:
                    group = (p, j, d if p[0]=='plain' else '')
                    bundles.setdefault(group, []).append((gain*criticality,d))

        def upgrade(d, p, j):
            return dict(deployment_id=d, ecosystem=p[0], package=p[1], version=indices[p].versions[j])

        result, used, chosen = [], set(), {}
        if starting:
            for _, d, aid, p in sorted(ranked):
                if (d,p) in used:
                    continue
                idx = indices[p]
                options = idx.allowed if slots else chosen.get(p, ())
                first = idx.positions[version(self.running[d][p], p[0])]
                j = idx.oldest_fix(aid, first, options)
                if j is None:
                    continue
                result.append(upgrade(d,p,j))
                used.add((d,p))
                if p[0]=='plain':
                    slots -= 1
                elif j not in chosen.setdefault(p, []):
                    chosen[p].append(j)
                    chosen[p].sort()
                    slots -= 1
            return result

        # Rank shared targets by combined positive savings. Defer costly
        # upgrades until every beneficial choice has had a chance to fit.
        order = []
        for group, members in bundles.items():
            p,j,d = group
            score = sum(max(0,g) for g,_ in members) or max(g for g,_ in members)
            order.append((-score,d,p,-j))
        order.sort()
        selected = set()
        for mandatory in (False, True):
            for _, owner, p, neg in order:
                j = -neg
                group = p,j,owner
                for gain,d in bundles[group]:
                    if (d,p) in used or (gain <= 0 and not mandatory):
                        continue
                    if group not in selected:
                        if not slots:
                            continue
                        selected.add(group)
                        slots -= 1
                    elif mandatory and not slots:
                        continue
                    used.add((d,p))
                    result.append(upgrade(d,p,j))
            if not slots:
                break
        return result


class ReleaseIndex:
    """Merge each advisory's ranges in release-index space once per plan."""
    def __init__(self, releases, ads, p=('plain',''), yanked=()):
        eco = self.eco = p[0]
        self.ads = ads
        self.versions = sorted(releases, key=lambda v: version(v,eco))
        self.numbers = [version(v,eco) for v in self.versions]
        self.positions = {v:j for j,v in enumerate(self.numbers)}
        self.allowed = [j for j,v in enumerate(self.numbers) if (p,v) not in yanked]
        self.spans = {}
        self.daily = {}
        next_bit = 1
        # Base cost excludes overdue penalties.
        delta = [0] * (len(releases)+1)
        toggles = [0] * len(delta)
        for i, a in ads.items():
            intervals = []
            for r in a['ranges']:
                lo, hi = r['introduced'], r['fixed']
                left = bisect_left(self.numbers, version(lo, eco)) if lo else 0
                right = bisect_left(self.numbers, version(hi, eco)) if hi else len(releases)
                if left < right:
                    intervals.append((left, right))
            merged = []
            for left, right in sorted(intervals):
                if merged and left <= merged[-1][1]:
                    left, right = merged[-1][0], max(right, merged.pop()[1])
                merged.append((left, right))
            self.spans[i] = merged
            factor = 10000 if a['exploited_day'] is not None else 1000 + 9*a['likelihood']
            self.daily[i] = a['severity'] * factor
            bit = next_bit
            next_bit <<= 1
            for left, right in merged:
                delta[left] += self.daily[i]
                delta[right] -= self.daily[i]
                toggles[left] ^= bit
                toggles[right] ^= bit
        self.base = []
        self.mask = []
        cost = mask = 0
        for j in range(len(releases)):
            cost += delta[j]
            mask ^= toggles[j]
            self.base.append(cost)
            self.mask.append(mask)
        # The newest allowed release with a given affected set dominates
        # older ones for this decision, including for shared slots.
        self.targets = sorted({self.mask[j]: j for j in self.allowed}.values())

    def oldest_fix(self, aid, current, options):
        """Skip entire affected intervals, even when releases are yanked."""
        i = bisect_right(options, current)
        for left, right in self.spans[aid]:
            if i == len(options) or options[i] < left:
                break
            if options[i] < right:
                i = bisect_left(options, right, i)
        return options[i] if i < len(options) else None

    def fixable(self):
        common = -1
        result = set()
        allowed = set(self.allowed)
        for j in reversed(range(len(self.mask))):
            if self.mask[j] & ~common:
                result.add(self.numbers[j])
            if j in allowed:
                common &= self.mask[j]
        return result

    def gains(self, current, deadlines, day, gap, all_versions=False):
        pos = self.positions[version(current,self.eco)]
        active = self.mask[pos]
        before = self.base[pos]*gap
        # Beyond a long freeze, newly opened advisories can also go overdue.
        delta = [0]*(len(self.mask)+1)
        for i,a in self.ads.items():
            due = deadlines.get(i, day+deadline(a))
            extra = 4*self.daily[i]*min(gap, max(0, day+gap-due-1))
            if extra:
                if i in deadlines:
                    before += extra
                for left,right in self.spans[i]:
                    delta[left] += extra
                    delta[right] -= extra
        gains = []
        penalty = start = 0
        for j in self.allowed if all_versions else self.targets:
            if j > pos and active & ~self.mask[j]:
                penalty += sum(delta[start:j+1])
                start = j+1
                gains.append((before - self.base[j]*gap - penalty, j))
        return gains
