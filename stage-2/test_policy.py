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
