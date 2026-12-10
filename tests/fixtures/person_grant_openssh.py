"""Disposable Linux fixture. Run only in a --network none container as root."""
import asyncio
import json
import os
from pathlib import Path
import pwd
import subprocess
import sys
from tempfile import TemporaryDirectory
import time
from types import SimpleNamespace

import httpx

from wattline.app import create_app
from wattline.config import Config, Machine
from wattline.service import Monitor
from wattline.ssh_grants import ed25519
from wattline.ssh_grant_transport import connection_info, grant_ssh
from wattline.ssh_public_key import person_public_key

ACCOUNT = 'grantfixture'
PORT = 22281


def run(*args, **kwargs):
    return subprocess.run(args, check=True, **kwargs)


def pair(root, name, kind='ed25519', *options):
    path = root/name
    run('/usr/bin/ssh-keygen','-q','-t',kind,*options,'-N','','-f',str(path))
    public = path.with_suffix('.pub').read_text().rstrip('\n')
    return path,person_public_key(public)[0]


def seed_account():
    run('/usr/sbin/useradd','-m','-s','/bin/sh',ACCOUNT)
    run('/usr/sbin/chpasswd',input=f'{ACCOUNT}:fixture-ephemeral-only\n',text=True)
    user = pwd.getpwnam(ACCOUNT)
    directory = Path(user.pw_dir)/'.ssh'
    directory.mkdir(mode=0o700)
    os.chown(directory,user.pw_uid,user.pw_gid)
    return user,directory


async def register_and_send(root, identity, target, public_keys):
    node = Machine(id='fixture',name='Synthetic Linux',mode='ssh',ssh_alias='fixture.invalid',
                   expected_host_id='a'*32)
    cfg = Config(data_dir=root/'data',machines=(node,),ssh_grants_enabled=True,
                 ssh_grants_identity_file=identity)
    monitor = Monitor(cfg)
    monitor.start_sampler = lambda _node: None
    monitor.history.prepare()
    with monitor.history.connect() as db:
        db.execute('INSERT INTO machine_observations VALUES (?,?,?,?,?)',
                   (node.history_key,'aaaaaaaa-aaaa-4aaa-aaaa-aaaaaaaaaaaa','host',None,monitor.clock()))
    monitor.history.close()
    app = create_app(cfg,monitor=monitor)

    async with app.router.lifespan_context(app), httpx.AsyncClient(
            transport=httpx.ASGITransport(app),base_url='http://127.0.0.1') as api:
        async def request(method, path, payload=None):
            response = await api.request(method,path,json=payload)
            response.raise_for_status()
            return response.json()

        person = (await request('POST','/api/people',{'name':'Grant fixture'}))['id']
        expected = set()
        for key in public_keys:
            row = await request('POST',f'/api/ssh-grants/keys/{person}',{'public_key':key+' paste fixture'})
            assert (row['public_key'],row['fingerprint']) == person_public_key(key)
            expected.add(row['fingerprint'])
        await request('PUT','/api/ssh-grants/targets/fixture',{
            **{name:target[name] for name in ('host','port','account','host_key')},
            'enabled':True,'verified':True,
        })
        preview = await request('POST','/api/ssh-grants/previews/fixture',{'action':'assign','person_ids':[person]})
        assert {key['fingerprint'] for key in preview['keys']} == expected
        await request('POST','/api/ssh-grants/confirm',{'preview_id':preview['preview_id']})
        async with asyncio.timeout(10):
            while True:
                slots = (await request('GET',f'/api/ssh-grants/history?person={person}'))['slots']
                assert all(row['status'] not in ('failed','possible','external') for row in slots), slots
                if len(slots) == len(expected) and all(row['status'] == 'written' for row in slots):
                    break
                await asyncio.sleep(.05)
        assert {row['fingerprint'] for row in slots} == expected
        assert (await request('GET','/api/ssh-grants/history?source=fixture'))['slots'] == slots
        for row in slots:
            observed = await request('POST',f"/api/ssh-grants/history/{row['id']}/inspect",{'version':row['version']})
            assert json.loads(observed['evidence']) == {'state':'observed','platform':True,'external':False}


async def exercise(root, restricted, directory, account, port):
    host,key = pair(root,'host')
    identity,provision = pair(root,'provision')
    collection,collect_key = pair(root,'collection')
    manual_key,manual_public = pair(root,'manual','rsa','-b','2048')
    receiver,receive_public = pair(root,'received')
    second,second_public = pair(root,'another')
    rsa,rsa_public = pair(root,'rsa-reader','rsa','-b','2048')
    ecdsa,ec_public = pair(root,'ecdsa-reader','ecdsa','-b','256')
    monitor = SimpleNamespace(config=SimpleNamespace(ssh_grants_identity_file=identity),
                              managed_ssh=SimpleNamespace(directory=root/'managed'))
    target = dict(host='127.0.0.1',port=port,account=ACCOUNT,host_key=key,host_fp=ed25519(key)[1])
    mark = 'wattline:'+'a'*32+':1:'
    manual = directory/'authorized_keys'
    manual.write_text('command="/bin/echo manual marker",from="127.0.0.1",restrict '+manual_public+'\n'+
                      'restrict '+collect_key+'\n')
    os.chown(manual,account.pw_uid,account.pw_gid)
    manual.chmod(0o600)
    original = manual.read_bytes()
    prefix = f'/usr/bin/env PYTHONPATH=/candidate {sys.executable} -m wattline.ssh_grant_helper --account {ACCOUNT}'
    helper = prefix + f' --manual authorized_keys --restricted {restricted}'
    def fixed_command(command):
        restricted.write_text(f'restrict,command="{command}" {provision}\n')
    fixed_command(helper)
    restricted.chmod(0o644)
    path = root/'sshd.conf'
    path.write_text(f'''Port {port}
ListenAddress 127.0.0.1
HostKey {host}
PidFile {root/'sshd.pid'}
AuthorizedKeysFile .ssh/authorized_keys .ssh/authorized_keys.wattline {restricted}
StrictModes yes
UsePAM no
PasswordAuthentication no
KbdInteractiveAuthentication no
PermitRootLogin no
AllowUsers {ACCOUNT}
''')
    run('/usr/sbin/sshd','-t','-f',str(path))
    with (root/'sshd.log').open('w+') as log:
        server = subprocess.Popen(['/usr/sbin/sshd','-D','-e','-f',str(path)],stderr=log)
        try:
            for _ in range(100):
                log.seek(0)
                if 'Server listening' in log.read():
                    break
                assert server.poll() is None
                time.sleep(.02)
            else:
                raise AssertionError('local server not ready')
            known = root/'receiver-hosts'
            known.write_text(connection_info('fixture',target)['known_hosts']+'\n')
            def login(private, cmd, *options):
                return subprocess.run(['ssh','-F','/dev/null','-T','-p',str(port),'-i',str(private),
                                       '-oBatchMode=yes','-oIdentitiesOnly=yes','-oIdentityAgent=none',
                                       '-oStrictHostKeyChecking=yes','-oGlobalKnownHostsFile=/dev/null',
                                       '-oUserKnownHostsFile='+str(known),*options,f'{ACCOUNT}@127.0.0.1',cmd],
                                      capture_output=True,timeout=8)
            platform = directory/'authorized_keys.wattline'
            assert login(receiver,'id -un').returncode != 0
            assert login(identity,'id -un').returncode != 0
            assert login(manual_key,'id -un').stdout == b'manual marker\n'
            duplicate = await grant_ssh(monitor,target,key=manual_public,marker=mark+'1')
            assert duplicate == {'state':'external','platform':False,'external':True}, duplicate
            assert not platform.exists()
            wrong = dict(target,host_key=receive_public)
            denied = await grant_ssh(monitor,wrong,key=receive_public,marker=mark+'2')
            assert denied['state'] == 'failed', denied
            assert not platform.exists()
            link = root/'bad-identity'
            link.symlink_to(identity)
            monitor.config.ssh_grants_identity_file = link
            assert (await grant_ssh(monitor,target,key=receive_public,marker=mark+'2'))['state'] == 'failed'
            monitor.config.ssh_grants_identity_file = identity
            result = await grant_ssh(monitor,target,key=receive_public,marker=mark+'2')
            assert result == {'state':'written','platform':True,'external':False}, result
            assert platform.read_text() == receive_public+' '+mark+'2\n'
            assert platform.stat().st_uid == account.pw_uid
            assert platform.stat().st_mode & 0o777 == 0o600
            assert login(receiver,'id -un').stdout.decode().strip() == ACCOUNT
            assert await grant_ssh(monitor,target,key=receive_public,marker=mark+'2') == result
            manual.write_bytes(original+('restrict '+receive_public+'\n').encode())
            assert (await grant_ssh(monitor,target,key=receive_public,marker=mark+'2')) == dict(result,external=True)
            assert (await grant_ssh(monitor,target,fingerprint=ed25519(receive_public)[1])) == {
                'state':'observed','platform':True,'external':True}
            before = platform.read_bytes()
            manual.write_bytes(original+b'not-a-valid-line\n')
            response = await grant_ssh(monitor,target,key=second_public,marker=mark+'3')
            assert response['state'] == 'failed' and platform.read_bytes() == before
            identity.chmod(0o640)
            assert (await grant_ssh(monitor,target,key=second_public,marker=mark+'3'))['state'] == 'failed'
            identity.chmod(0o600)
            manual.write_bytes(original)
            platform.unlink()
            assert (await grant_ssh(monitor,target,fingerprint=ed25519(receive_public)[1])) == {
                'state':'observed','platform':False,'external':False}
            assert not platform.exists()
            assert manual.read_bytes() == original
            # A default SSH configuration and agent cannot substitute a different key.
            os.environ['SSH_AUTH_SOCK'] = '/fixture-nonexistent-agent'
            monitor.config.ssh_grants_identity_file = second
            assert (await grant_ssh(monitor,target,key=second_public,marker=mark+'3'))['state'] == 'failed'
            assert not platform.exists()
            monitor.config.ssh_grants_identity_file = identity
            # Suppress the success receipt only after the real restricted helper ran.
            # A later fresh read confirms the earlier authorized_keys replacement happened.
            drop = restricted.parent/'drop-receipt'
            drop.write_text(f'#!/bin/sh\n{helper} >/dev/null\nexit 1\n')
            drop.chmod(0o755)
            fixed_command(str(drop))
            lost = await grant_ssh(monitor,target,key=second_public,marker=mark+'3')
            assert lost['state'] == 'possible' and second_public in platform.read_text(), lost
            fixed_command(helper)
            assert (await grant_ssh(monitor,target,fingerprint=ed25519(second_public)[1]))['platform']
            assert login(second,'id -un').stdout.decode().strip() == ACCOUNT
            assert login(rsa,'id -un').returncode != 0
            assert login(ecdsa,'id -un').returncode != 0
            old_platform = platform.read_bytes()
            await register_and_send(root,identity,target,(rsa_public,ec_public,receive_public))
            assert platform.read_bytes().startswith(old_platform)
            assert manual.read_bytes() == original
            policy = run('/usr/sbin/sshd','-T','-f',str(path),capture_output=True,text=True).stdout
            algs = next(line.split()[1].split(',') for line in policy.splitlines()
                        if line.startswith('pubkeyacceptedalgorithms '))
            assert 'ssh-rsa' not in algs and {'rsa-sha2-256','rsa-sha2-512'} <= set(algs)
            result = login(rsa,'id -un','-vvv','-oPubkeyAcceptedAlgorithms=rsa-sha2-512,rsa-sha2-256')
            assert result.returncode == 0 and result.stdout.decode().strip() == ACCOUNT, result.stderr
            signature = next(alg for alg in ('rsa-sha2-512','rsa-sha2-256')
                             if f'signing using {alg} '.encode() in result.stderr)
            assert login(ecdsa,'id -un').stdout.decode().strip() == ACCOUNT
            assert login(receiver,'id -un').stdout.decode().strip() == ACCOUNT
            print('PASS: nondefault port, verified host and separate identity, restricted command, real grant login,'
                  ' external options and coexistence, malformed source, read-only absence, path checks, and lost receipt after real write')
            print(f'PASS: API registration, exact preview, real worker and bilateral ledger, mixed-key read-back,'
                  f' signed login ({signature}, ECDSA, Ed25519), and unchanged sshd policy (no ssh-rsa)')
        finally:
            server.terminate()
            server.wait(timeout=5)
            if sys.exc_info()[0]:
                log.seek(0)
                print(log.read(),file=sys.stderr)


if __name__ == '__main__':
    if not sys.platform.startswith('linux') or os.geteuid()!=0:
        raise SystemExit('requires disposable Linux container')
    from socket import if_nameindex
    if {name for _,name in if_nameindex()} != {'lo'}:
        raise SystemExit('requires a loopback-only network namespace')
    Path('/run/sshd').mkdir(exist_ok=True)
    user,directory = seed_account()
    with TemporaryDirectory(prefix='wattline-grant-fixture-') as path, TemporaryDirectory(
            prefix='wattline-grant-restricted-',dir='/etc/ssh') as config:
        restricted = Path(config)/'key'
        restricted.parent.chmod(0o755)
        asyncio.run(exercise(Path(path),restricted,directory,user,PORT))
