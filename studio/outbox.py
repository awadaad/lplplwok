"""Private preview retry queue and acknowledged Telegram delivery receipts."""
import hashlib
import json
import math
import os
import re
import shutil
import sqlite3
import stat
import time
import uuid
from contextlib import closing
from pathlib import Path

from studio import checkpoints


def valid_payload(data):
    keys = {"chat", "caption", "width", "height", "duration", "markup", "master"}
    return (isinstance(data, dict) and set(data) == keys and type(data["chat"]) is int and data["chat"] != 0
            and isinstance(data["caption"], str) and len(data["caption"]) <= 1000
            and type(data["width"]) is int and 0 < data["width"] <= 10000
            and type(data["height"]) is int and 0 < data["height"] <= 10000
            and type(data["duration"]) is int and 0 <= data["duration"] <= 3600
            and isinstance(data["markup"], dict)
            and isinstance(data["master"], str) and len(data["master"]) <= 4096)


_HEX64 = re.compile(r"[a-f0-9]{64}\Z")
_BOT = re.compile(r"[0-9]{1,20}\Z")
_FAULTS = ("black", "frozen", "flashcut", "soft", "repeat")
_REFS = ("found", "read", "watched")
_COUNTS = ("frames", "story_lost", "over_full_scale", "failed_trials")
_FLAGS = ("degraded", "silent", "intentional_silence", "soundtrack_verified", "repair_accepted")


def _count(value):
    return value if type(value) is int and 0 <= value <= 10**9 else None


def _flag(value):
    return value if type(value) is bool else None


def _number(value):
    return round(float(value), 5) if type(value) in (float, int) and 0 <= value <= 3600 and math.isfinite(value) else None


def _mapping(value):
    return value if isinstance(value, dict) else {}


def valid_required_story(data):
    """Optional numeric evidence for new acknowledgements, with no brief text."""
    fields={"narrative_requested","chronology_requested","status","anchors_required","anchors_verified",
            "unverified_checks","impulses_required","impulses_verified","chronology_status"}
    if not isinstance(data,dict) or set(data)!=fields:
        return False
    if (type(data["narrative_requested"]) is not bool or type(data["chronology_requested"]) is not bool
            or not (data["narrative_requested"] or data["chronology_requested"])):
        return False
    if data["status"] not in ("not_applicable","not_directed","unverified","partial","retained"):
        return False
    if data["chronology_status"] not in ("not_requested","unverified","consistent","violation"):
        return False
    if (data["chronology_status"]!="not_requested")!=data["chronology_requested"]:
        return False
    for key in ("anchors_required","anchors_verified","unverified_checks","impulses_required","impulses_verified"):
        if type(data[key]) is not int or not 0<=data[key]<=3:return False
    if (data["anchors_required"]!=(3 if data["narrative_requested"] else 0)
            or data["anchors_verified"]>data["anchors_required"] or data["impulses_required"]>data["anchors_required"]
            or data["impulses_verified"]>data["impulses_required"] or data["impulses_verified"]>data["anchors_verified"]):
        return False
    if data["unverified_checks"]!=max(data["anchors_required"]-data["anchors_verified"],
                                     data["impulses_required"]-data["impulses_verified"]):
        return False
    if not data["narrative_requested"]:return data["status"]=="not_applicable"
    return data["status"]!="not_applicable" and (data["status"]=="retained")==(data["unverified_checks"]==0)


def valid_preview_dimensions(value):
    return (isinstance(value,list) and len(value)==2
            and all(type(x) is int and 1<=x<=10000 for x in value))


def valid_preview_geometry(value):
    return (isinstance(value,dict) and set(value)=={"width","height","sha256"}
            and valid_preview_dimensions([value["width"],value["height"]])
            and isinstance(value["sha256"],str) and _HEX64.fullmatch(value["sha256"]) is not None)


def preview_payload_matches(payload,review):
    """New review dimensions are byte-bound, not untrusted transport hints.

    Older records remain readable, with no manufactured geometry proof.
    """
    if review is None:return True
    if not isinstance(review,dict) or not isinstance(payload,dict):return False
    if "preview_dimensions" not in review:return True
    return (valid_preview_dimensions(review["preview_dimensions"])
            and review["preview_dimensions"]==[payload.get("width"),payload.get("height")])


def valid_review(data):
    """Only compact allowlisted evidence; no titles, paths, prompts, model prose or tokens."""
    keys = {"bot", "chat", "job", "trial", "master_sha", "preview_sha", "winner", "trials",
            "counts", "flags", "faults", "references", "av_gap_s"}
    if not isinstance(data, dict) or not keys.issubset(data) or set(data)-keys-{"required_story","preview_dimensions"}:
        return False
    if "preview_dimensions" in data and not valid_preview_dimensions(data["preview_dimensions"]):return False
    if "required_story" in data and not valid_required_story(data["required_story"]):
        return False
    if not isinstance(data["bot"], str) or not _BOT.fullmatch(data["bot"]):
        return False
    if type(data["chat"]) is not int or not 0 < data["chat"] < 2**63:
        return False
    if not all(checkpoints.valid_id(data[k]) for k in ("job", "trial")):
        return False
    if not all(isinstance(data[k], str) and _HEX64.fullmatch(data[k]) for k in ("master_sha", "preview_sha")):
        return False
    if not (type(data["winner"]) is int and 0 <= data["winner"] < 4 and
            type(data["trials"]) is int and 1 <= data["trials"] <= 4):
        return False
    for key, fields, check in (("counts", _COUNTS, _count), ("flags", _FLAGS, _flag),
                               ("faults", _FAULTS, _count), ("references", _REFS, _count)):
        values = data[key]
        if not isinstance(values, dict) or set(values) != set(fields):
            return False
        if not all(v is None or check(v) is not None for v in values.values()):
            return False
    return data["av_gap_s"] is None or _number(data["av_gap_s"]) is not None


def build_review(bot, chat, job, result, roots):
    """Bind only selected render measurements to actual master/preview bytes."""
    comparison = _mapping(result.get("competition"))
    metrics = _mapping(comparison.get("metrics"))
    soundtrack = _mapping(metrics.get("soundtrack"))
    revision = _mapping(comparison.get("revision"))
    faults = _mapping(metrics.get("faults_s"))
    research = _mapping(result.get("research"))
    failed = comparison.get("failed_trials")
    data = dict(bot=bot, chat=chat, job=job, trial=comparison.get("job"),
                master_sha=checkpoints.file_record(result["path"], roots)["sha256"],
                preview_sha=checkpoints.file_record(result["preview"], roots)["sha256"],
                winner=comparison.get("winner"), trials=comparison.get("trials"),
                counts={**{k: _count(metrics.get(k)) for k in _COUNTS if k != "failed_trials"},
                        "failed_trials": _count(len(failed)) if isinstance(failed, list) else None},
                flags=dict(degraded=_flag(result.get("degraded")), silent=_flag(metrics.get("silent")),
                           intentional_silence=_flag(metrics.get("intentional_silence")),
                           soundtrack_verified=_flag(soundtrack.get("verified")),
                           repair_accepted=_flag(revision.get("accepted"))),
                faults={k: _count(len(faults[k])) if isinstance(faults.get(k), list) else None for k in _FAULTS},
                references={k: _count(research.get(k)) for k in _REFS},
                av_gap_s=_number(metrics.get("av_length_gap_s")))
    if "required_story_evidence" in metrics:
        data["required_story"]=metrics["required_story_evidence"]
    if "preview_geometry" in result:
        geometry=result["preview_geometry"]
        if not valid_preview_geometry(geometry) or geometry["sha256"]!=data["preview_sha"]:
            raise ValueError("Verified preview geometry no longer matches actual bytes")
        data["preview_dimensions"]=[geometry["width"],geometry["height"]]
    if not valid_review(data):
        raise ValueError("Invalid delivery review evidence")
    return data


def preview_matches(f, review):
    """Verify the actual opened upload stream; always rewind for Telegram retries."""
    try:
        before = os.fstat(f.fileno())
        if not stat.S_ISREG(before.st_mode):
            return False
        f.seek(0)
        digest = hashlib.file_digest(f, "sha256").hexdigest()
        after = os.fstat(f.fileno())
        return (digest == review["preview_sha"] and
                (before.st_size, before.st_mtime_ns, before.st_ctime_ns) ==
                (after.st_size, after.st_mtime_ns, after.st_ctime_ns))
    finally:
        f.seek(0)


def acknowledged(chat, response):
    """An OK result must be a video Message for the exact intended private chat."""
    if type(chat) is not int or chat <= 0 or not isinstance(response, dict):
        return None
    dest = _mapping(response.get("chat")).get("id")
    message = response.get("message_id")
    accepted = response.get("date")
    video_id = _mapping(response.get("video")).get("file_id")
    if (type(dest) is int and dest == chat and type(message) is int and 0 < message < 2**63
            and type(accepted) is int and 0 < accepted < 2**63
            and isinstance(video_id, str) and video_id.strip()):
        return message, accepted
    return None


class PreviewOutbox:
    def __init__(self, root):
        self.root = Path(root)
        self.files = self.root / "pending_previews"
        self.files.mkdir(parents=True, exist_ok=True)
        self.db = self.root / "preview_outbox.sqlite3"
        with closing(self.connect()) as db, db:
            db.execute("CREATE TABLE IF NOT EXISTS previews (id TEXT PRIMARY KEY, payload TEXT NOT NULL, "
                       "attempts INTEGER NOT NULL, next_time REAL NOT NULL)")
            # Keep the original payload/table shape compatible with pinned older
            # engines. Their sends can never create a verified review receipt.
            db.execute("CREATE TABLE IF NOT EXISTS pending_reviews (id TEXT PRIMARY KEY, evidence TEXT NOT NULL)")
            db.execute("CREATE TABLE IF NOT EXISTS deliveries (bot TEXT NOT NULL, chat INTEGER NOT NULL, "
                       "message INTEGER NOT NULL, accepted INTEGER NOT NULL, job TEXT NOT NULL, evidence TEXT NOT NULL, "
                       "PRIMARY KEY(bot,chat,message))")
            db.execute("CREATE INDEX IF NOT EXISTS delivery_job ON deliveries(bot,chat,job)")
            db.execute("DELETE FROM pending_reviews WHERE id NOT IN (SELECT id FROM previews)")

    def connect(self):
        return sqlite3.connect(str(self.db), timeout=10)

    def path(self, ident):
        if not isinstance(ident, str) or not re.fullmatch(r"[a-f0-9]{32}", ident):
            raise ValueError("Invalid preview identifier")
        return self.files / (ident + ".mp4")

    def add(self, source, payload, now=None, review=None):
        if not valid_payload(payload):
            raise ValueError("Invalid preview payload")
        if review is not None and (not valid_review(review) or review["chat"] != payload["chat"]
                                   or not preview_payload_matches(payload,review)):
            raise ValueError("Invalid pending review evidence")
        data = json.dumps(payload, ensure_ascii=True)
        ident = uuid.uuid4().hex
        final = self.path(ident)
        temporary = self.files / ("." + ident + ".tmp")
        try:
            with open(source, "rb") as src, temporary.open("wb") as dst:
                shutil.copyfileobj(src, dst, length=1024 * 1024)
                dst.flush()
                os.fsync(dst.fileno())
            if review is not None:
                with temporary.open("rb") as f:
                    if not preview_matches(f, review):
                        raise ValueError("Preview changed before queueing")
            os.replace(temporary, final)
            with closing(self.connect()) as db, db:
                db.execute("INSERT INTO previews(id,payload,attempts,next_time) VALUES (?,?,0,?)",
                           (ident, data, (time.time() if now is None else now) + 30))
                if review is not None:
                    db.execute("INSERT INTO pending_reviews VALUES (?,?)", (ident, json.dumps(review, allow_nan=False)))
        except Exception:
            temporary.unlink(missing_ok=True)
            final.unlink(missing_ok=True)
            raise
        return ident

    def due(self, now=None, limit=3):
        now = time.time() if now is None else now
        with closing(self.connect()) as db:
            rows = db.execute("SELECT p.id,p.payload,p.attempts,r.evidence FROM previews p "
                              "LEFT JOIN pending_reviews r ON p.id=r.id WHERE p.next_time <= ? "
                              "ORDER BY p.next_time,p.id LIMIT ?", (now, limit)).fetchall()
        results = []
        for ident, raw, attempts, evidence in rows:
            self.path(ident)
            try:
                data = json.loads(raw)
            except (TypeError, json.JSONDecodeError):
                data = None
            try:
                review = json.loads(evidence) if evidence is not None else None
            except (TypeError, ValueError):
                review = False
            # A corrupt JSON null is not a legacy record.
            if evidence is not None and not valid_review(review):
                review = False
            results.append(dict(id=ident, payload=data, attempts=attempts, review=review))
        return results

    def defer(self, ident, attempts, now=None):
        self.path(ident)
        delay = min(900, 30 * 2 ** min(max(0, attempts), 5))
        with closing(self.connect()) as db, db:
            db.execute("UPDATE previews SET attempts=attempts+1,next_time=? WHERE id=?",
                       ((time.time() if now is None else now) + delay, ident))

    def _record(self, db, chat, review, response):
        proof = acknowledged(chat, response)
        if not valid_review(review) or review["chat"] != chat or proof is None:
            raise ValueError("Delivery acknowledgement not verified")
        message, accepted = proof
        encoded = json.dumps(review, sort_keys=True, ensure_ascii=True, allow_nan=False)
        key = (review["bot"], chat, message)
        db.execute("INSERT OR IGNORE INTO deliveries VALUES (?,?,?,?,?,?)", (*key, accepted, review["job"], encoded))
        row = db.execute("SELECT accepted,job,evidence FROM deliveries WHERE bot=? AND chat=? AND message=?", key).fetchone()
        if row != (accepted, review["job"], encoded):
            raise ValueError("Conflicting delivery acknowledgement")
        # Bounded private history (ordering by Telegram's unique per-chat IDs,
        # not upload job order or potentially incorrect local wall clock).
        db.execute("DELETE FROM deliveries WHERE bot=? AND chat=? AND message NOT IN "
                   "(SELECT message FROM deliveries WHERE bot=? AND chat=? ORDER BY message DESC LIMIT 200)",
                   (review["bot"], chat, review["bot"], chat))

    def record_delivery(self, chat, review, response):
        with closing(self.connect()) as db, db:
            self._record(db, chat, review, response)

    def complete(self, ident, response=None, review=None):
        path = self.path(ident)
        with closing(self.connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT p.payload,r.evidence FROM previews p LEFT JOIN pending_reviews r "
                             "ON p.id=r.id WHERE p.id=?", (ident,)).fetchone()
            if row and row[1] is not None:
                saved, expected = json.loads(row[0]), json.loads(row[1])
                if (not valid_payload(saved) or not valid_review(expected) or expected != review
                        or not preview_payload_matches(saved,expected)):
                    raise ValueError("Pending review binding changed")
                self._record(db, saved["chat"], expected, response)
            elif review is not None:
                raise ValueError("No pending review binding")
            db.execute("DELETE FROM pending_reviews WHERE id=?", (ident,))
            db.execute("DELETE FROM previews WHERE id=?", (ident,))
        path.unlink(missing_ok=True)

    def has_receipt(self, chat, review):
        if not valid_review(review) or type(chat) is not int or review["chat"] != chat:
            return False
        try:
            with closing(self.connect()) as db:
                rows = db.execute("SELECT message,accepted,evidence FROM deliveries WHERE bot=? AND chat=? AND job=?",
                                  (review["bot"], chat, review["job"])).fetchall()
            for message,accepted,evidence in rows:
                try:saved=json.loads(evidence)
                except (TypeError,ValueError):continue
                if (type(message) is int and 0<message<2**63 and type(accepted) is int and 0<accepted<2**63
                        and valid_review(saved) and saved==review):
                    return True
            return False
        except (sqlite3.Error, TypeError, ValueError):
            return False

    def has_pending_review(self, chat, review):
        """An exact, byte-verified durable retry is not a delivery receipt."""
        if not valid_review(review) or type(chat) is not int or review["chat"]!=chat:
            return False
        try:
            with closing(self.connect()) as db:
                rows=db.execute("SELECT p.id,p.payload,r.evidence FROM previews p "
                                "JOIN pending_reviews r ON p.id=r.id").fetchall()
            for ident,raw,evidence in rows:
                try:
                    data=json.loads(raw);saved=json.loads(evidence)
                    if (not valid_payload(data) or data["chat"]!=chat or not valid_review(saved) or saved!=review
                            or not preview_payload_matches(data,saved)):
                        continue
                    path=self.path(ident)
                    if path.is_symlink():continue
                    with path.open("rb") as f:
                        if preview_matches(f,review):return True
                except (OSError,ValueError,TypeError):
                    continue
        except (sqlite3.Error,OSError):
            pass
        return False

    def latest_receipt(self, chat, bot):
        if type(chat) is not int or chat <= 0 or not isinstance(bot, str) or not _BOT.fullmatch(bot):
            return None
        with closing(self.connect()) as db:
            row = db.execute("SELECT message,accepted,job,evidence FROM deliveries WHERE bot=? AND chat=? "
                             "ORDER BY message DESC LIMIT 1", (bot, chat)).fetchone()
        if row is None:
            return None
        message, accepted, job, encoded = row
        review = json.loads(encoded)
        if (not valid_review(review) or (review["bot"], review["chat"], review["job"]) != (bot, chat, job) or
                type(message) is not int or message <= 0 or type(accepted) is not int or accepted <= 0):
            raise ValueError("Invalid stored delivery receipt")
        return dict(message=message, accepted=accepted, review=review)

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
