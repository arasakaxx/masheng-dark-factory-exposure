"""Daily snapshots, with earlier knowledge retained only on late writes."""
from bisect import bisect_right, insort
from collections import defaultdict
from operator import itemgetter


class Timeline:
    def __init__(self, deployments):
        self.revisions = defaultdict(list)
        self.events = defaultdict(list)
        self.scans = defaultdict(list)
        self.previous = defaultdict(list)
        self.accepted = {d: defaultdict(list) for d in deployments}
        self.flags = {}
        self.scan_floor = 0
        self.history = {d: {} for d in deployments}
        self.days = {d: [] for d in deployments}

    def remember(self, d, day):
        if day not in self.history[d]:
            insort(self.days[d], day)
        self.history[d][day] = (self.deps[d].copy(), self.running[d], self.via[d], self.open[d])

    def writable(self, d, day):
        if day not in self.history[d] or self.history[d][day][3] is not self.open[d]:
            self.open[d] = self.open[d].copy()
            self.remember(d, day)
        return self.open[d]

    def at(self, d, day, known=None):
        if known is not None and known < self.day:
            old = self.previous.get((d,day), ())
            i = bisect_right(old, known, key=itemgetter(0))
            if i < len(old):
                return old[i][1]
        days = self.days[d]
        return self.history[d][days[bisect_right(days, day)-1]]

    def until(self, d, aid, day):
        periods = self.accepted[d].get(aid)
        if periods:
            i = bisect_right(periods, day, key=itemgetter(0))
            if i and periods[i-1][1] >= day:
                return periods[i-1][1]

    def revision(self, aid, moment):
        changes = self.revisions[aid]
        i = bisect_right(changes, moment, key=itemgetter(0))
        return changes[i-1][1] if i else None

    def publish(self, aid, a, day):
        from fleet import package, affected
        p = package(a)
        self.ads[aid] = a
        self.by_package.setdefault(p, {})[aid] = a
        self.replay_index.pop(p, None)
        moment = day, len(self.keys)
        self.revisions[aid].append((moment,a))
        self.events[day].append((moment,aid,a))
        for d, running in self.running.items():
            if p in running and affected(a,running[p]):
                if aid not in self.open[d]:
                    self.writable(d,day)[aid] = day
            elif aid in self.open[d]:
                del self.writable(d,day)[aid]

    def install(self, d, moment, scan, historical=False):
        from fleet import affected
        packages, via, rows = scan
        old = self.running[d]
        day = moment[0]
        active = self.writable(d, day)
        for p in old.keys() | packages.keys():
            if old.get(p) == packages.get(p):
                continue
            for aid,a in self.by_package.get(p, {}).items():
                if historical:
                    a = self.revision(aid,moment)
                if a and p in packages and affected(a,packages[p]):
                    active.setdefault(aid, day)
                else:
                    active.pop(aid,None)
        self.running[d], self.via[d] = packages, via
        self.deps[d].update(last_scan_day=day, packages=rows)
        self.remember(d,day)

    def scan(self, d, day, packages):
        from fleet import package, affected
        moment = day, len(self.keys)
        scan = packages, self.roots(packages), [
            dict(ecosystem=e, package=n, version=packages[e,n]) for e,n in sorted(packages)]
        self.scans[d,day].append((moment,None,scan))
        if day >= self.day:
            self.install(d,moment,scan)
            return

        # The insertion is last on its effective day. Preserve the first
        # pre-write view per receipt day, including dates without events.
        prior = {t:self.at(d,t) for t in range(day,self.day+1)}
        for t in range(day,self.day):
            old = self.previous[d,t]
            if not old or old[-1][0] != self.day:
                old.append((self.day,prior[t]))
        dep, self.running[d], self.via[d], active = prior[day]
        self.deps[d], self.open[d] = dep.copy(), active.copy()
        self.remember(d,day)
        self.install(d,moment,scan,True)
        for t in range(day+1,self.day+1):
            settings = prior[t][0]
            self.deps[d].update(criticality=settings['criticality'], windows=settings['windows'])
            events = self.events.get(t,[]) + self.scans.get((d,t),[])
            if not events and t not in self.history[d]:
                continue
            active = self.writable(d,t)
            for when,aid,value in sorted(events):
                if aid is None:
                    self.install(d,when,value,True)
                else:
                    v = self.running[d].get(package(value))
                    if v and affected(value,v):
                        active.setdefault(aid,t)
                    else:
                        active.pop(aid,None)
            self.remember(d,t)
