"""Compare the release index to direct evaluation of every newer version."""
import unittest
from fleet import ReleaseIndex, affected, version, weight


class Policy(unittest.TestCase):
    def test_index(self):
        vs = ['1.'+str(i)+'.0' for i in range(12)]
        ads = {}
        for i in range(12):
            ads[str(i)] = dict(severity=10*i%101, likelihood=83*i,
                               exploited_day=0 if i%3 == 0 else None,
                               ranges=[dict(introduced=vs[i],fixed=None),
                                       dict(introduced=None,fixed=vs[i//2]),
                                       dict(introduced=vs[1],fixed=vs[4])])
        index = ReleaseIndex(vs, ads)
        for current in vs:
            due = {k: 5+int(k) for k,a in ads.items() if affected(a,current)}
            newer = [v for v in vs if version(v)>version(current)]
            options = [(weight(ads[k],due[k],10),k,v) for k in due
                       for v in newer if not affected(ads[k],v)]
            expected = min(options,key=lambda x:(-x[0],x[1],version(x[2])),default=None)
            self.assertEqual(version(current) in index.fixable(), expected is not None)
            ranked = sorted(due, key=lambda k:(-weight(ads[k],due[k],10),k))
            fixes = [(k,index.oldest_fix(k,index.positions[version(current)],index.allowed))
                     for k in ranked]
            first = next(((weight(ads[k],due[k],10),k,index.versions[j])
                          for k,j in fixes if j is not None),None)
            self.assertEqual(first,expected)
            for gap in range(1,8):
                def cost(v):
                    return sum(a['severity']*(10000 if a['exploited_day'] is not None
                                              else 1000+9*a['likelihood'])*
                               (5 if day>due.get(k,17) else 1)
                               for k,a in ads.items() if affected(a,v)
                               for day in range(10,10+gap))
                expected = max(((cost(current)-cost(v),'',v) for _,_,v in options),
                               key=lambda x:(x[0],version(x[2])),default=None)
                actual = max(index.gains(current,due,10,gap),default=None)
                self.assertEqual((actual[0],'',index.versions[actual[1]]) if actual else None,expected)


class Replay(unittest.TestCase):
    def test_saved_plan(self):
        from unittest.mock import patch
        from fleet import Fleet
        from service import record, restore
        from test_api import RESET, REL, ADV, SCAN, scan

        events = [RESET, ['feed','/releases','one',REL,False],
                  ['feed','/releases','two',dict(REL,version='2.0.0'),False],
                  ['feed','/advisories','a',ADV,False],
                  ['scanner',SCAN,'s',scan(0,'1.9.0'),False]]
        prefix = b''.join(map(record, events))
        plan = ['ops','/plans','p',dict(day=0,slots=2),False]
        upgrade = dict(deployment_id='a', package='z', version='2.0.0')
        legacy = restore(prefix+record(plan))
        with patch.object(Fleet, 'plan', side_effect=AssertionError('recomputed')):
            saved = restore(prefix+record(plan+[[upgrade]]))
            self.assertEqual(saved.keys,legacy.keys)
            self.assertEqual(saved.planned,0)
            for bad in [[], [upgrade,upgrade], [dict(upgrade,version='1.9.0')]]:
                with self.assertRaises(ValueError):
                    restore(prefix+record(plan+[bad]))


class SharedTargets(unittest.TestCase):
    def test_coalescing(self):
        from fleet import Fleet
        from test_api import RESET, ADV
        fleet = Fleet(RESET)

        def send(op, body, ident=None):
            status, _ = fleet.transition(op, ident, dict(body,day=0),False,'feed')
            self.assertLess(status,300)

        for v in '1234':
            send('releases',dict(ecosystem='heron',package='z',version=v))
        for d,v in zip('ab','12'):
            send('scans',dict(packages=[dict(ecosystem='heron',package='z',version=v)]),d)
        send('advisories',dict(ADV,ecosystem='heron'))
        send('advisories',dict(ADV,ecosystem='heron',advisory_id='B',severity=80,
                               ranges=[dict(introduced='2',fixed='3')]))
        send('yanks',dict(ecosystem='heron',package='z',version='4.0'))

        def plan(slots,starting):
            return [(u['deployment_id'],u['version']) for u in fleet.plan(0,slots,starting)]

        self.assertEqual(plan(0,False),[])
        self.assertEqual(plan(1,True),[('a','2')])
        self.assertEqual(plan(1,False),[('a','3'),('b','3')])
        self.assertEqual(plan(2,True),[('a','2'),('b','3')])
        self.assertEqual(plan(2,False),[('a','3'),('b','3')])
        fleet.freezes['b'] = [(1,3),(3,7)]
        self.assertEqual(fleet.gap('b',0),10)


class Simultaneous(unittest.TestCase):
    def test_enumeration(self):
        from itertools import product
        from random import Random
        from fleet import Fleet
        from test_api import RESET
        from planning import Deployment
        random = Random(1)
        packages = [('plain',str(i)) for i in range(4)]
        assignments = [{p:(k,0,0) for p,k in zip(packages,values) if k}
                       for values in product(range(3),repeat=4)]
        for _ in range(1000):
            fleet = Fleet(RESET)
            for p in packages:
                fleet.releases[p] = {(j,0,0):f'{j}.0.0' for j in range(3)}
                for k in fleet.releases[p]:
                    fleet.requires[p,k] = tuple((q,(random.randrange(3),0,0),(random.randrange(1,4),0,0))
                                                for q in packages if p!=q and random.randrange(3)==0)
            state = Deployment(fleet,{p:'0.0.0' for p in packages})
            def valid(m):
                now = state.current | m
                return all((p not in m and q not in m) or lo<=now[q]<hi
                           for p,k in now.items() for q,lo,hi in fleet.requires[p,k])
            allowed = [m for m in assignments if valid(m)]
            for p in packages:
                k = (1,0,0)
                expected = min((len(m) for m in allowed if m.get(p)==k),default=0)
                got = state.solve({},p,k,4,set())
                self.assertEqual(len(got or {}),expected)
                self.assertTrue(not got or valid(got))
                if got:
                    self.assertFalse(state.solve({},p,k,expected-1,set(),minimum=False))


class Boundaries(unittest.TestCase):
    def test_nested_upgrade(self):
        from service import record, unpack, document, BOUNDARY, CURRENT, REVISIONS, encode
        from test_api import RESET, REL
        events = [RESET,['feed','/releases','a',REL,False]]
        data = b''.join(map(record,events))
        old = dict(document(data),schema=1)
        migrated,log = unpack(old)
        self.assertEqual(migrated.keys['feed','a'][2],(201,encode(dict(release=REL))))
        self.assertEqual(log,data+record(BOUNDARY)+record(CURRENT)+record(REVISIONS))
        body = dict(REL,day=8,version='2.0.0',ecosystem='wren')
        data += record(BOUNDARY)+record(['feed','/releases','b',body,False])
        upgraded,log = unpack(dict(document(data),schema=2))
        for f in (upgraded,unpack(document(log))[0]):
            self.assertEqual(f.floor,8)
            self.assertEqual(f.keys['feed','a'][2],(201,encode(dict(release=REL))))
            self.assertEqual(f.keys['feed','b'][2],(201,encode(dict(release=body))))
            self.assertFalse(f.requires)
        for bad in [data,log+record(CURRENT),data+record(
                ['feed','/releases','c',dict(body,requires=[]),False])+record(CURRENT)]:
            with self.assertRaises(ValueError):
                unpack(document(bad))
