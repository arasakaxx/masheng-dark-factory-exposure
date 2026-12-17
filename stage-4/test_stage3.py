"""Stage 3 black-box checks. Use disposable containers only."""
import os
import threading
import time
import unittest
from concurrent.futures import ThreadPoolExecutor

from test_api import ADV, REL, RESET, SCAN, CHANGE, FLAG, call, reset, connections, local
from test_stage2 import restart


def req(name, lo=None, hi=None):
    return dict(package=name,range=dict(introduced=lo,fixed=hi))


def pkg(name, v='1.0.0', eco='wren'):
    return dict(package=name,version=v,ecosystem=eco)


def release(p, deps=(), day=0):
    body = dict(p,day=day,requires=list(deps))
    assert call('/releases',body,'f',expect=201)['release'] == body


def graph(eco='wren', d='a'):
    old,fix,new = {
        'plain':('1.0.0','1.1.0','2.0.0'), 'wren':('1.0.0','1.1.0','2.0.0'),
        'crane':('1~rc','1','1-1'), 'heron':('1rc1','1','1.post1')}[eco]
    packages = [pkg(n,old,eco) for n in ['libz','api','worker']]
    release(packages[0])
    for p in packages[1:]:
        release(p,[req('libz',hi=fix)])
    release(pkg('libz',fix,eco))
    release(pkg('libz',new,eco))
    release(pkg('api',new,eco),[req('libz',fix)])
    release(pkg('worker',new,eco),[req('libz',fix,new)])
    call('/advisories',dict(ADV,package='libz',ecosystem=eco,
                            ranges=[req('libz',hi=fix)['range']]),'f',expect=201)
    if eco == 'wren':
        packages[1]['version'] += '+build'
    call(f'/deployments/{d}/scans',dict(day=0,packages=packages),'s')
    return packages,fix,new


class Stage3(unittest.TestCase):
    def setUp(self):
        reset()

    def tearDown(self):
        while connections:
            connections.pop().close()
        if hasattr(local,'conn'):
            del local.conn

    def test_validation(self):
        r = req('p')
        for bad in [None,{},1,'', [0],[{}],[dict(r,ecosystem='plain')],[dict(r,range={})],
                    [dict(r,range={'fixed':None})],[dict(r,range=dict(r['range'],x=0))],
                    [req('z')],[req('P')],[r,r],[req('p','1')],[req('p','1.0.0','1.0.0')],
                    [req('p','2.0.0','1.0.0')],[req(str(i)) for i in range(11)]]:
            call('/releases',dict(REL,requires=bad),'f','key','validation_failed')
        body = dict(REL,requires=[req(str(i)) for i in reversed(range(10))])
        call('/releases',body,'f','key',201)
        call('/releases',REL,'f','key','idempotency_key_reuse')
        call('/releases',REL,'f',expect='already_released')
        self.assertEqual(call('/releases',dict(REL,package='p'),'f',expect=201)['release']['requires'],[])

    def test_via(self):
        for name,targets in [('a','b'),('b','a'),('c','a'),('d','ca'),('e','x')]:
            release(pkg(name),[req(n,'2.0.0') for n in targets])
            call('/advisories',dict(ADV,package=name,ecosystem='wren',advisory_id=name),'f',expect=201)
        call('/yanks',dict(pkg('c'),day=0),'f')
        for day,names in enumerate(['abe','abce','abcde','bc']):
            call(SCAN,dict(day=day,packages=[pkg(n) for n in names]),'s')
        for day,expected in enumerate([{'a':[],'b':[],'e':['e']},
                                       {'a':['c'],'b':['c'],'c':['c'],'e':['e']},
                                       {n:['d'] if n!='e' else ['e'] for n in 'abcde'},
                                       {'b':['b'],'c':['c']}]):
            rows = call(f'/exposures?as_of={day}',token='a')['exposures']
            self.assertEqual({r['package']:r['via'] for r in rows},expected)

    def test_bundle(self):
        for eco in ['plain','wren','heron','crane']:
            reset()
            packages,fix,new = graph(eco)
            if eco!='plain':
                call('/deployments/b/scans',dict(day=0,packages=packages),'s')
            for day,slots in [(0,0),(3,2),(7,3)]:
                moves = call('/plans',dict(day=day,slots=slots),expect=201)['plan']['upgrades']
                expected = {(d,p):v for d in ('a' if eco=='plain' else 'ab')
                            for p,v in [('api',new),('worker',new),('libz',fix)]}
                self.assertEqual({(m['deployment_id'],m['package']):m['version'] for m in moves},
                                 expected if slots==3 else {})
            doc = call('/_test/export')
            call('/_test/import',doc,expect=204)
            self.assertEqual(call('/exposures')['exposures'][0]['via'],['api','worker'])

    def test_long_bundle(self):
        # A large cycle requires a simultaneous move beyond the scoring pass.
        names = 'abcdef'
        current = []
        for p,q in zip(names,names[1:]+names[:1]):
            current.append(pkg(p))
            release(pkg(p),[req(q,hi='2.0.0')])
            release(pkg(p,'2.0.0'),[req(q,'2.0.0')])
        release(pkg('x'),[req('absent')])
        release(pkg('a','3.0.0'),[req('absent')])
        call('/advisories',dict(ADV,ecosystem='wren',package='a'),'f',expect=201)
        call(SCAN,dict(day=0,packages=current+[pkg('x')]),'s')
        for day,slots,count in [(0,5,0),(3,7,6)]:
            result = call('/plans',dict(day=day,slots=slots),expect=201)['plan']['upgrades']
            self.assertEqual(len(result),count)
            self.assertTrue(all(r['version']=='2.0.0' for r in result))
        call('/_test/import',call('/_test/export'),expect=204)

    def test_past(self):
        packages,_,_ = graph()
        call(CHANGE,dict(day=1,criticality=5,windows=[1]),'o')
        call(FLAG,dict(day=2),'f')
        call(SCAN,dict(day=3,packages=[]),'s')
        call(SCAN,dict(day=4,packages=packages),'s')
        call(SCAN,dict(day=4,packages=[]),'s')
        call(SCAN,dict(day=5,packages=packages[:1]),'s')
        call(CHANGE,dict(day=13,criticality=1),'o')
        for path in ['/summary','/deployments/a','/exposures']:
            for bad in ['', '+1','-1','1.0','1e0','%201','%EF%BC%91','14']:
                call(path+'?as_of='+bad,expect='validation_failed')
            self.assertEqual(call(path),call(path+'?as_of=13'))
        call('/deployments/b?as_of=14',token='a',expect='not_found')
        for i in range(2):
            for day,risk in [(0,180),(1,450),(2,4500),(3,0),(4,0),(5,4500),(12,4500),(13,4500)]:
                self.assertEqual(call(f'/summary?as_of={day}')['risk'],risk)
            self.assertEqual(call('/deployments/a?as_of=0')['deployment']['windows'],[3,0])
            self.assertIsNone(call('/deployments/b?as_of=0')['deployment']['last_scan_day'])
            for day,opened,via in [(0,0,['api','worker']),(5,5,['libz'])]:
                row = call(f'/exposures?ecosystem=wren&limit=1&as_of={day}')['exposures'][0]
                self.assertEqual((row['opened_day'],row['via'],row['exploited']),(opened,via,day>=2))
            call('/_test/import',call('/_test/export'),expect=204)

    def test_concurrent(self):
        graph()
        barrier = threading.Barrier(50)
        def worker(i):
            barrier.wait()
            args = [('/releases',dict(REL,requires=[req('x')]),'f',f'r{i}'),
                    ('/releases',dict(REL,package='q',requires=[req('x')]),'f','same'),
                    ('/plans',dict(day=0,slots=3),'o',f'p{i}'),
                    ('/exposures?as_of=0',),('/summary?as_of=0',)]
            return call(*args[i%5],expect=None)
        with ThreadPoolExecutor(50) as pool:
            result = list(pool.map(worker,range(50)))
        self.assertEqual([sum(c==201 for c,t in result[i::5]) for i in range(3)],[1,10,1])
        self.assertTrue(all(c==200 for i,(c,t) in enumerate(result) if i%5>=3))
        print('50 mixed slowest',max(t for c,t in result))

    @unittest.skipUnless(os.getenv('KILL_TEST'),'requires exp-s3-b-cand')
    def test_recovery(self):
        packages,_,_ = graph()
        ops = []
        def writer():
            for day in range(1,1000):
                requests = [('/releases',dict(pkg('client',f'{day}.0.0'),day=day,
                                              requires=[req('libz')]),'f',201),
                            (SCAN,dict(day=day,packages=packages),'s',200),
                            ('/plans',dict(day=day,slots=3),'o',201)]
                for path,body,token,status in requests:
                    args = path,body,token,str(day)+path,status
                    try:
                        result = call(*args)
                    except OSError:
                        return
                    ops.append((args,result))
        thread = threading.Thread(target=writer)
        thread.start()
        thread.join(.45)
        self.assertTrue(thread.is_alive())
        restart()
        thread.join()
        self.assertTrue(any(r.get('plan',{}).get('upgrades') for _,r in ops))
        for args,result in ops:
            self.assertEqual(call(*args),result)
        high = call('/summary')['day']
        self.assertIn(high,[ops[-1][0][1]['day'],ops[-1][0][1]['day']+1])
        for day in range(high+1):
            self.assertEqual(call(f'/exposures?as_of={day}')['exposures'][0]['via'],['api','worker'])
            self.assertEqual(call(f'/summary?as_of={day}')['risk'],180 if day<=7 else 900)
            if day < high:
                self.assertEqual(call(f'/deployments/a?as_of={day}')['deployment']['last_scan_day'],day)
        print('durable',len(ops),'day',high)

    @unittest.skipUnless(os.getenv('MIGRATE_TEST'),'requires Stage 2 on 18082')
    def test_migration(self):
        import httpx
        clean = call('/_test/export')
        with httpx.Client(base_url='http://127.0.0.1:18082') as old, httpx.Client(
                base_url='http://127.0.0.1:18080') as cur:
            assert old.post('/_test/reset',json=RESET).status_code==204
            def send(client):
                replies = []
                for i,(path,body,role) in enumerate([
                    ('/releases',REL,'f'),('/releases',REL,'f'),
                    ('/releases',dict(REL,version='2.0.0'),'f'),('/advisories',ADV,'f'),
                    (SCAN,dict(day=0,packages=[pkg('z','1.9.0','plain')]),'s'),
                    ('/yanks',REL,'f'),
                    ('/freezes',{'day':0,'deployment_id':'b','from':0,'until':9},'o'),
                    ('/plans',dict(day=3,slots=1),'o')]):
                    res = client.post(path,json=body,headers={'Authorization':'Bearer '+role,
                                                              'Idempotency-Key':'old'+str(i)})
                    replies.append((res.status_code,res.content))
                self.assertEqual([s for s,_ in replies],[201,409,201,201,200,200,201,201])
                return replies
            expected = send(old)
            call('/_test/import',old.get('/_test/export').json(),expect=204)
            for step in range(3):
                if step==1:
                    restart()
                elif step==2:
                    call('/_test/import',call('/_test/export'),expect=204)
                self.assertEqual(send(cur),expected)
                for path in ['/deployments/a','/exposures','/summary']:
                    call(path+'?as_of=2',expect='validation_failed')
                    call(path+'?as_of=3')
                self.assertEqual(call('/exposures')['exposures'][0]['via'],['z'])
                call(CHANGE,dict(day=3,criticality=4))
                self.assertEqual(call('/summary?as_of=3')['risk'],360)
            release(pkg('other'),day=4)
            call('/_test/import',clean,expect=204)
            call('/summary?as_of=0')

    @unittest.skipUnless(os.getenv('LOAD_TEST'),'full fleet')
    def test_history_volume(self):
        reset(dict(RESET,deployments=[dict(deployment_id=str(i),team_id='a',windows=list(range(7)),
                                            criticality=4) for i in range(300)]))
        def publish(i):
            p = i%100
            release(pkg(str(p),f'{i//100}.0.0','plain'),
                    [req(str((p+j)%30)) for j in range(1,11)])
        packages = [pkg(str(i),'0.0.0','plain') for i in range(30)]
        with ThreadPoolExecutor(16) as pool:
            list(pool.map(publish,range(3000)))
            list(pool.map(lambda i:call(f'/deployments/{i}/scans',dict(day=0,packages=packages),'s'),range(300)))
            list(pool.map(lambda i:call('/advisories',dict(ADV,package=str(i%30),advisory_id=str(i),
                          ranges=[dict(introduced=None,fixed='29.0.0')]),'f',expect=201),range(600)))
        for day in range(1,179):
            call('/deployments/0/changes',dict(day=day,criticality=day%5+1))
        def timed(path,*args,**kw):
            start = time.monotonic()
            value = call(path,*args,**kw)
            print(path,round(time.monotonic()-start,4),flush=True)
            return value
        moves = timed('/plans',dict(day=179,slots=1000),expect=201)['plan']['upgrades']
        self.assertEqual(len(moves),1000)
        summary = timed('/summary?as_of=178')
        self.assertEqual(summary['open_exposures'],180000)
        timed('/deployments/0?as_of=178')
        after = ''
        worst = count = 0
        while True:
            start = time.monotonic()
            page = call('/exposures?limit=500&as_of=178'+after)
            worst = max(worst,time.monotonic()-start)
            count += len(page['exposures'])
            if not page['has_more']:
                break
            row = page['exposures'][-1]
            after = '&after='+row['deployment_id']+'/'+row['advisory_id']
        self.assertEqual(count,180000)
        print('360 pages max',worst)
        doc = timed('/_test/export')
        timed('/_test/import',doc,expect=204)
        if os.getenv('KILL_TEST'):
            restart()
        self.assertEqual(call('/summary?as_of=178'),summary)
