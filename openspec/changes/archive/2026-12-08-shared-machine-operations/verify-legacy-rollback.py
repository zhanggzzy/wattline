"""Upgrade a synthetic v13 data directory and restore it to the real old code."""
from io import BytesIO
from pathlib import Path
import shutil
import sqlite3
import subprocess
import sys
import tarfile
from tempfile import TemporaryDirectory

from wattline.history import History
from wattline.history_schema import SCHEMA_VERSION


BASE = '1de6557c624cbd1a631d38d68f9f2df6d5ca1620'
OLD = """
from pathlib import Path
import sys
import sqlite3
from wattline.history import History, WARM_MS

mode, root = sys.argv[1:]
h = History(Path(root))
key = 'a'*32
try:
    if mode == 'reject':
        try:
            h.prepare()
        except sqlite3.DatabaseError:
            print('v13 correctly rejects upgraded data')
        else:
            raise AssertionError('v13 silently opened newer storage')
        raise SystemExit(0)
    h.prepare()
    if mode == 'seed':
        h.set_alias(key, 'Portable synthetic node')
        person = h.save_person(None, 'Synthetic operator')
        h.save_assignees(key, (person,))
        for at in (1000, 3000, WARM_MS):
            h.append(key,'fixture',{'source':'ssh','observed_at':at,'received_at':at,'boot':'fixture',
                                    'status':'normal','metrics':{'cpu_percent':35}})
        cutoff = 2000
        slot = WARM_MS + cutoff
        assert h.begin_archive(slot) == slot
        assert h.pack(4000) == 2
        export = h.export(cutoff)
        h.finish_archive(slot, cutoff, export)
    with h.connect(read=True) as db:
        assert db.execute('PRAGMA user_version').fetchone() == (13,)
        assert db.execute('SELECT alias FROM machine_aliases').fetchall() == [('Portable synthetic node',)]
        assert db.execute('SELECT name FROM people').fetchall() == [('Synthetic operator',)]
        assert db.execute('SELECT at FROM host_ticks').fetchall() == [(WARM_MS,)]
        assert db.execute('SELECT at FROM warm_host_ticks').fetchall() == [(3000,)]
        filename, hosts = db.execute('SELECT filename,host_count FROM cold_archives').fetchone()
        assert hosts == 1 and (h.cold_directory/filename).is_file()
    print(f'v13 {mode}: alias, directory, hot row and indexed cold archive match')
finally:
    h.close()
"""


def main():
    files = subprocess.check_output(['git','archive',BASE,'wattline'])
    with TemporaryDirectory() as directory:
        tmp = Path(directory)
        legacy = tmp/'baseline'
        legacy.mkdir()
        with tarfile.open(fileobj=BytesIO(files)) as archive:
            archive.extractall(legacy, filter='data')
        data = tmp/'data'
        backup = tmp/'backup'

        def old(action):
            subprocess.run([sys.executable, '-c', OLD, action, str(data)], cwd=legacy, check=True)

        old('seed')
        shutil.copytree(data, backup)
        history = History(data)
        try:
            assert history.prepare() == {'a'*32:'Portable synthetic node'}
            with history.connect(read=True) as db:
                assert db.execute('PRAGMA user_version').fetchone() == (SCHEMA_VERSION,)
                assert db.execute('SELECT person FROM machine_assignees').fetchall() == [(1,)]
                assert db.execute('SELECT count(*) FROM host_ticks').fetchone() == (1,)
                assert db.execute('SELECT at FROM warm_host_ticks').fetchall() == [(3000,)]
                assert db.execute('SELECT count(*) FROM feishu_delivery').fetchone() == (0,)
                filename, hosts = db.execute('SELECT filename,host_count FROM cold_archives').fetchone()
                assert hosts == 1
                assert (history.cold_directory/filename).read_bytes() == (backup/'cold'/filename).read_bytes()
            history.save_person(None, 'New only')
        finally:
            history.close()
        print(f'v{SCHEMA_VERSION} upgrade: registry and hot/cold data preserved; new state is writable', flush=True)
        old('reject')
        data.rename(tmp/'upgraded')
        shutil.copytree(backup, data)
        old('restored')
        for revision, version in (('97fc90e',14), ('0f5d26c',15)):
            candidate = tmp/f'retired-{version}'
            candidate.mkdir()
            source = subprocess.check_output(['git','archive',revision,'wattline'])
            with tarfile.open(fileobj=BytesIO(source)) as archive:
                archive.extractall(candidate, filter='data')
            retired = tmp/f'retired-data-{version}'
            subprocess.run([sys.executable, '-c',
                            'from pathlib import Path; import sys; from wattline.history import History;'
                            'h=History(Path(sys.argv[1])); h.prepare(); h.close()', str(retired)],
                           cwd=candidate, check=True)
            bad = History(retired)
            try:
                bad.prepare()
                raise AssertionError('retired schema was opened')
            except sqlite3.DatabaseError as error:
                assert 'Retired AN-310' in str(error)
                with bad.connect(read=True) as db:
                    assert db.execute('PRAGMA user_version').fetchone() == (version,)
                    assert db.execute("SELECT name FROM sqlite_master WHERE name='machine_claims'").fetchone()
                print(f'Retired v{version}: rejected without changing table layout or user_version')
            finally:
                bad.close()


if __name__ == '__main__':
    main()
