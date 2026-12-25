"""Small durable journal for Telegram jobs. One worker consumes jobs in order."""
import json
import sqlite3
import time
import uuid
from contextlib import closing
from pathlib import Path


ALBUM_MAX_MEMBERS=10
ALBUM_MAX_GROUPS=128
ALBUM_IDLE_SECONDS=2.5


class JobPersistenceError(RuntimeError):
    """Do not acknowledge this Telegram update; durable admission is uncertain."""


class AlbumPersistenceError(JobPersistenceError):
    """An album member or promotion could not be durably committed."""


class JobJournal:
    def __init__(self, path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with closing(self.connect()) as db, db:
            db.execute("CREATE TABLE IF NOT EXISTS jobs (seq INTEGER PRIMARY KEY AUTOINCREMENT, "
                       "id TEXT NOT NULL UNIQUE, payload TEXT NOT NULL, state TEXT NOT NULL)")
            db.execute("CREATE TABLE IF NOT EXISTS accepted (bot TEXT NOT NULL, update_id INTEGER NOT NULL, "
                       "PRIMARY KEY(bot,update_id))")
            db.execute("CREATE TABLE IF NOT EXISTS album_parts (bot TEXT NOT NULL, chat INTEGER NOT NULL, "
                       "group_id TEXT NOT NULL, update_id INTEGER NOT NULL, payload TEXT NOT NULL, "
                       "received REAL NOT NULL, PRIMARY KEY(bot,update_id))")
            db.execute("CREATE INDEX IF NOT EXISTS album_parts_group ON album_parts(bot,chat,group_id,update_id)")
            db.execute("CREATE TABLE IF NOT EXISTS album_released (bot TEXT NOT NULL, chat INTEGER NOT NULL, "
                       "group_id TEXT NOT NULL, released REAL NOT NULL, PRIMARY KEY(bot,chat,group_id))")

    def connect(self):
        return sqlite3.connect(str(self.path), timeout=10)

    @staticmethod
    def validate_event(event):
        if (not isinstance(event,tuple) or len(event)!=2 or not isinstance(event[0],str)
                or not event[0].isdigit() or len(event[0])>24 or type(event[1]) is not int
                or not 0<=event[1]<2**63):
            raise ValueError("Invalid update identifier")

    def add(self, job, event=None):
        if event is not None:
            self.validate_event(event)
        item = dict(job, _queue_id=uuid.uuid4().hex)
        item.pop("preview_delivery",None)  # a new request has not attempted its own upload
        payload = json.dumps(item, ensure_ascii=True)
        with closing(self.connect()) as db, db:
            if event is not None:
                inserted = db.execute("INSERT OR IGNORE INTO accepted(bot,update_id) VALUES (?,?)", event)
                if inserted.rowcount == 0:
                    return None
            db.execute("INSERT INTO jobs(id,payload,state) VALUES (?,?,?)",
                       (item["_queue_id"], payload, "queued"))
        return item

    def album_add(self,event,chat,gid,item,caption,now=None):
        """Atomically accept an individual upload, before acknowledging Telegram.

        File IDs remain private local job metadata. No file is fetched here.
        """
        self.validate_event(event)
        if (type(chat) is not int or not 0<chat<2**63 or not isinstance(gid,str) or not 1<=len(gid)<=128
                or not isinstance(caption,str) or len(caption)>4096 or not isinstance(item,dict)
                or item.get("kind")!="tg" or not isinstance(item.get("file_id"),str)
                or not 1<=len(item["file_id"])<=2048 or not isinstance(item.get("name"),str)
                or len(item["name"])>512 or type(item.get("size")) is not int or item["size"]<0):
            raise ValueError("Invalid album member")
        payload=json.dumps(dict(item=item,caption=caption),ensure_ascii=True)
        with closing(self.connect()) as db, db:
            if db.execute("INSERT OR IGNORE INTO accepted(bot,update_id) VALUES (?,?)",event).rowcount==0:
                return False
            db.execute("INSERT INTO album_parts(bot,chat,group_id,update_id,payload,received) VALUES (?,?,?,?,?,?)",
                       (event[0],chat,gid,event[1],payload,time.time() if now is None else now))
        return True

    def album_pending(self,bot):
        with closing(self.connect()) as db:
            return db.execute("SELECT 1 FROM album_parts WHERE bot=? LIMIT 1",(bot,)).fetchone() is not None

    def album_ready(self,bot,force=False,now=None):
        """Choose complete, quiet or overflow groups without deleting any uploads.

        Oversize collections are split into bounded jobs; pressure promotes the
        oldest groups instead of silently evicting their accepted members.
        """
        now=time.time() if now is None else now
        with closing(self.connect()) as db:
            groups=db.execute("SELECT chat,group_id,count(*),max(received),min(update_id) "
                              "FROM album_parts WHERE bot=? GROUP BY chat,group_id ORDER BY min(update_id)",(bot,)).fetchall()
            excess=max(0,len(groups)-ALBUM_MAX_GROUPS)
            result=[]
            for i,(chat,gid,count,last,_) in enumerate(groups):
                pressure=i<excess
                if not (force or pressure or count>=ALBUM_MAX_MEMBERS or now-last>=ALBUM_IDLE_SECONDS or last>now+ALBUM_IDLE_SECONDS):
                    continue
                rows=db.execute("SELECT update_id,payload FROM album_parts WHERE bot=? AND chat=? AND group_id=? "
                                "ORDER BY update_id LIMIT ?",(bot,chat,gid,ALBUM_MAX_MEMBERS)).fetchall()
                late=db.execute("SELECT 1 FROM album_released WHERE bot=? AND chat=? AND group_id=?",
                                (bot,chat,gid)).fetchone() is not None
                result.append(dict(chat=chat,gid=gid,ids=[r[0] for r in rows],
                                   parts=[json.loads(r[1]) for r in rows],
                                   split=late or pressure or count>ALBUM_MAX_MEMBERS))
        return result

    def album_promote(self,bot,group,job):
        """The buffered members and the queued job change state in one transaction."""
        ids=group["ids"]
        if not ids or len(ids)>ALBUM_MAX_MEMBERS or len(set(ids))!=len(ids):
            raise ValueError("Invalid album promotion")
        item=dict(job,_queue_id=uuid.uuid4().hex)
        payload=json.dumps(item,ensure_ascii=True)
        placeholders=",".join("?" for _ in ids)
        where=f"bot=? AND chat=? AND group_id=? AND update_id IN ({placeholders})"
        args=(bot,group["chat"],group["gid"],*ids)
        with closing(self.connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            rows=db.execute("SELECT update_id FROM album_parts WHERE "+where+" ORDER BY update_id",args).fetchall()
            if [r[0] for r in rows]!=ids:
                return None  # Another promotion already committed these members.
            db.execute("INSERT INTO jobs(id,payload,state) VALUES (?,?,?)",(item["_queue_id"],payload,"queued"))
            db.execute("DELETE FROM album_parts WHERE "+where,args)
            db.execute("INSERT OR REPLACE INTO album_released(bot,chat,group_id,released) VALUES (?,?,?,?)",
                       (bot,group["chat"],group["gid"],time.time()))
            # Bounded recent-release markers warn if Telegram sends another
            # member after the quiet window. The accepted-update ledger still
            # deduplicates all completed members independently of this hint.
            db.execute("DELETE FROM album_released WHERE rowid IN (SELECT rowid FROM album_released "
                       "ORDER BY released DESC,rowid DESC LIMIT -1 OFFSET 512)")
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
            db.execute("BEGIN IMMEDIATE")
            row=db.execute("SELECT id,payload FROM jobs WHERE id=?",(job["_queue_id"],)).fetchone()
            if row is None:return False
            saved,=self._decode([row])
            if "preview_delivery" in saved or "preview_delivery" in job:
                # Generic source/progress updates cannot overwrite or invent
                # the durable transport transition, even with stale payloads.
                current=json.loads(payload)
                current.pop("preview_delivery",None)
                if "preview_delivery" in saved:current["preview_delivery"]=saved["preview_delivery"]
                payload=json.dumps(current,ensure_ascii=True)
            return db.execute("UPDATE jobs SET payload=? WHERE id=?",
                              (payload, job["_queue_id"])).rowcount == 1

    def _preview_job(self, db, job_id, chat):
        from studio.checkpoints import valid_id
        if not valid_id(job_id) or type(chat) is not int or chat<=0:
            raise ValueError("Invalid preview job identity")
        row=db.execute("SELECT id,payload FROM jobs WHERE id=?",(job_id,)).fetchone()
        if row is None:
            raise ValueError("Preview job no longer pending")
        item,=self._decode([row])
        if type(item.get("chat")) is not int or item["chat"]!=chat:
            raise ValueError("Preview job recipient mismatch")
        return item

    @staticmethod
    def _preview_state(item):
        from studio.outbox import valid_review
        if "preview_delivery" not in item:
            return None
        binding=item["preview_delivery"]
        if (not isinstance(binding,dict) or set(binding)!={"v","phase","review"} or
                type(binding["v"]) is not int or binding["v"]!=1 or
                binding["phase"] not in ("prepared","attempted") or
                not valid_review(binding["review"]) or
                (binding["review"]["job"],binding["review"]["chat"])!=(item["_queue_id"],item["chat"])):
            raise ValueError("Invalid durable preview binding")
        return binding

    def preview_state(self, job_id, chat):
        with closing(self.connect()) as db:
            return self._preview_state(self._preview_job(db,job_id,chat))

    def _bind_preview(self, job_id, chat, bot, review, phase):
        from studio.outbox import valid_review
        if not valid_review(review) or (review["job"],review["chat"],review["bot"])!=(job_id,chat,bot):
            raise ValueError("Preview binding identity mismatch")
        with closing(self.connect()) as db,db:
            db.execute("BEGIN IMMEDIATE")
            item=self._preview_job(db,job_id,chat)
            before=self._preview_state(item)
            if phase=="prepared":
                # A prepared render can be replaced after a no-attempt restart.
                # An attempted upload can never be silently rebound/resent.
                if before and before["phase"]!="prepared":
                    raise ValueError("Preview already attempted")
            elif before!={"v":1,"phase":"prepared","review":review}:
                raise ValueError("Preview was not prepared with these exact bytes")
            binding={"v":1,"phase":phase,"review":review}
            item["preview_delivery"]=binding
            if db.execute("UPDATE jobs SET payload=? WHERE id=?",(json.dumps(item,ensure_ascii=True),job_id)).rowcount!=1:
                raise ValueError("Preview binding not committed")
        return binding

    def prepare_preview(self, job_id, chat, bot, review):
        return self._bind_preview(job_id,chat,bot,review,"prepared")

    def attempt_preview(self, job_id, chat, bot, review):
        return self._bind_preview(job_id,chat,bot,review,"attempted")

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
