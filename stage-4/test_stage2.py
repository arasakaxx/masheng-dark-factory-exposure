"""Stage 2 protocol checks against a disposable service."""
import os
import subprocess
import threading
import time
import unittest
from concurrent.futures import ThreadPoolExecutor

from test_api import ADV, RESET, REL, SCAN, call, reset, local, connections
from versions import version


class Versions(unittest.TestCase):
    def test_order(self):
        for eco, sequence in {
            'plain':'0.0.0 1.2.3 1.10.0 999999999.0.0',
            'wren':'1.0.0-- 1.0.0-01a 1.0.0-a 1.0.0-a.a 1.0.0-a.2 1.0.0-a.10 1.0.0-0 1.0.0+001',
            'heron':'2.dev0 2a1 2b0 2rc1 2rc2 2 2.post1 2.0.0.0.1 1!0',
            'crane':'1~rc1 1 1-2 1-10 1A 1a~ 1a 1a1 1.0 1.0.0 1+ 1:0',
        }.items():
            keys = [version(v,eco) for v in sequence.split()]
            self.assertEqual(keys, sorted(set(keys)))
        for eco, a, b in [('heron','2','0!2.0'), ('wren','1.0.0','1.0.0+1-x'),
                          ('crane','1.00','0:01.0-000'), ('crane','1a','1a0')]:
            self.assertEqual(version(a,eco),version(b,eco))

    def test_grammar(self):
        for eco, bad in {
            'plain':'01.0.0 1 1.2.3+1 1.2.3.4',
            'heron':'2.0rc 2.0rc01 2.0-rc1 2.0.rc1 2.0a1.post1 v2.0 1.2.3.4.5.6 00!1',
            'wren':'1.0.0-01 1.0.0-1234567890 1.0.0-. 1.0.0+ 1.0.0-rc..a',
            'crane':'a 1- 1-a-b 00:1 1-0000000000 1.2! 1234567890',
        }.items():
            for v in bad.split()+['１.0.0','1.0.0\n',' 1.0.0','1.0.0+'+'x'*59]:
                with self.assertRaises(ValueError,msg=(eco,v)):
                    version(v,eco)
        version('1.0.0+'+'x'*58,'wren')


def release(v, eco='heron', **kw):
    return dict(REL,version=v,ecosystem=eco,**kw)


def install(d='a',v='1',day=0):
    return call(f'/deployments/{d}/scans',dict(day=day,packages=[
        dict(package='z',version=v,ecosystem='heron')]),'s')


class Protocol(unittest.TestCase):
    def setUp(self):
        reset()
        for v in ['1','2','3']:
            call('/releases',release(v),'f',expect=201)
        call('/advisories',dict(ADV,ecosystem='heron'),'f',expect=201)
        for d in 'ab':
            install(d)

    def tearDown(self):
        while connections:
            connections.pop().close()
        if hasattr(local,'conn'):
            del local.conn

    def test_identity(self):
        for eco in [None, '', 2, 'Heron', [], {}]:
            call('/releases',release('1',eco),'f',expect='validation_failed')
        call('/releases',release('0!1.0'),'f',expect='already_released')
        for path in ['/releases','/yanks']:
            call(path,release('2rc01'),'f','',expect='validation_failed')
        call('/advisories',dict(ADV,ecosystem='heron',ranges=[
            dict(introduced='2',fixed='2.0')]),'f',expect='validation_failed')
        call('/releases',REL,'f',expect=201)
        call('/advisories',dict(ADV,advisory_id='B'),'f',expect=201)
        parts = [dict(package='z',version='1.9.0'),dict(package='z',version='1.0',ecosystem='heron')]
        call(SCAN,dict(day=1,packages=parts*2),'s',expect='validation_failed')
        dep = call(SCAN,dict(day=1,packages=parts),'s')['deployment']
        self.assertEqual([i['ecosystem'] for i in dep['packages']],['heron','plain'])
        page = call('/exposures?ecosystem=heron&limit=1')
        self.assertTrue(page['has_more'])
        self.assertEqual((page['exposures'][0]['version'],page['exposures'][0]['opened_day']),('1.0',0))
        self.assertFalse(call('/exposures?ecosystem=heron&after=a/A&deployment_id=b')['has_more'])
        call('/exposures?ecosystem=',expect='validation_failed')
        call('/exposures?ecosystem=&deployment_id=b',token='a',expect='not_found')

    def test_rules(self):
        yank = release('3.0')
        call('/yanks',yank,'a',expect='forbidden')
        call('/yanks',release('4'),'f',expect='unknown_release')
        self.assertEqual(call('/yanks',yank,'f','y')['yank']['version'],'3')
        call('/yanks',release('3'),'f',expect='already_yanked')
        call('/releases',release('3'),'f',expect='already_released')
        install('a','3')
        install()
        freeze = {'day':0,'deployment_id':'a','from':0,'until':3}
        call('/freezes',freeze,'s',expect='forbidden')
        call('/freezes',freeze,'b','x',expect='not_found')
        for bad in [True,0.5,-1,4]:
            call('/freezes',{**freeze,'from':bad},'o',expect='validation_failed')
        call('/freezes',freeze,'a','f',201)
        call('/freezes',freeze,'o',expect=201)
        doc = call('/_test/export')
        reset()
        call('/_test/import',doc,expect=204)
        for day,ids in [(0,'b'),(3,'b'),(7,'ab')]:
            plan = call('/plans',dict(day=day,slots=1),expect=201)['plan']
            self.assertEqual(sorted(u['deployment_id'] for u in plan['upgrades']),list(ids))
            self.assertEqual({u['version'] for u in plan['upgrades']},{'2'})
        call('/yanks',yank,'f','y')
        call('/freezes',freeze,'a','f',201)
        call('/freezes',freeze,'b','x',expect='not_found')
        call('/freezes',freeze,'o',expect='stale_time')
        call('/releases',yank,'f','y',expect='idempotency_key_reuse')

    def test_concurrency(self):
        gate = threading.Barrier(50)
        def race(i):
            group = i%5
            v = str(4 if group==0 else 3)+'.0'*(i%4)
            args = [('/releases',release(v),'f'),('/yanks',release(v),'f'),
                    ('/plans',dict(day=0,slots=1),'o'),('/releases',release('5'),'f','same'),
                    ('/summary',)][group]
            gate.wait()
            return call(*args,expect=None)
        with ThreadPoolExecutor(50) as pool:
            result = list(pool.map(race,range(50)))
        print('mixed slowest',max(t for _,t in result))
        for i,ok,err in [(0,201,'already_released'),(1,200,'already_yanked'),(2,201,'already_planned')]:
            codes = [c for c,_ in result[i::5]]
            self.assertEqual((codes.count(ok),codes.count(err)),(1,9))
        self.assertTrue(all(c==201 for c,_ in result[3::5]))
        self.assertTrue(all(c==200 for c,_ in result[4::5]))

    @unittest.skipUnless(os.getenv('KILL_TEST'), 'requires exp-s4-b-cand')
    def test_restart(self):
        ack = []
        def write():
            for day in range(1,10000):
                operations = [('/releases',release(str(day+3),day=day),'f',201),
                              ('/yanks',release(str(day+3),day=day),'f',200),
                              ('/freezes',{'deployment_id':'b','from':day,'until':day,'day':day},'b',201),
                              (SCAN,dict(day=day,packages=[dict(ecosystem='heron',package='z',version='1.0')]),'s',200)]
                for path,body,token,status in operations:
                    args = path,body,token,str(day)+path,status
                    try:
                        ack.append((args,call(*args)))
                    except (OSError,ConnectionError):
                        return
        worker = threading.Thread(target=write)
        worker.start()
        worker.join(.4)
        self.assertTrue(worker.is_alive())
        restart()
        worker.join()
        self.assertGreater(len(ack),4)
        self.assertGreaterEqual(call('/summary')['day'],ack[-1][0][1]['day'])
        for args,reply in ack:
            self.assertEqual(call(*args),reply)
        print('acknowledged',len(ack))


def restart():
    name = 'exp-s4-b-cand'
    subprocess.run(['docker','kill','-s','KILL',name],check=True)
    if hasattr(local,'conn'):
        local.conn.close()
    start = time.monotonic()
    subprocess.run(['docker','start',name],check=True)
    while time.monotonic()-start < 60:
        try:
            call('/health')
            print('restart',round(time.monotonic()-start,3))
            return
        except OSError:
            local.conn.close()
            time.sleep(.05)
    raise AssertionError('health timeout')


@unittest.skipUnless(os.getenv('UPGRADE_TEST'), 'requires stage 1 on 18082')
class Upgrade(unittest.TestCase):
    def test_bytes(self):
        import httpx
        with httpx.Client(base_url='http://127.0.0.1:18082') as old, httpx.Client(
                base_url='http://127.0.0.1:18080') as cur:
            assert old.post('/_test/reset',json=RESET).status_code == 204
            def replay(client):
                replies = []
                for i,(path,body,token) in enumerate([
                    ('/releases',REL,'f'),('/releases',REL,'f'),
                    ('/releases',dict(REL,version='2.0.0'),'f'),
                    ('/advisories',ADV,'f'),(SCAN,dict(day=0,packages=[
                        dict(package='z',version='1.9.0')]),'s'),
                    ('/plans',dict(day=3,slots=1),'o')]):
                    res = client.post(path,json=body,headers={'Authorization':'Bearer '+token,
                                                               'Idempotency-Key':str(i)})
                    replies.append((res.status_code,res.content))
                self.assertEqual([s for s,_ in replies],[201,409,201,201,200,201])
                return replies
            expected = replay(old)
            call('/_test/import',old.get('/_test/export').json(),expect=204)
            self.assertEqual(replay(cur),expected)
            self.assertEqual(call('/exposures')['exposures'][0]['ecosystem'],'plain')
            restart()
            self.assertEqual(replay(cur),expected)
            call('/_test/import',call('/_test/export'),expect=204)
            self.assertEqual(replay(cur),expected)
