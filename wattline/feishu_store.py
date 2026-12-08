"""Durable outbound incident state and short-lived inbound deduplication."""
import sqlite3


FEISHU_SCHEMA = (
    """CREATE TABLE feishu_channel (
        id INTEGER PRIMARY KEY CHECK(id=1), destination TEXT NOT NULL, enabled_at INTEGER NOT NULL
    )""",
    """CREATE TABLE feishu_delivery (
        alert INTEGER NOT NULL REFERENCES alerts(id) ON DELETE CASCADE,
        phase TEXT NOT NULL, label TEXT NOT NULL, observed_at INTEGER NOT NULL,
        attempts INTEGER NOT NULL DEFAULT 0, next_at INTEGER NOT NULL, sent_at INTEGER,
        PRIMARY KEY(alert, phase)
    ) WITHOUT ROWID""",
    'CREATE INDEX feishu_delivery_due ON feishu_delivery(next_at) WHERE sent_at IS NULL',
    """CREATE TABLE feishu_seen (
        digest TEXT PRIMARY KEY, expires_at INTEGER NOT NULL
    ) WITHOUT ROWID""",
    'CREATE INDEX feishu_seen_expiry ON feishu_seen(expires_at)',
)


def activate_webhook(history, destination, now):
    with history.connect() as db:
        db.execute('BEGIN IMMEDIATE')
        current = db.execute('SELECT destination FROM feishu_channel WHERE id=1').fetchone()
        if current != (destination,):
            db.execute('DELETE FROM feishu_delivery')
            db.execute('INSERT OR REPLACE INTO feishu_channel VALUES (1,?,?)', (destination, now))


def reserve_delivery(history, settings, now):
    with history.connect() as db:
        db.row_factory = sqlite3.Row
        db.execute('BEGIN IMMEDIATE')
        for resource, label in settings.published.items():
            db.execute("""
                INSERT OR IGNORE INTO feishu_delivery(alert,phase,label,observed_at,next_at)
                SELECT id,'onset',?,last_at,? FROM alerts
                WHERE resource=? AND recovered_at IS NULL AND closed_at IS NULL
                  AND first_at >= (SELECT enabled_at FROM feishu_channel WHERE id=1)
                  AND last_at-first_at >= ?
            """, (label, now, resource, settings.sustained_seconds*1000))
            db.execute("""
                INSERT OR IGNORE INTO feishu_delivery(alert,phase,label,observed_at,next_at)
                SELECT a.id,'recovery',?,a.recovered_at,?
                FROM alerts a JOIN feishu_delivery d ON a.id=d.alert AND d.phase='onset'
                WHERE a.resource=? AND d.sent_at IS NOT NULL AND a.recovered_at IS NOT NULL
                  AND d.label=?
            """, (label, now, resource, label))
        placeholders = ','.join('?' for _ in settings.published)
        candidates = db.execute(f"""
            SELECT d.*,a.resource FROM feishu_delivery d JOIN alerts a ON a.id=d.alert
            WHERE d.sent_at IS NULL AND d.next_at<=? AND d.attempts < ? AND a.closed_at IS NULL
              AND a.resource IN ({placeholders})
            ORDER BY d.next_at,d.alert,d.phase
        """, (now, settings.max_attempts, *settings.published))
        row = next((row for row in candidates if settings.published[row['resource']] == row['label']), None)
        if row is None:
            return None
        # Reserve before sending: crashes count against the retry budget.
        attempt = row['attempts'] + 1
        db.execute('UPDATE feishu_delivery SET attempts=?,next_at=? WHERE alert=? AND phase=?',
                   (attempt, now + 15000*2**(attempt-1), row['alert'], row['phase']))
        return row


def sent_delivery(history, alert, phase, now):
    with history.connect() as db:
        db.execute('UPDATE feishu_delivery SET sent_at=? WHERE alert=? AND phase=?', (now, alert, phase))


def first_message(history, digest, now):
    with history.connect() as db:
        db.execute('DELETE FROM feishu_seen WHERE expires_at<=?', (now,))
        return bool(db.execute('INSERT OR IGNORE INTO feishu_seen VALUES (?,?)',
                               (digest, now+86_400_000)).rowcount)
