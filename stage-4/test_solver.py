"""Run inside the built image to test the compiled planner against enumeration."""
import itertools
import random
import unittest

from fleet import Fleet, package
from native import BINARY, supported


@unittest.skipUnless(BINARY.is_file(),'run inside the Stage 3 image')
class Compiled(unittest.TestCase):
    def test_exhaustive(self):
        rng = random.Random(13)
        names = 'abcd'
        deployments = 'xy'
        versions = ('1.0.0','2.0.0','3.0.0')
        for trial in range(150):
            eco = 'plain' if trial%2 else 'wren'
            f = Fleet(dict(teams=[dict(team_id='a',token='a')],
                           deployments=[dict(deployment_id=d,team_id='a',windows=[0],criticality=1)
                                        for d in deployments],
                           ops_token='o',feed_token='f',scanner_token='s'))
            self.assertTrue(supported(f))
            graph = {}
            banned = set()
            for p in names:
                for k,v in enumerate(versions):
                    edges = {}
                    requirements = []
                    for q in names+'z':
                        if q==p or rng.randrange(5):
                            continue
                        lo = rng.randrange(3)
                        hi = rng.randrange(lo+1,4)
                        edges[q] = (lo,hi)
                        requirements.append(dict(package=q,range=dict(
                            introduced=versions[lo],fixed=versions[hi] if hi<3 else None)))
                    graph[p,k] = edges
                    body = dict(ecosystem=eco,package=p,version=v,day=0)
                    f.transition('releases',None,dict(body,requires=requirements),False,'feed')
                    if rng.randrange(8)==0:
                        banned.add((p,k))
                        f.transition('yanks',None,body,False,'feed')
                f.transition('advisories',None,dict(ecosystem=eco,package=p,advisory_id=p,
                             severity=90,likelihood=1000,day=0,ranges=[dict(introduced=None,
                             fixed=versions[1])]),False,'feed')
            current = {}
            legal = {}
            for d in deployments:
                now = current[d] = {p:rng.randrange(2) for p in names}
                f.transition('scans',d,dict(day=0,packages=[dict(ecosystem=eco,package=p,
                             version=versions[k]) for p,k in now.items()]),False,'scanner')
                legal[d] = []
                for values in itertools.product(range(3),repeat=len(names)):
                    final = dict(zip(names,values))
                    moves = {p:k for p,k in final.items() if k!=now[p]}
                    if any(k<now[p] or (p,k) in banned for p,k in moves.items()):
                        continue
                    if all(q in final and lo<=final[q]<hi for p,k in final.items()
                           for q,(lo,hi) in graph[p,k].items() if p in moves or q in moves):
                        legal[d].append(moves)

            def cost(plan):
                return len({(d if eco=='plain' else '',p,k)
                            for d,moves in plan.items() for p,k in moves.items()})

            for starting in [True,False]:
                slots = trial%7
                result = f.plan(0,slots,starting)
                plan = {d:{} for d in deployments}
                for u in result:
                    self.assertEqual(package(u)[0],eco)
                    plan[u['deployment_id']][u['package']] = versions.index(u['version'])
                self.assertEqual(len(result),sum(map(len,plan.values())))
                self.assertLessEqual(cost(plan),slots)
                for d,moves in plan.items():
                    self.assertIn(moves,legal[d])
                    if starting or cost(plan)<slots:
                        for extension in legal[d]:
                            if not moves.items()<=extension.items():
                                continue
                            if any(current[d][p]==0 and p not in moves for p in extension):
                                self.assertGreater(cost(plan|{d:extension}),slots)
                if starting:
                    # Enumerate every minimum-size tie. A valid starting result
                    # must be reachable by one sequence of these choices.
                    ranked = [(d,p) for d in deployments for p in names if not current[d][p]]

                    def reachable(before):
                        after = before.copy()
                        for d,p in ranked:
                            if p in after[d]:
                                continue
                            for k in [1,2]:
                                one = after[d] | {p:k}
                                if one in legal[d] and cost(after|{d:one})<=slots:
                                    after[d] = one
                                    break
                        if before != after:
                            return reachable(after)
                        for d,p in ranked:
                            if p in after[d]:
                                continue
                            candidates = [m for m in legal[d] if p in m and
                                          after[d].items()<=m.items() and cost(after|{d:m})<=slots]
                            if candidates:
                                size = min(map(len,candidates))
                                return any(reachable(after|{d:m}) for m in candidates
                                           if len(m)==size and m.items()<=plan[d].items())
                        return after==plan

                    self.assertTrue(reachable({d:{} for d in deployments}))
                f.planned = None
                f.accept_saved_plan(dict(day=0,slots=slots),result)

    def test_last_release_bit(self):
        f = Fleet(dict(teams=[dict(team_id='a',token='a')],
                       deployments=[dict(deployment_id='x',team_id='a',windows=[0],criticality=1)],
                       ops_token='o',feed_token='f',scanner_token='s'))
        def send(op, **body):
            reply = f.transition(op,'x',dict(body,day=0),False,'feed')
            self.assertLess(reply[0],300)
        def needs(lo,hi):
            return [dict(package='z',range=dict(introduced=lo,fixed=hi))]
        send('releases',package='a',version='1.0.0',requires=needs(None,'2.0.0'))
        send('releases',package='a',version='2.0.0',requires=needs('2997.0.0',None))
        for i in range(2998):
            send('releases',package='z',version=f'{i}.0.0')
        send('scans',packages=[dict(package=p,version='1.0.0') for p in ('a','z')])
        send('advisories',advisory_id='A',severity=90,likelihood=1000,package='z',
             ranges=[dict(introduced=None,fixed='2997.0.0')])
        self.assertTrue(supported(f))
        for starting in (True,False):
            self.assertEqual(f.plan(0,1,starting),[])
            moves = f.plan(0,2,starting)
            self.assertEqual({u['package']:u['version'] for u in moves},
                             {'a':'2.0.0','z':'2997.0.0'})
            for slots in [2,3]:
                with self.assertRaises(ValueError):
                    f.accept_saved_plan(dict(day=0,slots=slots),[])
                with self.assertRaises(ValueError):
                    f.accept_saved_plan(dict(day=0,slots=slots),
                                        [dict(u,version='2996.0.0') if u['package']=='z' else u
                                         for u in moves])
