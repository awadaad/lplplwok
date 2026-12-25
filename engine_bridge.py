"""Private subprocess adapter for EditorAI 9.26+ engines. Never polls Telegram."""
import json
import os
from pathlib import Path
import queue
import sys
import threading


class DrainQueue(queue.Queue):
    def __init__(self):
        super().__init__()
        self.drained=threading.Event()
        self.waiting=False

    def idle(self):
        # The single worker calls get only after finishing the previous job.
        # Inspect the queue under the same mutex used to remove its next job.
        with self.mutex:
            return self.waiting and not self.queue and not self.drained.is_set()

    def _get(self):
        self.waiting=False
        return super()._get()

    def get(self,*args,**kwargs):
        with self.mutex:
            self.waiting=True
        item=super().get(*args,**kwargs)
        if item is None:
            self.drained.set()
            raise SystemExit
        return item


def run(editor,boot,channel,reply):
    cold=boot.get('cold_start')==1
    accepted=threading.Event()
    if not cold:
        accepted.set()  # Original boot protocol from an older stable launcher.

    class Managed(editor.Bot):
        def worker(self):
            accepted.wait()
            try:
                super().worker()
            finally:
                if not self.jobs.drained.is_set():
                    self.worker_failed=True
                    self.jobs.drained.set()

        def delivery_worker(self):
            accepted.wait()
            return super().delivery_worker()

        def handle(self,msg):
            # Legacy releases ignore arguments to /cancel, which could stop an
            # innocent running edit when a queued job ID was requested.
            text=(msg.get('text') or msg.get('caption') or '') if msg else ''
            parts=text.split()
            if (len(parts)>1 and parts[0].split('@')[0].lower()=='/cancel' and
                    getattr(editor.Bot,'JOB_ID_CANCEL',False) is not True):
                sender=(msg.get('from') or {}).get('id')
                chat=msg.get('chat') or {}
                if sender==boot['owner'] and chat.get('id')==sender and chat.get('type')=='private':
                    self.send(sender,'This editor version cannot cancel by job ID. '
                                     'Plain /cancel requests cancellation of the current edit only.')
                return
            return super().handle(msg)

        def exit_with(self,chat,code,text):
            self.send(chat,'Process control is disabled during managed operation.')

        def call(self,method,*args,**kwargs):
            if method=='getMe':
                if not accepted.is_set():
                    # In supported engines getMe is the local checkpoint after
                    # native imports and before recovery, worker threads or edits.
                    reply.write(b'initialized\n')
                    reply.flush()
                    line=channel.readline(64)
                    if not line or json.loads(line)!={'start':True}:
                        raise SystemExit(1)
                    accepted.set()
                return {'username':'managed'}
            if method=='setMyCommands':
                return True
            if method=='getUpdates':
                self.ready=True
                reply.write(b'ready\n')
                reply.flush()
                while True:
                    line=channel.readline()
                    if not line:
                        raise SystemExit(0)
                    request=json.loads(line)
                    if request=={'query':'idle'}:
                        try:
                            pending=getattr(self,'album_pending',None)
                            albums=pending() if callable(pending) else bool(getattr(self,'albums',{}))
                            status=(b'blocked\n' if self.worker_failed else
                                    b'idle\n' if not albums and self.jobs.idle() else b'busy\n')
                        except Exception:
                            # Never signal a safe drain if pending work cannot
                            # be inspected (e.g. a journal read failed).
                            status=b'blocked\n'
                        reply.write(status)
                        reply.flush()
                        continue
                    return request['updates']
            return super().call(method,*args,**kwargs)

        def send(self,*args,**kwargs):
            if self.ready or threading.current_thread()!=threading.main_thread():
                return super().send(*args,**kwargs)

    bot=Managed(boot['token'])
    if bot.cfg.get('owner')!=boot['owner'] or bot.cfg.get('owner_chat')!=boot['owner']:
        raise SystemExit(1)
    bot.ready=False
    bot.worker_failed=False
    bot.jobs=DrainQueue()
    try:
        bot.run()
    finally:
        if bot.ready:
            bot.flush_albums(force=True)
            bot.jobs.put(None)
            bot.jobs.drained.wait()
        bot.rq.close()
        if bot.worker_failed:
            raise SystemExit(1)


if __name__=='__main__':
    reply=os.fdopen(os.dup(1),'wb')
    with open(os.devnull,'wb') as sink:
        os.dup2(sink.fileno(),1)
    sys.path.insert(0,str(Path(__file__).resolve().parent))
    from updater import locked
    app=Path.cwd()
    with locked(app.parent.parent/'engine-guard'):
        boot=json.loads(sys.stdin.buffer.readline())
        sys.path.insert(0,str(app))
        import editor_ai
        run(editor_ai,boot,sys.stdin.buffer,reply)
