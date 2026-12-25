"""Small durable journal for Telegram jobs. One worker consumes jobs in order."""
import json
import sqlite3
import uuid
from contextlib import closing
from pathlib import Path


class JobJournal:
    def __init__(self, path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with closing(self.connect()) as db, db:
            db.execute("CREATE TABLE IF NOT EXISTS jobs (seq INTEGER PRIMARY KEY AUTOINCREMENT, "
                       "id TEXT NOT NULL UNIQUE, payload TEXT NOT NULL, state TEXT NOT NULL)")
            db.execute("CREATE TABLE IF NOT EXISTS accepted (bot TEXT NOT NULL, update_id INTEGER NOT NULL, "
                       "PRIMARY KEY(bot,update_id))")

    def connect(self):
        return sqlite3.connect(str(self.path), timeout=10)

    def add(self, job, event=None):
        if event is not None:
            if (not isinstance(event, tuple) or len(event) != 2 or not isinstance(event[0], str)
                    or not event[0].isdigit() or len(event[0]) > 24 or type(event[1]) is not int
                    or not 0 <= event[1] < 2**63):
                raise ValueError("Invalid update identifier")
        item = dict(job, _queue_id=uuid.uuid4().hex)
        payload = json.dumps(item, ensure_ascii=True)
        with closing(self.connect()) as db, db:
            if event is not None:
                inserted = db.execute("INSERT OR IGNORE INTO accepted(bot,update_id) VALUES (?,?)", event)
                if inserted.rowcount == 0:
                    return None
            db.execute("INSERT INTO jobs(id,payload,state) VALUES (?,?,?)",
                       (item["_queue_id"], payload, "queued"))
        return item

    def contains(self, job_id):
        with closing(self.connect()) as db:
            return db.execute("SELECT 1 FROM jobs WHERE id=?", (job_id,)).fetchone() is not None

    def claim(self, job_id):
        with closing(self.connect()) as db, db:
            return db.execute("UPDATE jobs SET state='running' WHERE id=? AND state='queued'", (job_id,)).rowcount == 1

    def update(self, job):
        payload = json.dumps(job, ensure_ascii=True)
        with closing(self.connect()) as db, db:
            return db.execute("UPDATE jobs SET payload=? WHERE id=?",
                              (payload, job["_queue_id"])).rowcount == 1

    def finish(self, job_id):
        with closing(self.connect()) as db, db:
            db.execute("DELETE FROM jobs WHERE id=?", (job_id,))

    @staticmethod
    def _decode(rows):
        jobs = []
        for job_id, raw in rows:
            item = json.loads(raw)
            if not isinstance(item, dict) or item.get("_queue_id") != job_id:
                raise ValueError("Invalid persisted job")
            jobs.append(item)
        return jobs

    def pending(self):
        with closing(self.connect()) as db:
            rows = db.execute("SELECT id,payload FROM jobs ORDER BY seq").fetchall()
        return self._decode(rows)

    def jobs_for_chat(self, chat):
        """One FIFO snapshot scoped to an exact private recipient."""
        if type(chat) is not int or chat <= 0:
            raise ValueError("Invalid job recipient")
        with closing(self.connect()) as db:
            rows = db.execute("SELECT id,payload,state FROM jobs ORDER BY seq").fetchall()
        found = []
        for job_id, raw, state in rows:
            job, = self._decode([(job_id, raw)])
            if type(job.get("chat")) is int and job["chat"] == chat:
                if state not in ("queued", "running"):
                    raise ValueError("Invalid job state")
                found.append((job, state))
        return found

    def cancel_exact(self, job_id, chat, expected):
        """Atomically remove only the scoped job in the expected state.
        Keep accepted Telegram event records so replay cannot resurrect it.
        Removing a running row also makes its crash marker non-recoverable.
        """
        if (type(job_id) is not str or len(job_id) != 32 or
                any(ch not in "0123456789abcdef" for ch in job_id) or
                type(chat) is not int or chat <= 0 or expected not in ("queued", "running")):
            raise ValueError("Invalid cancellation scope")
        with closing(self.connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT payload,state FROM jobs WHERE id=?", (job_id,)).fetchone()
            if row is None or row[1] != expected:
                return False
            job, = self._decode([(job_id, row[0])])
            if type(job.get("chat")) is not int or job["chat"] != chat:
                return False
            return db.execute("DELETE FROM jobs WHERE id=? AND state=?", (job_id, expected)).rowcount == 1

    def recover(self):
        """Requeue jobs left in progress after the previous process exited."""
        with closing(self.connect()) as db, db:
            db.execute("UPDATE jobs SET state='queued' WHERE state='running'")
            rows = db.execute("SELECT id,payload FROM jobs ORDER BY seq").fetchall()
            return self._decode(rows)
