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

    def connect(self):
        return sqlite3.connect(str(self.path), timeout=10)

    def add(self, job):
        item = dict(job, _queue_id=uuid.uuid4().hex)
        payload = json.dumps(item, ensure_ascii=True)
        with closing(self.connect()) as db, db:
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

    def recover(self):
        """Requeue jobs left in progress after the previous process exited."""
        with closing(self.connect()) as db, db:
            db.execute("UPDATE jobs SET state='queued' WHERE state='running'")
            rows = db.execute("SELECT id,payload FROM jobs ORDER BY seq").fetchall()
            return self._decode(rows)
