"""Exercise the real v15 implementation and the v16 upgrade/rollback on fixtures."""
from io import BytesIO
from pathlib import Path
import shutil
import subprocess
import sys
import tarfile
from tempfile import TemporaryDirectory

from wattline.allocations import (
    ResourceEdit, TaskNote, read_allocation, save_batch, save_task,
)
from wattline.history import History

M2 = 'c75027054dd8a4c60225a8a57a8b30e0ff53a349'
PRIOR = """
import sqlite3
import sys
from pathlib import Path
from wattline.history import History

mode = sys.argv[2]
with_source = History(Path(sys.argv[1]),clock=lambda:1000)
try:
    with_source.prepare()
except sqlite3.DatabaseError:
    assert mode == 'reject'
else:
    assert mode != 'reject'
    if mode == 'seed':
        alice = with_source.save_person(None,'Synthetic A')
        with_source.save_assignees('a'*32,(alice,))
    with with_source.connect(read=True) as db:
        assert db.execute('PRAGMA user_version').fetchone() == (15,)
        assert db.execute('SELECT person_name_snapshot FROM resource_assignment_spans').fetchall() == [('Synthetic A',)]
finally:
    with_source.close()
"""


def main():
    with TemporaryDirectory() as directory:
        root = Path(directory)
        source = root/'m2'
        source.mkdir()
        code = subprocess.check_output(['git','archive',M2,'wattline'])
        with tarfile.open(fileobj=BytesIO(code)) as archive:
            archive.extractall(source,filter='data')
        data = root/'data'

        def prior(mode):
            subprocess.run([sys.executable,'-c',PRIOR,str(data),mode],cwd=source,check=True)

        prior('seed')
        shutil.copytree(data,root/'backup')
        history = History(data,clock=lambda:2000)

        def spans():
            with history.connect(read=True) as db:
                return db.execute('SELECT * FROM resource_assignment_spans').fetchall()

        try:
            history.prepare()
            with history.connect(read=True) as db:
                assert db.execute('PRAGMA user_version').fetchone() == (16,)
            existing = spans()
            note = save_task(history,None,TaskNote(title='Synthetic task'),2000)
            targets = {'fixture':('compute:'+'a'*32,)}
            rev = read_allocation(history,targets)['fixture']['resource_revision']
            change = ResourceEdit(id='fixture',expected_resource_revision=rev,task_ids=[note['id']])
            result, = save_batch(history,targets,(change,),2000)
            assert result[0]['task_ids'] == [note['id']] and result[0]['person_ids'] == [1]
            assert spans() == existing
        finally:
            history.close()
        prior('reject')
        data.rename(root/'upgraded')
        shutil.copytree(root/'backup',data)
        prior('restored')
        print('v15 -> v16 -> v15: notes commit without altering spans; v15 refuses v16 and reopens its backup')


if __name__ == '__main__':
    main()
