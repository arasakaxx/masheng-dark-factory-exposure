"""Stage 4 HTTP tests. Use only disposable instances."""
import os
import random
import threading
import time
import unittest
from concurrent.futures import ThreadPoolExecutor

from test_api import ADV, REL, RESET, SCAN, CHANGE, FLAG, call, reset, scan, connections, local
from test_stage2 import restart
from test_stage3 import graph, pkg

AMEND = '/advisories/A/amendments'
WITHDRAW = '/advisories/A/withdrawal'
ACCEPT = '/acceptances'


def acceptance(day, until, d='a', aid='A'):
    return dict(day=day,until=until,deployment_id=d,advisory_id=aid)


def seed(day=0):
    for v in ('1.9.0','2.0.0','3.0.0'):
        call('/releases',dict(REL,version=v),'f',expect=201)
    return call('/advisories',dict(ADV,day=day),'f',expect=201)['advisory']


def rows(query=''):
    return call('/exposures'+query)['exposures']


class Revisions(unittest.TestCase):
    def setUp(self):
        reset()

    def tearDown(self):
        while connections:
            connections.pop().close()
        if hasattr(local,'conn'):
            del local.conn

    def test_validation(self):
        a = seed(2)
        self.assertIsNone(a['amended_day'])
        self.assertIsNone(a['withdrawn_day'])
        for path in (AMEND,WITHDRAW,FLAG):
            call(path,{},'o',expect='forbidden')
            call(path.replace('/A/','/X/'),{},'f',expect='not_found')
            call(path,dict(day=2,severity=1) if path==AMEND else dict(day=2),'f','', 'validation_failed')
        for bad in ({},{'severity':True},{'severity':None},{'severity':101},{'ranges':None},
                    {'ranges':[]},{'ranges':ADV['ranges']*11},{'ranges':[{'fixed':None}]},
                    {'ranges':[{'fixed':'1.0.0','introduced':'1.0.0'}]},{'likelihood':1}):
            call(AMEND,dict(day=2,**bad),'f',expect='validation_failed')
        for bad in (None,False,'1',2.2,-1,3):
            call(FLAG,dict(day=2,since=bad),'f',expect='validation_failed')
        call(FLAG,dict(day=2,since=1),'f',expect='before_publication')
        call(FLAG,dict(day=2),'f')
        call(FLAG,dict(day=2,since=1),'f',expect='already_exploited')
        call(WITHDRAW,dict(day=2,severity=1),'f',expect='validation_failed')
        reply = call(AMEND,dict(day=3,severity=90),'f','rev')
        self.assertEqual(reply['advisory']['amended_day'],3)
        call(WITHDRAW,dict(day=4),'f')
        self.assertEqual(call(AMEND,dict(day=3,severity=90),'f','rev'),reply)
        call(AMEND,dict(day=3,severity=0),'f','rev','idempotency_key_reuse')
        call(AMEND,dict(day=3,severity=0),'f',expect='stale_time')
        for path,extra in ((AMEND,dict(severity=10)),(WITHDRAW,{}),(FLAG,dict(since=0))):
            call(path,dict(day=9,**extra),'f',expect='withdrawn')
        call('/advisories',dict(ADV,day=4),'f',expect='already_exists')
        call(ACCEPT,acceptance(4,5),expect='not_exposed')
        self.assertEqual(call('/summary')['day'],4)
        self.assertEqual(call('/advisories/A')['advisory']['withdrawn_day'],4)
        for path in ('/summary','/exposures'):
            for q in ('known=4','as_of=3&known=2','as_of=1&known=5','as_of=0&known=',
                      'as_of=1&known=-1','as_of=2&known=1.5','as_of=1&known=%EF%BC%92'):
                call(path+'?'+q,expect='validation_failed')
        call('/exposures?known=1&deployment_id=b',token='a',expect='not_found')
        call('/deployments/a?known=4',expect='validation_failed')
        call('/advisories/A?as_of=1',expect='validation_failed')

    def test_amend(self):
        for eco in ('plain','wren','heron','crane'):
            reset()
            packages,fix,new = graph(eco)
            call('/deployments/b/scans',dict(day=0,packages=packages),'s')
            call(SCAN,dict(day=2,packages=[pkg('libz',fix,eco)]),'s')
            wider = [dict(introduced=None,fixed=new)]
            self.assertEqual(call(AMEND,dict(day=3,ranges=wider),'f')['advisory']['ranges'],wider)
            self.assertEqual([r['opened_day'] for r in rows()],[3,0])
            call(AMEND,dict(day=4,ranges=[dict(introduced=None,fixed=fix)]),'f')
            self.assertEqual(len(rows()),1)
            call(AMEND,dict(day=4,ranges=wider),'f')
            self.assertEqual([r['opened_day'] for r in rows()],[4,0])
            call(WITHDRAW,dict(day=5),'f')
            self.assertEqual(len(rows('?as_of=3')),2)
            self.assertEqual(len(rows('?as_of=4')),2)
            self.assertFalse(rows())

    def test_late(self):
        seed(2)
        call(SCAN,scan(10,'1.9.0'),'s')
        call(AMEND,dict(day=20,severity=50),'f')
        self.assertFalse(rows('?as_of=8&known=20'))
        call(SCAN,scan(6,'1.9.0'),'s')
        call(SCAN,scan(5,None),'s',expect='stale_time')
        self.assertFalse(rows('?as_of=5'))
        self.assertEqual(rows('?as_of=6')[0]['opened_day'],6)
        self.assertEqual(rows()[0]['fix_by'],96)
        self.assertFalse(rows('?as_of=8&known=12'))
        self.assertEqual(rows('?as_of=8&known=20'),rows('?as_of=8'))
        self.assertEqual(rows('?as_of=11&known=12')[0]['opened_day'],10)
        call(FLAG,dict(day=30,since=24),'f')
        self.assertTrue(rows('?as_of=25')[0]['exploited'])
        self.assertFalse(rows('?as_of=25&known=27')[0]['exploited'])
        for day,s,delta in ((31,39,180),(32,40,90),(33,70,30),(34,90,7)):
            call(AMEND,dict(day=day,severity=s),'f')
            row = rows('?as_of='+str(day))[0]
            self.assertEqual(row['fix_by'],6+delta)
            self.assertEqual(call('/summary')['risk'],20*s*(5 if day>6+delta else 1))

    def test_risk(self):
        seed()
        call(SCAN,scan(0,'1.9.0'),'s')
        for role in ('s','f'):
            call(ACCEPT,acceptance(0,1),role,expect='forbidden')
        for b in (acceptance(2,1),acceptance(0,True),acceptance(0,1,'!'),dict(acceptance(0,1),x=1)):
            call(ACCEPT,b,expect='validation_failed')
        call(ACCEPT,acceptance(0,1,'b'),'a',expect='not_found')
        call(ACCEPT,acceptance(0,1,'x'),expect='not_found')
        call(ACCEPT,acceptance(0,1,aid='x'),expect='not_exposed')
        for day in (0,3):
            self.assertTrue(call('/plans',dict(day=day,slots=1),expect=201)['plan']['upgrades'])
        got = call(ACCEPT,acceptance(5,12),'a','ok',201)
        self.assertEqual(got,{'acceptance':{'from':5,'until':12,'deployment_id':'a','advisory_id':'A'}})
        call(ACCEPT,acceptance(5,8),expect=201)
        call(FLAG,dict(day=5),'f')
        call(SCAN,scan(6,None),'s')
        call(SCAN,scan(6,'1.9.0'),'s')
        self.assertFalse(call('/plans',dict(day=7,slots=1),expect=201)['plan']['upgrades'])
        self.assertEqual(rows()[0]['accepted_until'],12)
        call(CHANGE,dict(day=15,criticality=2))
        self.assertEqual(call('/summary?as_of=4')['risk'],180)
        self.assertEqual(call('/summary?as_of=12'),dict(day=12,open_exposures=1,exploited_open=1,risk=0,overdue=0))
        self.assertEqual(call('/summary')['risk'],9000)
        self.assertEqual(call(ACCEPT,acceptance(5,12),'a','ok',201),got)

    def test_model(self):
        seed()
        rng = random.Random(913)
        events = []
        def oracle(day,known):
            opened = running = since = until = None
            severity,limit = 90,2
            for t,i,received,kind,value in sorted(events):
                if received > known:
                    continue
                if kind=='flag':
                    since = value
                if t>day:
                    continue
                if kind=='scan':
                    running = value
                elif kind=='amend':
                    severity,limit = value
                elif kind=='withdraw':
                    limit = 0
                elif kind=='accept':
                    until = max(until or 0,value)
                if not running or running>=limit:
                    opened = None
                elif opened is None:
                    opened = t
            if opened is None:
                return [],dict(day=day,open_exposures=0,exploited_open=0,risk=0,overdue=0)
            if until is not None and until<day:
                until = None
            due = opened + (180 if severity<40 else 90 if severity<70 else 30 if severity<90 else 7)
            late = until is None and day>due
            flag = since is not None and since<=day
            risk = 0 if until is not None else 2*severity*(10 if flag else 1)*(5 if late else 1)
            return [dict(deployment_id='a',advisory_id='A',package='z',ecosystem='plain',
                         version=versions[running],via=['z'],opened_day=opened,fix_by=due,
                         exploited=flag,overdue=late,accepted_until=until)],dict(
                         day=day,open_exposures=1,exploited_open=int(flag),overdue=int(late),risk=risk)

        versions = [None,'1.9.0','2.0.0','3.0.0']
        for h in range(22):
            call(CHANGE,dict(day=h,criticality=2))
            def record(kind,value,t=h):
                events.append((t,len(events),h,kind,value))
            if h==19:
                call(WITHDRAW,dict(day=h),'f')
                record('withdraw',0)
            if h==13:
                call(FLAG,dict(day=h,since=4),'f')
                record('flag',4)
            for _ in range(4):
                if h<19 and rng.randrange(3)==0:
                    s,k = rng.randrange(101),rng.choice([2,3])
                    call(AMEND,dict(day=h,severity=s,ranges=[dict(introduced=None,fixed=versions[k])]),'f')
                    record('amend',(s,k))
                else:
                    t,v = rng.randint(max(0,h-14),h),rng.randrange(4)
                    dep = call(SCAN,scan(t,versions[v]),'s')['deployment']
                    record('scan',v,t)
                    last = max(e for e in events if e[3]=='scan')
                    self.assertEqual(dep['last_scan_day'],last[0])
                    self.assertEqual([p['version'] for p in dep['packages']],[versions[last[4]]] if last[4] else [])
                if oracle(h,h)[0] and rng.randrange(3)==0:
                    end = h+rng.randrange(6)
                    call(ACCEPT,acceptance(h,end),expect=201)
                    record('accept',end)
        for restore in (False,True):
            if restore:
                call('/_test/import',call('/_test/export'),expect=204)
            for d in range(22):
                for k in range(d,22):
                    q = f'?as_of={d}&known={k}'
                    self.assertEqual((rows(q),call('/summary'+q)),oracle(d,k),q)
                self.assertEqual(rows(f'?as_of={d}'),oracle(d,21)[0])
