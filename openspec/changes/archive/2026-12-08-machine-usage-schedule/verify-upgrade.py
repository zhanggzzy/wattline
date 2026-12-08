"""Exercise the real v14 implementation against an isolated v15 upgrade/rollback."""
from io import BytesIO
from pathlib import Path
import shutil
import subprocess
import sys
import tarfile
from tempfile import TemporaryDirectory

from wattline.history import History

M1 = '4c31296d9e34e4e736b09d97671baa5852cea3b7'
SEED = """
import sqlite3
import sys
from pathlib import Path
from wattline.history import History
from wattline.resources import StorageSettings

h = History(Path(sys.argv[1]))
mode = sys.argv[2]
try:
    h.prepare()
except sqlite3.DatabaseError:
    assert mode == 'reject'
else:
    assert mode != 'reject'
    if mode == 'seed':
        a = h.save_person(None, 'Synthetic A')
        b = h.save_person(None, 'Synthetic B')
        h.save_assignees('a'*32,(a,b))
        h.save_storage('fixture-storage', StorageSettings(name='Synthetic NAS',storage_kind='nas'), ((),True))
    assert h.people_and_assignees()[1]['a'*32] == (1,2)
    assert h.load_resources()[0] == {'fixture-storage'}
finally:
    h.close()
"""


def run():
    with TemporaryDirectory() as directory:
        root = Path(directory)
        source = root/'m1'
        source.mkdir()
        code = subprocess.check_output(['git','archive',M1,'wattline'])
        with tarfile.open(fileobj=BytesIO(code)) as archive:
            archive.extractall(source,filter='data')
        data = root/'data'

        def prior(mode):
            subprocess.run([sys.executable,'-c',SEED,str(data),mode],cwd=source,check=True)

        prior('seed')
        shutil.copytree(data,root/'backup')
        for step in range(2):
            history = History(data, clock=lambda: 1_000+step)
            try:
                history.prepare()
                with history.connect(read=True) as db:
                    assert db.execute('PRAGMA user_version').fetchone() == (15,)
                    assert db.execute('SELECT tracking_enabled_at FROM assignment_history_meta').fetchone() == (1000,)
                    assert db.execute("""SELECT resource_kind,entry_kind,person_name_snapshot,started_at,start_known,observed_baseline_at
                                         FROM resource_assignment_spans ORDER BY id""").fetchall() == [
                        ('compute','person','Synthetic A',None,0,1000),
                        ('compute','person','Synthetic B',None,0,1000),
                        ('storage','shared',None,None,0,1000)]
            finally:
                history.close()
        prior('reject')
        data.rename(root/'upgraded')
        shutil.copytree(root/'backup',data)
        prior('restored')
        print('v14 -> v15 -> v14: unknown starts, 2 live assignees and Shared preserved; restart idempotent; prior code rejects upgraded data')


if __name__ == '__main__':
    run()
