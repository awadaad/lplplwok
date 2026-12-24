"""Locally retain failed Telegram previews for bounded retry."""
import json
import os
import re
import shutil
import sqlite3
import time
import uuid
from contextlib import closing
from pathlib import Path


def valid_payload(data):
    keys = {"chat", "caption", "width", "height", "duration", "markup", "master"}
    return (isinstance(data, dict) and set(data) == keys and type(data["chat"]) is int and data["chat"] != 0
            and isinstance(data["caption"], str) and len(data["caption"]) <= 1000
            and type(data["width"]) is int and 0 < data["width"] <= 10000
            and type(data["height"]) is int and 0 < data["height"] <= 10000
            and type(data["duration"]) is int and 0 <= data["duration"] <= 3600
            and isinstance(data["markup"], dict)
            and isinstance(data["master"], str) and len(data["master"]) <= 4096)


class PreviewOutbox:
    def __init__(self, root):
        self.root = Path(root)
        self.files = self.root / "pending_previews"
        self.files.mkdir(parents=True, exist_ok=True)
        self.db = self.root / "preview_outbox.sqlite3"
        with closing(self.connect()) as db, db:
            db.execute("CREATE TABLE IF NOT EXISTS previews (id TEXT PRIMARY KEY, payload TEXT NOT NULL, "
                       "attempts INTEGER NOT NULL, next_time REAL NOT NULL)")

    def connect(self):
        return sqlite3.connect(str(self.db), timeout=10)

    def path(self, ident):
        if not isinstance(ident, str) or not re.fullmatch(r"[a-f0-9]{32}", ident):
            raise ValueError("Invalid preview identifier")
        return self.files / (ident + ".mp4")

    def add(self, source, payload, now=None):
        if not valid_payload(payload):
            raise ValueError("Invalid preview payload")
        data = json.dumps(payload, ensure_ascii=True)
        ident = uuid.uuid4().hex
        final = self.path(ident)
        temporary = self.files / ("." + ident + ".tmp")
        try:
            with open(source, "rb") as src, temporary.open("wb") as dst:
                shutil.copyfileobj(src, dst, length=1024 * 1024)
                dst.flush()
                os.fsync(dst.fileno())
            os.replace(temporary, final)
            with closing(self.connect()) as db, db:
                db.execute("INSERT INTO previews(id,payload,attempts,next_time) VALUES (?,?,0,?)",
                           (ident, data, (time.time() if now is None else now) + 30))
        except Exception:
            temporary.unlink(missing_ok=True)
            final.unlink(missing_ok=True)
            raise
        return ident

    def due(self, now=None, limit=3):
        now = time.time() if now is None else now
        with closing(self.connect()) as db:
            rows = db.execute("SELECT id,payload,attempts FROM previews WHERE next_time <= ? "
                              "ORDER BY next_time,id LIMIT ?", (now, limit)).fetchall()
        results = []
        for ident, raw, attempts in rows:
            self.path(ident)
            try:
                data = json.loads(raw)
            except (TypeError, json.JSONDecodeError):
                data = None
            results.append(dict(id=ident, payload=data, attempts=attempts))
        return results

    def defer(self, ident, attempts, now=None):
        self.path(ident)
        delay = min(900, 30 * 2 ** min(max(0, attempts), 5))
        with closing(self.connect()) as db, db:
            db.execute("UPDATE previews SET attempts=attempts+1,next_time=? WHERE id=?",
                       ((time.time() if now is None else now) + delay, ident))

    def complete(self, ident):
        path = self.path(ident)
        with closing(self.connect()) as db, db:
            db.execute("DELETE FROM previews WHERE id=?", (ident,))
        path.unlink(missing_ok=True)

    def contains_master(self,chat,master):
        with closing(self.connect()) as db:
            rows=db.execute("SELECT id,payload FROM previews").fetchall()
        for ident,raw in rows:
            try: data=json.loads(raw)
            except (TypeError,ValueError): continue
            if valid_payload(data) and data["chat"]==chat and data["master"]==str(master) and self.path(ident).is_file():
                return True
        return False

    def count(self):
        with closing(self.connect()) as db:
            return db.execute("SELECT count(*) FROM previews").fetchone()[0]
