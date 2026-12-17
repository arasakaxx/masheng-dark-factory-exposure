"""Search over simultaneous assignments. Keys are ecosystem order keys."""
from collections import defaultdict
from fleet import check, package, weight, version


def holds(value, lo, hi):
    return value is not None and (lo is None or lo <= value) and (hi is None or value < hi)


class Deployment:
    def __init__(self, fleet, running):
        self.current = {p: version(v,p[0]) for p,v in running.items()}
        self.edges = fleet.requires
        self.parents = defaultdict(list)
        self.options = {}
        for p,v in self.current.items():
            for q,lo,hi in self.edges.get((p,v), ()):
                self.parents[q].append((p,lo,hi))
            self.options[p] = [k for k in sorted(fleet.releases[p])
                               if k > v and (p,k) not in fleet.yanked]
        self.cache = {}
        self.constraints = {}

    def restrictions(self, p, k):
        """For each neighbour, encode whether it can stay and which moves fit."""
        key = p,k
        if key not in self.constraints:
            allowed = {}
            for q,lo,hi in self.edges.get(key, ()):
                if q not in self.current:
                    self.constraints[key] = None
                    return None
                allowed[q] = {v for v in self.options[q] if holds(v,lo,hi)}
                if holds(self.current[q],lo,hi):
                    allowed[q].add(self.current[q])
            for h,lo,hi in self.parents.get(p, ()):
                if not holds(k,lo,hi):
                    if h not in allowed:
                        allowed[h] = set(self.options[h])
                    allowed[h].discard(self.current[h])
            self.constraints[key] = allowed
        return self.constraints[key]

    def conflict(self, moves):
        # For a touched edge at least one endpoint is already fixed. If
        # neither can move, discard the branch. Otherwise the other endpoint
        # MUST move. Old incoming edges disappear when their source moves.
        for p,v in moves.items():
            for q,lo,hi in self.edges.get((p,v), ()):
                if not holds(moves.get(q,self.current.get(q)),lo,hi):
                    if q in moves or q not in self.current:
                        return False
                    return q,lo,hi
            for h,lo,hi in self.parents.get(p, ()):
                if h not in moves and not holds(v,lo,hi):
                    return h,None,None
        return None

    def solve(self, fixed, p, target, room, shared, single=False, minimum=True):
        if p in fixed:
            return None
        # A free slot can only match an existing non-plain group.
        def cost(q,k):
            return int((q,k) not in shared)

        if cost(p,target) > room:
            return None
        key = (tuple(sorted(fixed.items())), p, target, min(room,len(self.current)),
               frozenset(shared) if room < len(self.current) else None, single, minimum)
        if key in self.cache:
            return self.cache[key]
        moves = fixed.copy()
        best = None

        def visit(q,k,left,required):
            nonlocal best
            left -= cost(q,k)
            if left < 0 or (best and len(moves)+1 >= len(best)):
                return
            restrictions = self.restrictions(q,k)
            if restrictions is None:
                return
            pending = required.copy()
            for dep,domain in restrictions.items():
                if dep in moves:
                    if moves[dep] not in domain and any(
                            dest == dep and not holds(moves[dep],lo,hi)
                            for dest,lo,hi in self.edges.get((q,k), ())):
                        return
                elif self.current[dep] not in domain:
                    if single:
                        return
                    if dep in pending:
                        domain = domain & pending[dep]
                    if not domain:
                        return
                    pending[dep] = domain
            # A moved original parent must obey its new edges, not the
            # discarded ones. Check only actual edges into this new target.
            for src,val in moves.items():
                for dest,lo,hi in self.edges.get((src,val), ()):
                    if dest == q and not holds(k,lo,hi):
                        return
            moves[q] = k
            if not pending:
                best = moves.copy()
            elif (not best or len(moves)+len(pending)<len(best)) and (
                    len(pending)<=left or shared):
                dep = min(pending,key=lambda x:len(pending[x]))
                for v in sorted(pending.pop(dep)):
                    visit(dep,v,left,pending)
                    if best and (not minimum or len(best)==len(moves)+len(pending)+1):
                        break
            del moves[q]

        visit(p,target,room,{})
        result = {q:v for q,v in best.items() if q not in fixed} if best else None
        self.cache[key] = result
        return result


class Planner:
    def __init__(self, fleet, day, slots):
        self.f = fleet
        self.day = day
        self.room = slots
        self.minimum = False
        self.shared = set()
        self.fixed = defaultdict(dict)
        self.deployments = {}
        self.index = {}
        states = {}
        for d,running in fleet.running.items():
            if not running or not fleet.available(d,day):
                continue
            key = frozenset(running.items())
            if key not in states:
                states[key] = Deployment(fleet,running)
            self.deployments[d] = states[key]

    def commit(self,d,moves):
        for p,k in moves.items():
            if (p,k) not in self.shared:
                self.room -= 1
                if p[0] != 'plain':
                    self.shared.add((p,k))
        self.fixed[d].update(moves)

    def search(self,d,p,k,single=False):
        return self.deployments[d].solve(self.fixed[d],p,k,self.room,self.shared,single,self.minimum)

    def groups(self):
        for d,state in self.deployments.items():
            grouped = {}
            for aid,due in self.f.open[d].items():
                p = package(self.f.ads[aid])
                if p not in self.fixed[d] and state.options[p]:
                    grouped.setdefault(p,{})[aid] = due
            for p,deadlines in grouped.items():
                if p not in self.index:
                    self.index[p] = self.f.index(p)
                yield d,p,deadlines,self.index[p]

    def fixes(self,d,p,idx):
        pos = idx.positions[self.deployments[d].current[p]]
        for k in self.deployments[d].options[p]:
            if idx.mask[pos] & ~idx.mask[idx.positions[k]]:
                yield k

    def complete(self, verify=False):
        # Existence search needs only one witness per package. Adding
        # moves cannot invalidate a previous negative result: the union
        # would itself have been an admissible extension at that point.
        for d,p,_,idx in self.groups():
            if not self.room:
                return
            if p in self.fixed[d]:
                continue
            for k in self.fixes(d,p,idx):
                moves = self.search(d,p,k)
                if moves:
                    check(not verify)
                    self.commit(d,moves)
                    break

    def validate(self, upgrades):
        for u in upgrades:
            p = package(u)
            self.commit(u['deployment_id'],{p:version(u['version'],p[0])})
        for d,moves in self.fixed.items():
            check(self.deployments[d].conflict(moves) is None)
        if self.room:
            self.complete(True)

    def starting(self):
        self.minimum = True
        ranked = []
        for d,p,deadlines,idx in self.groups():
            c = self.f.deps[d]['criticality']
            pos = idx.positions[self.deployments[d].current[p]]
            for aid,due in deadlines.items():
                if idx.oldest_fix(aid,pos,idx.allowed) is not None:
                    ranked.append((-c*weight(self.f.ads[aid],due,self.day),d,aid,p))
        ranked.sort()
        while True:
            changed = False
            for single in (True,False):
                for _,d,aid,p in ranked:
                    if p in self.fixed[d]:
                        continue
                    idx = self.index[p]
                    pos = idx.positions[self.deployments[d].current[p]]
                    best = None
                    while (j := idx.oldest_fix(aid,pos,idx.allowed)) is not None:
                        pos = j
                        moves = self.search(d,p,idx.numbers[j],single)
                        if moves and (not best or len(moves)<len(best)):
                            best = moves
                            if single or len(best)==2:
                                break
                    if best:
                        self.commit(d,best)
                        changed = True
                        if not single:
                            break
                if changed:
                    break
            if not changed:
                return

    def improve(self):
        # Score compatible shared targets together. Recheck each proposed
        # bundle against assignments and remaining slots at selection time.
        bundles = defaultdict(list)
        memo = {}
        for d,p,deadlines,idx in self.groups():
            current = self.f.running[d][p]
            gap = self.f.gap(d,self.day)
            key = p,current,gap,frozenset(deadlines.items())
            if key not in memo:
                memo[key] = idx.gains(current,deadlines,self.day,gap,all_versions=True)
            for gain,j in memo[key]:
                if gain <= 0:
                    continue
                k = idx.numbers[j]
                moves = self.search(d,p,k)
                if moves:
                    score = gain*self.f.deps[d]['criticality']/len(moves)
                    bundles[p,j,d if p[0]=='plain' else ''].append((score,d))
        order = sorted(bundles,key=lambda g:(-sum(x for x,d in bundles[g]),g[0],-g[1],g[2]))
        for group in order:
            p,j,_ = group
            k = self.index[p].numbers[j]
            for _,d in bundles[group]:
                moves = self.search(d,p,k)
                if moves:
                    self.commit(d,moves)
        if self.room:
            self.complete()

    def run(self, starting):
        if starting:
            self.starting()
        else:
            self.improve()
        return [dict(deployment_id=d,ecosystem=p[0],package=p[1],version=self.f.releases[p][k])
                for d,moves in self.fixed.items() for p,k in moves.items()]
