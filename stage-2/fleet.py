"""Deterministic transitions. The HTTP layer serializes calls to Fleet."""
import re
from bisect import bisect_left, bisect_right
from functools import lru_cache

ID = re.compile(r'[A-Za-z0-9_.:-]{1,64}')
PACKAGE = re.compile(r'[a-z0-9][a-z0-9-]{0,63}')
VERSION = re.compile(r'(?:0|[1-9][0-9]{0,8})(?:\.(?:0|[1-9][0-9]{0,8})){2}')


def check(ok):
    if not ok:
        raise ValueError()


def fields(obj, names):
    check(type(obj) is dict and obj.keys() == set(names.split()))


def string(s, pattern=None):
    check(type(s) is str and s and (not pattern or pattern.fullmatch(s)))
    s.encode()
    return s


@lru_cache(8192)
def version(v):
    return tuple(map(int, string(v, VERSION).split('.')))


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
    elif op == 'advisories':
        fields(b, 'day advisory_id package severity likelihood ranges')
        string(b['advisory_id'], ID)
        string(b['package'], PACKAGE)
        integer(b['severity'], 0, 100)
        integer(b['likelihood'], 0, 1000)
        check(1 <= len(items(b['ranges'])) <= 10)
        for r in b['ranges']:
            fields(r, 'introduced fixed')
            lo, hi = r['introduced'], r['fixed']
            if lo is not None:
                version(lo)
            if hi is not None:
                version(hi)
                check(lo is None or version(lo) < version(hi))
    else:
        seen = set()
        if op == 'scans':
            fields(b, 'day packages')
        for item in items(b['packages']) if op == 'scans' else [b]:
            fields(item, 'package version' if op == 'scans' else 'day package version')
            p = string(item['package'], PACKAGE)
            check(p not in seen)
            seen.add(p)
            version(item['version'])


def error(code, status=409):
    return status, dict(error=dict(code=code, message=code.replace('_', ' ')))


def deadline(a):
    s = a['severity']
    return 7 if s >= 90 else 30 if s >= 70 else 90 if s >= 40 else 180


def affected(a, v):
    return any((r['introduced'] is None or version(r['introduced']) <= version(v))
               and (r['fixed'] is None or version(v) < version(r['fixed']))
               for r in a['ranges'])


def weight(a, due, day):
    return a['severity'] * (10 if a['exploited_day'] is not None else 1) * (5 if day > due else 1)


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
        self.ads = {}
        self.by_package = {}
        self.replay_index = {}
        self.running = {d: {} for d in self.deps}
        self.open = {d: {} for d in self.deps}
        self.keys = {}
        self.summary_cache = None

    def visible(self, caller, did):
        return did in self.deps and (caller == 'ops' or caller == 'team/' + self.deps[did]['team_id'])

    def transition(self, op, ident, b, starting):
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
        if op == 'releases':
            vs = self.releases.setdefault(b['package'], set())
            if b['version'] in vs:
                return error('already_released')
            vs.add(b['version'])
            self.replay_index.pop(b['package'], None)
            return 201, dict(release=b)
        if op == 'advisories':
            aid, p = b['advisory_id'], b['package']
            if aid in self.ads:
                return error('already_exists')
            a = dict(b, published_day=day, exploited_day=None)
            del a['day']
            self.ads[aid] = a
            self.by_package.setdefault(p, {})[aid] = a
            self.replay_index.pop(p, None)
            for d, packages in self.running.items():
                if p in packages and affected(a, packages[p]):
                    self.open[d][aid] = day + deadline(a)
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
            dep.update({k: v for k, v in b.items() if k != 'day'})
        else:
            packages = {i['package']: i['version'] for i in b['packages']}
            if any(v not in self.releases.get(p, ()) for p, v in packages.items()):
                return error('unknown_release')
            old = self.running[ident]
            active = self.open[ident]
            for p in old.keys() | packages.keys():
                if old.get(p) == packages.get(p):
                    continue
                for aid, a in self.by_package.get(p, {}).items():
                    if p in packages and affected(a, packages[p]):
                        active.setdefault(aid, day + deadline(a))
                    else:
                        active.pop(aid, None)
            self.running[ident] = packages
            dep.update(last_scan_day=day, packages=sorted(b['packages'], key=lambda i: i['package']))
        return 200, dict(deployment=dep)

    def exposures(self, caller, q):
        did = q.get('deployment_id')
        if did is not None and not self.visible(caller, did):
            return error('not_found', 404)
        limit = q.get('limit', '100')
        check(re.fullmatch('[0-9]+', limit))
        limit = integer(int(limit), 1, 500)
        after = ('', '')
        if 'after' in q:
            after = tuple(q['after'].split('/'))
            check(len(after) == 2 and all(ID.fullmatch(i) for i in after))
        rows = []
        for d in [did] if did else sorted(self.deps):
            if d < after[0] or not self.visible(caller, d):
                continue
            for aid in sorted(self.open[d]):
                if (d, aid) <= after:
                    continue
                if len(rows) == limit:
                    return 200, dict(exposures=rows, has_more=True)
                due = self.open[d][aid]
                a = self.ads[aid]
                p = a['package']
                rows.append(dict(deployment_id=d, advisory_id=aid, package=p,
                                 version=self.running[d][p], opened_day=due-deadline(a),
                                 fix_by=due, exploited=a['exploited_day'] is not None,
                                 overdue=self.day > due))
        return 200, dict(exposures=rows, has_more=False)

    def summary(self):
        if self.summary_cache is None:
            count = late = flagged = risk = 0
            for d, active in self.open.items():
                c = self.deps[d]['criticality']
                count += len(active)
                for aid, due in active.items():
                    a = self.ads[aid]
                    late += self.day > due
                    flagged += a['exploited_day'] is not None
                    risk += c * weight(a, due, self.day)
            self.summary_cache = dict(day=self.day, open_exposures=count, overdue=late,
                                      exploited_open=flagged, risk=risk)
        return self.summary_cache

    def accept_saved_plan(self, body, upgrades):
        day = body['day']
        check(day >= self.day and day != self.planned)
        check(len(items(upgrades)) <= body['slots'])
        seen = set()
        for upgrade in upgrades:
            fields(upgrade, 'deployment_id package version')
            d, p, v = upgrade['deployment_id'], upgrade['package'], upgrade['version']
            check(day % 7 in self.deps[d]['windows'] and (d, p) not in seen)
            check(v in self.releases[p] and version(v) > version(self.running[d][p]))
            seen.add((d, p))
        if len(seen) < body['slots']:
            # A short plan must leave no eligible pair unpatched. This index
            # depends only on publications, never on historical plan choices.
            for d, packages in self.running.items():
                if day % 7 not in self.deps[d]['windows']:
                    continue
                for p, current in packages.items():
                    if p not in self.by_package or (d, p) in seen:
                        continue
                    if p not in self.replay_index:
                        index = ReleaseIndex(self.releases[p], self.by_package[p])
                        self.replay_index[p] = index.fixable()
                    check(current not in self.replay_index[p])
        self.planned = day

    def plan(self, day, slots, starting):
        if not slots:
            return []
        candidates = []
        versions = {}
        memo = {}
        for d, active in self.open.items():
            dep = self.deps[d]
            windows = dep['windows']
            if day % 7 not in windows:
                continue
            gap = min((w-day) % 7 or 7 for w in windows)
            groups = {}
            for aid, due in active.items():
                groups.setdefault(self.ads[aid]['package'], {})[aid] = due
            for p, deadlines in groups.items():
                if p not in versions:
                    versions[p] = ReleaseIndex(self.releases[p], self.by_package[p])
                current = self.running[d][p]
                key = p, current, gap, frozenset(deadlines.items())
                if key not in memo:
                    memo[key] = versions[p].choose(current, deadlines, day, gap, starting)
                choice = memo[key]
                if choice:
                    score, tie, target = choice
                    candidates.append((-score * dep['criticality'], d, tie, p, target))
        return [dict(deployment_id=d, package=p, version=v)
                for _, d, _, p, v in sorted(candidates)[:slots]]


class ReleaseIndex:
    """Merge each advisory's ranges in release-index space once per plan."""
    def __init__(self, releases, ads):
        self.ads = ads
        self.versions = sorted(releases, key=version)
        self.numbers = list(map(version, self.versions))
        self.spans = {}
        self.daily = {}
        next_bit = 1
        # Base cost excludes overdue penalties. A suffix minimum gives a
        # shared lower bound on residual cost for every installed version.
        delta = [0] * (len(releases)+1)
        toggles = [0] * len(delta)
        for i, a in ads.items():
            intervals = []
            for r in a['ranges']:
                lo, hi = r['introduced'], r['fixed']
                left = bisect_left(self.numbers, version(lo)) if lo else 0
                right = bisect_left(self.numbers, version(hi)) if hi else len(releases)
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
        self.best = [0] * len(releases)
        best = len(releases)-1
        for j in reversed(range(len(releases))):
            if self.base[j] < self.base[best]:
                best = j
            self.best[j] = best

    def fixable(self):
        """Versions where some later release drops at least one advisory."""
        common = -1
        result = set()
        for v, mask in zip(reversed(self.versions), reversed(self.mask)):
            if mask & ~common:
                result.add(v)
            common &= mask
        return result

    def choose(self, current, deadlines, day, gap, starting):
        first = bisect_right(self.numbers, version(current))
        n = len(self.versions)
        if first == n:
            return None
        if starting:
            # Only the first fixable advisory per pair survives the global sort.
            def priority(i):
                return -weight(self.ads[i], deadlines[i], day), i
            for i in sorted(deadlines, key=priority):
                target = first
                for left, right in self.spans[i]:
                    if left <= target < right:
                        target = right
                if target < n:
                    return -priority(i)[0], i, self.versions[target]
            return None

        if not deadlines:
            return None
        active = self.mask[first-1]
        target = self.best[first]
        before = self.base[first-1] * gap
        penalties = {}
        for i, due in deadlines.items():
            if due < day + gap - 1:
                extra = 4 * self.daily[i] * min(gap, day + gap - due - 1)
                before += extra
                penalties[i] = extra
        # If the cheapest newer version clears every current exposure,
        # it attains the bound regardless of the deployment's deadlines.
        if not self.mask[target] & active:
            return before - self.base[target]*gap, '', self.versions[target]

        # Only ongoing exposures can incur a penalty before the next window.
        delta = [0] * (n+1)
        for i, extra in penalties.items():
            for left, right in self.spans[i]:
                delta[left] += extra
                delta[right] -= extra
        best = None
        penalty = sum(delta[:first])
        for j in range(first, n):
            penalty += delta[j]
            if self.mask[j] & active != active:
                gain = before - self.base[j]*gap - penalty
                if best is None or gain >= best[0]:
                    best = gain, '', self.versions[j]
        return best
