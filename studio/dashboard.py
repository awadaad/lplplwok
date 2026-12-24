"""Generate a read-only local dashboard. No server, media or prompt content."""
from contextlib import closing
import html
import json
import sqlite3


def framing_note(record):
    for shot in record.get('timeline', ()):
        review = shot.get('reveal_review')
        if review:
            at = review.get('at_s', shot['t0'] + review['peak_s'])
            return f"{at:.2f}s · {review['decision']} · {review['reason']}"
    return '—'


def refresh(cache):
    with closing(sqlite3.connect(cache/'trials.sqlite3')) as db:
        rows = db.execute('SELECT job,trial,report,chosen FROM trials ORDER BY rowid DESC LIMIT 100').fetchall()
    body = []
    for job, trial, raw, chosen in rows:
        rec = json.loads(raw)
        m = rec['metrics']
        flags = ' · '.join(f'{name} {float(t):.2f}s' for name,times in m['faults_s'].items() for t in times)
        proposal = rec['proposal']
        context = proposal.get('subject_context') or {}
        basis = ' · '.join(v for v in (context.get('category'), context.get('source')) if v)
        treatment = ' · '.join(v for v in (proposal.get('preset'), proposal.get('palette')) if v)
        cells = [job[:12],trial+1,'Selected' if chosen else '—',proposal['pace'],
                 basis or '—', treatment or '—', rec.get('review_status', '—'), m['frames'],
                 m['lufs'],m['true_peak'],round(m['av_length_gap_s']*1000,1),m['over_full_scale'],
                 framing_note(rec),flags or '—']
        body.append('<tr>'+''.join('<td>'+html.escape(str(s))+'</td>' for s in cells)+'</tr>')
    page = """<!doctype html><meta charset=utf-8><meta http-equiv=refresh content=15>
<title>EditorAI • Render history</title><style>
body{background:#101820;color:#eee;font:16px system-ui;margin:4vw}h1{color:#92e7cf}
table{border-collapse:collapse;width:100%}td,th{text-align:left;padding:.8em;border-bottom:1px solid #37515a}
th{color:#aad9e4}tr:hover{background:#20323a}</style>
<h1>Render history</h1><p>Latest 100 trials, newest first. Duration gap compares decoded audio and video lengths.
A dash in the selection column can also indicate a pending decision.
Visual comparison requires agreement in both orders. Other review outcomes use technical scores.</p>
<table><tr><th>Job<th>Trial<th>Decision<th>Requested pace<th>Context<th>Preset and palette<th>Visual review<th>Frames<th>LUFS<th>dBTP<th>Gap (ms)<th>Samples above full scale<th>Framing review<th>Shot warnings</tr>"""
    path = cache/'dashboard.html'
    temp = path.with_suffix('.tmp')
    temp.write_text(page+''.join(body)+'</table>',encoding='utf-8')
    temp.replace(path)
