"""Black-box checks against a disposable instance on localhost."""
import http.client
import itertools
import json
import os
import subprocess
import threading
import time
import unittest
from concurrent.futures import ThreadPoolExecutor

PORT = int(os.getenv('TEST_PORT', '18080'))
RESET = dict(teams=[dict(team_id=t, token=t) for t in ('a', 'b')],
             deployments=[dict(team_id=t, deployment_id=t, windows=[3, 0], criticality=2)
                          for t in ('a', 'b')], feed_token='f', scanner_token='s', ops_token='o')
REL = dict(package='z', version='1.9.0', day=0)
ADV = dict(package='z', advisory_id='A', severity=90, likelihood=1000, day=0,
           ranges=[dict(introduced=None, fixed='2.0.0')])
SCAN = '/deployments/a/scans'
CHANGE = '/deployments/a/changes'
FLAG = '/advisories/A/exploited'
seq = itertools.count()
local = threading.local()
connections = []


def call(path, body=None, token='o', key=None, expect=200):
    if not hasattr(local, 'conn'):
        local.conn = http.client.HTTPConnection('127.0.0.1', PORT, timeout=11)
        connections.append(local.conn)
    headers = {'Authorization': 'Bearer '+token}
    if key != '':
        headers['Idempotency-Key'] = key if key is not None else str(next(seq))
    raw = body if isinstance(body, bytes) or body is None else json.dumps(body).encode()
    start = time.monotonic()
    local.conn.request('GET' if body is None else 'POST', path, raw, headers)
    res = local.conn.getresponse()
    data = res.read()
    elapsed = time.monotonic()-start
    assert elapsed < (10 if path in ('/_test/import', '/_test/reset') else 1), (path, elapsed)
    assert res.getheader('Content-Type').startswith('application/json')
    obj = json.loads(data) if data else None
    actual = res.status
    if actual >= 400:
        actual = obj['error']['code']
        assert obj['error']['message']
        assert res.status == dict(validation_failed=422, not_found=404, unauthenticated=401,
                                  forbidden=403).get(actual, 409)
    if expect is None:
        return actual, elapsed
    assert actual == expect, (path, expect, actual, obj)
    return obj


def reset(b=RESET):
    assert call('/_test/reset', b, expect=204) is None


def scan(day, v):
    return dict(day=day, packages=[dict(package='z', version=v)] if v else [])


class API(unittest.TestCase):
    def setUp(self):
        reset()

    def tearDown(self):
        while connections:
            connections.pop().close()
        if hasattr(local, 'conn'):
            del local.conn

    def test_validation(self):
        for bad in [dict(RESET, teams=RESET['teams']*2), dict(RESET, ops_token='f'),
                    dict(RESET, deployments=[dict(RESET['deployments'][0], windows=[1, 1])]),
                    dict(RESET, teams=[dict(team_id='a', token='t', extra=0)])]:
            call('/_test/reset', bad, expect='validation_failed')
        for bad in [b'{', b'[]', {}, dict(REL, day=True), dict(REL, day=1.0),
                    dict(REL, package='Z'), dict(REL, extra=0), b'{"day":1e1}'] + [
                        dict(REL, version=x) for x in ['01.2.3','1.2.3 ','v1.2.3','1.2.3.4',
                                                      '1000000000.2.3', None, '1.1.1\n']]:
            call('/releases', bad, 'f', 'valid', 'validation_failed')
        for key in ['', 'x'*201]:
            call('/releases', REL, 'f', key, 'validation_failed')
        call('/releases', REL, 'f', 'valid', 201)
        for r in [{}, dict(fixed=None), dict(fixed='1.1.1', introduced='1.1.1'),
                  dict(fixed=None, introduced=None, extra=True)]:
            call('/advisories', dict(ADV, ranges=[r]), 'f', expect='validation_failed')
        call(CHANGE, dict(day=0), expect='validation_failed')
        call(SCAN, dict(day=0, packages=scan(0,'1.9.0')['packages']*2), 's', expect='validation_failed')
        reset(dict(RESET, teams=[], deployments=[]))
        self.assertEqual(call('/summary')['day'], 0)

    def test_access(self):
        for token, code in [('wrong','unauthenticated'), ('f','forbidden'), ('s','not_found')]:
            call('/deployments/no/scans', b'?', token, '', code)
        call('/deployments/a', token='b', expect='not_found')
        call('/summary', token='a', expect='forbidden')
        call('/unknown', expect='not_found')
        self.assertIsNone(call('/deployments/a', token='a')['deployment']['last_scan_day'])
        call('/exposures?deployment_id=b&limit=0', token='a', expect='not_found')
        for q in ['limit=0','limit=501','after=a/b/c','after=a/']:
            call('/exposures?'+q, expect='validation_failed')

    def test_boundaries(self):
        for invalid in [dict(day=0,role='ops',token='x'), dict(day=0,token='x'),
                        dict(day=0,team_id='a',role='feed',token='x')]:
            call('/tokens',invalid,expect='validation_failed')
        for v in ['1.9.0','1.10.0','2.0.0','3.0.0']:
            call('/releases', dict(REL,version=v), 'f', expect=201)
        for i, severity in enumerate([39,40,69,70,89,90]):
            b = dict(ADV,advisory_id=str(i),severity=severity,
                     ranges=[dict(introduced='1.9.0',fixed='1.10.0'),
                             dict(introduced='2.0.0',fixed='3.0.0')])
            call('/advisories',b,'f',expect=201)
            call('/advisories',b,'f',expect='already_exists')
        call(SCAN,scan(0,'1.9.0'),'s')
        self.assertEqual([r['fix_by'] for r in call('/exposures')['exposures']],
                         [180,90,90,30,30,7])
        self.assertFalse(call('/plans',dict(day=1,slots=1),expect=201)['plan']['upgrades'])
        call(SCAN,scan(2,'1.10.0'),'s')
        self.assertEqual(call('/summary')['open_exposures'],0)
        call(SCAN,scan(3,'2.0.0'),'s')
        self.assertEqual(call('/summary')['open_exposures'],6)
        call(CHANGE,dict(day=2**53-1,windows=[6,4]))
        self.assertEqual(call('/summary')['overdue'],6)
        self.assertEqual(call('/deployments/a')['deployment']['windows'],[6,4])

    def test_replay(self):
        call(SCAN, scan(0,'1.9.0'), 's', 'one', 'unknown_release')
        original = call('/releases', REL, 'f', 'one', 201)
        call(SCAN, scan(0,'1.9.0'), 's', 'one', 'unknown_release')
        call('/advisories', ADV, 'f', 'one', 'idempotency_key_reuse')
        call('/tokens', dict(day=2, role='feed', token='g'))
        call('/releases', REL, 'f', 'one', 'unauthenticated')
        self.assertEqual(call('/releases', dict(reversed(list(REL.items()))), 'g', 'one', 201), original)
        call('/tokens', dict(day=1, team_id='missing', token='g'), expect='stale_time')
        call('/tokens', dict(day=3, team_id='missing', token='h'), expect='not_found')
        call('/tokens', dict(day=4, role='scanner', token='f'), expect='token_taken')
        self.assertEqual(call('/summary')['day'], 2)
        reset()
        call('/releases', REL, 'f', 'one', 201)

    def test_lifecycle(self):
        for v in ['1.9.0','1.10.0','2.0.0']:
            call('/releases', dict(REL,version=v), 'f', expect=201)
        call('/advisories', ADV, 'f', expect=201)
        call(SCAN, scan(1,'1.9.0'), 's')
        call('/advisories', dict(ADV, advisory_id='B', severity=0, day=2), 'f', expect=201)
        call(SCAN, scan(3,'1.10.0'), 's')
        call(CHANGE, dict(day=8, criticality=5, windows=[2,1]))
        call(FLAG, dict(day=8), 'f')
        call(FLAG, dict(day=8), 'f', expect='already_exploited')
        self.assertEqual(call('/advisories/A')['advisory']['exploited_day'], 8)
        self.assertEqual(call('/summary')['risk'], 4500)
        first = call('/exposures?limit=1')
        self.assertTrue(first['has_more'])
        self.assertEqual(first['exposures'][0]['fix_by'], 8)
        self.assertEqual(call('/exposures?after=a/A')['exposures'][0]['opened_day'], 2)
        self.assertFalse(call('/exposures',token='b')['exposures'])
        plan = call('/plans', dict(day=9,slots=4),expect=201)['plan']
        self.assertEqual(plan['upgrades'], [dict(deployment_id='a',ecosystem='plain',package='z',version='2.0.0')])
        self.assertEqual(call('/summary'),dict(day=9,open_exposures=2,overdue=1,exploited_open=1,risk=22500))
        call(SCAN, scan(10,None),'s')
        self.assertFalse(call('/exposures')['exposures'])
        call(SCAN, scan(11,'1.9.0'),'s')
        self.assertEqual(call('/exposures')['exposures'][0]['fix_by'],18)

    def test_transfer(self):
        call('/releases',REL,'f','r',201)
        call('/advisories',ADV,'f',expect=201)
        call(SCAN,scan(0,'1.9.0'),'s')
        call('/releases',dict(REL,version='2.0.0'),'f',expect=201)
        state = call('/_test/export')
        p = call('/plans',dict(day=7,slots=1),expect=201)
        reset()
        for bad in [RESET, dict(state,schema=1),dict(state,digest='')]:
            call('/_test/import',bad,expect='validation_failed')
        self.assertEqual(call('/summary')['open_exposures'],0)
        call('/_test/import',dict(reversed(list(state.items()))),expect=204)
        call('/releases',REL,'f','r',201)
        self.assertEqual(call('/plans',dict(day=7,slots=1),expect=201),p)

    def test_history(self):
        call('/advisories',ADV,'f',expect=201)
        call(SCAN,scan(0,'1.9.0'),'s','refusal','unknown_release')
        call('/releases',REL,'f',expect=201)
        first = call(SCAN,scan(0,'1.9.0'),'s','installed')
        call(SCAN,scan(1,None),'s')
        call(SCAN,scan(2,'1.9.0'),'s')
        call('/tokens',dict(role='scanner',token='new',day=2))
        plan = call('/plans',dict(day=3,slots=1),key='plan',expect=201)
        doc = call('/_test/export')
        reset()
        call('/_test/import',doc,expect=204)
        call(SCAN,scan(0,'1.9.0'),'new','refusal','unknown_release')
        self.assertEqual(first,call(SCAN,scan(0,'1.9.0'),'new','installed'))
        self.assertEqual(plan,call('/plans',dict(day=3,slots=1),key='plan',expect=201))
        call('/tokens',dict(role='feed',token='s',day=3),expect='token_taken')
        call('/tokens',dict(role='feed',token='abc',day=2),expect='stale_time')
        self.assertEqual(call('/exposures')['exposures'][0]['opened_day'],2)
        self.assertEqual(call('/_test/export')['format'],'exposure')

    def test_concurrent(self):
        with ThreadPoolExecutor(50) as pool:
            for mode in ['release','key','plan','mixed']:
                gate = threading.Barrier(50)
                def run(i):
                    gate.wait()
                    if mode == 'mixed':
                        return call(SCAN,scan(0,'1.9.0'),'s',expect=None) if i%2 else call('/summary',expect=None)
                    if mode == 'plan':
                        return call('/plans',dict(day=0, slots=1),expect=None)
                    if mode == 'key':
                        return call('/releases',dict(REL,package='xx'),'f','duplicate',None)
                    return call('/releases',REL,'f',expect=None)
                codes,times = zip(*pool.map(run,range(50)))
                print(mode, max(times),flush=True)
                if mode == 'mixed':
                    self.assertEqual(codes.count(200),50)
                else:
                    self.assertEqual(codes.count(201),50 if mode == 'key' else 1)
                    if mode != 'key':
                        self.assertEqual(codes.count('already_planned' if mode=='plan' else 'already_released'),49)

    @unittest.skipUnless(os.getenv('LOAD_TEST'), 'opt-in load test')
    def test_volume(self):
        reset(dict(RESET, teams=[dict(team_id=str(t), token=str(t)) for t in range(20)],
                   deployments=[dict(deployment_id=str(d), team_id=str(d%20), criticality=5,
                                     windows=list(range(7))) for d in range(300)]))
        def measure(label, fn):
            start = time.monotonic()
            result = fn()
            print(label, round(time.monotonic()-start,4),flush=True)
            return result
        def release(i):
            call('/releases',dict(REL, package=str(i%100),version=f'{i//100}.0.0'),'f',expect=201)
        def publish(i):
            call('/advisories',dict(ADV, advisory_id=str(i), package=str(i%30),
                                    ranges=[dict(introduced=None,fixed='29.0.0')]),'f',expect=201)
        packages = [dict(package=str(p),version='0.0.0') for p in range(30)]
        def report(d):
            call(f'/deployments/{d}/scans',dict(day=0,packages=packages),'s')
        with ThreadPoolExecutor(16) as pool:
            list(pool.map(release,range(3000)))
            list(pool.map(report,range(300)))
            list(pool.map(publish,range(599)))
        measure('publish', lambda:publish(599))
        measure('scan',lambda:report(0))
        result = measure('plans',lambda:call('/plans',dict(day=179,slots=1000),expect=201))
        self.assertEqual(len(result['plan']['upgrades']),1000)
        page = measure('page',lambda:call('/exposures?limit=500'))
        self.assertEqual(len(page['exposures']),500)
        summary = measure('summary',lambda:call('/summary'))
        self.assertEqual(summary['open_exposures'],180000)
        doc = measure('export',lambda:call('/_test/export'))
        reset()
        measure('import',lambda:call('/_test/import',doc,expect=204))
        self.assertEqual(call('/summary'),summary)

    @unittest.skipUnless(os.getenv('KILL_TEST'), 'opt-in destructive container test')
    def test_kill(self):
        name = 'exp-s3-b-cand'
        ack = []
        def writer():
            for day in range(1,10000):
                try:
                    b = dict(REL, day=day, version=f'{day}.0.0')
                    call('/releases',b,'f',str(day),201)
                    ack.append(b)
                except (OSError,http.client.HTTPException):
                    return
        worker = threading.Thread(target=writer)
        worker.start()
        worker.join(.35)
        self.assertTrue(worker.is_alive())
        subprocess.run(['docker','kill','-s','KILL',name],check=True)
        worker.join()
        local.conn.close()
        start = time.monotonic()
        subprocess.run(['docker','start',name],check=True)
        while time.monotonic()-start < 60:
            try:
                if call('/health')['status'] == 'ok':
                    break
            except (OSError,http.client.HTTPException):
                local.conn.close()
                time.sleep(.05)
        else:
            self.fail('health timeout')
        print('healthy',time.monotonic()-start,'acknowledged',len(ack),flush=True)
        self.assertTrue(ack)
        self.assertGreaterEqual(call('/summary')['day'],ack[-1]['day'])
        for b in ack:
            self.assertEqual(call('/releases',b,'f',str(b['day']),201),dict(release=dict(b,ecosystem='plain',requires=[])))
        call(SCAN,scan(call('/summary')['day'],ack[0]['version']),'s')


if __name__ == '__main__':
    unittest.main(verbosity=2)
