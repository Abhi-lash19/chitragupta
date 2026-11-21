"""Synthetic Docker upgrade/recovery/startup probe. Use only disposable tmpfs volumes.

Run with tests/ and this directory mounted read-only. Never point it at an owner library.
"""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import time
from unittest.mock import patch
from urllib.request import urlopen

from chitragupta import container, storage
from chitragupta.knowledge import briefs, engines
from chitragupta.library import LibraryRepository
from chitragupta.research import sessions
from tests.helpers import envelope, record


def main():
    database, backups = Path('/data/library.sqlite3'), Path('/backups')
    assert not database.exists(), 'only a fresh disposable tmpfs library is permitted'
    migrations = storage.migration_files(library=True)
    legacy = [(name, sql) for name, sql in migrations if not name.startswith('0015_')]
    raw = json.dumps(envelope(record(82001, text='An invented saved source about atomic database transactions.'))).encode()
    with patch.object(storage, 'migration_files', return_value=legacy):
        with LibraryRepository(database) as repo:
            repo.migrate()
            repo.commit_import('d82-recovery', raw, hashlib.sha256(raw).hexdigest())
            item = repo.list_items('d82-recovery')['items'][0]['id']
            repo.update_annotation('d82-recovery', item, {'note': 'An invented retained note'}, 0)
            # The old schema has no optional multi-source table. Construct the
            # original single-anchor session without invoking the new read path.
            with patch.object(sessions, 'source_refs', return_value=[]):
                session = sessions.create_session(repo, 'd82-recovery', question='An invented retained question',
                    anchor_item_id=item, client_operation_id='d82-recovery-session')
    result = container.migrate(database, backups)
    assert result['status'] == 'migrated' and result['check']['integrity'] == 'ok'
    with LibraryRepository(database) as repo:
        assert repo.annotation('d82-recovery', item)['note'] == 'An invented retained note'
        assert sessions.get_session(repo, 'd82-recovery', session['id'])['question'] == session['question']
        with patch.object(engines, 'ready', return_value=False):
            assert briefs.read(repo, 'd82-recovery', item)['state'] == 'extract'
    saved = container.backup(database, backups)
    restored = container.restore(saved['backup'], database, backups)
    assert restored['status'] == 'restored'
    # Capture all startup output privately: launch tokens must never enter the report.
    server = subprocess.Popen([sys.executable, '-m', 'chitragupta.container', 'serve'],
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        deadline = time.monotonic() + 60
        while time.monotonic() < deadline:
            assert server.poll() is None, 'normal server exited during startup'
            try:
                with urlopen('http://127.0.0.1:8000/api/v1/health', timeout=1) as response:
                    assert response.status == 200
                    break
            except OSError:
                time.sleep(.2)
        else:
            raise AssertionError('normal server did not become healthy')
    finally:
        server.terminate()
        server.wait(timeout=10)
    print(json.dumps({'upgrade': 'pass', 'backup_restore': 'pass', 'note_and_session_retained': True,
                      'disabled_engine_source_fallback': 'pass', 'normal_startup': 200}))


if __name__ == '__main__':
    main()
