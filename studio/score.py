"""Existing-recording provenance and waveform verification."""
import hashlib
import numpy as np


def verify(reference, decoded, sr=48000, exact=False):
    """Normalized waveform match across distributed windows, including encoder/limiter delay."""
    from scipy.signal import correlate
    if reference is None:
        return {'verified':False,'matches':[]}
    n = min(len(reference),len(decoded))
    width = sr//2
    if n < 3*width:
        return {'verified':False,'matches':[]}
    matches, delays = [], []
    for a in np.linspace(0,n-width-sr//10,7,dtype=int):
        x = reference[a:a+width].mean(1).astype(float)
        left = max(0,a-sr//10)
        y = decoded[left:a+width+sr//10].mean(1).astype(float)
        x -= x.mean()
        energy = np.r_[0,np.cumsum(y*y)]
        norm = np.linalg.norm(x)*np.sqrt(np.maximum(0,energy[width:]-energy[:-width]))
        corr = correlate(y,x,mode='valid',method='fft')/(norm+1e-8)
        k = int(np.argmax(corr))
        matches.append(round(float(corr[k]),3))
        delays.append(int(k+left-a))
    valid = [k for k,m in zip(delays,matches) if m>.30]
    ok = len(valid)>=4 and sum(abs(k-np.median(valid))<=48 for k in valid)>=4
    if exact:
        ok = ok and sum(abs(k)<=sr//1000 for k in valid)>=4
    return dict(verified=bool(ok),matches=matches,delay_samples=delays)


def excerpt(music, total, sound):
    if music is None:
        return None, {}
    a = round(music['start']*48000)
    audio = np.asarray(music['audio'][a:a+round(total*48000)])
    # The reference outlives the source analysis during candidate competition.
    # A short NumPy view would otherwise keep the entire decoded recording
    # alive. Own only the exact selected samples, not their backing buffer.
    if not audio.flags.owndata or not audio.flags.c_contiguous:
        audio=audio.copy(order="C")
    return audio, dict(title=(sound or {}).get('title'),source=(sound or {}).get('source'),
                       selection={k:sound[k] for k in ('artist','license','filename','id','target','auditions','trend_matches','section_reason','fit_confidence') if sound and k in sound},
                       start_sample=a,samples=len(audio),sha256=hashlib.sha256(audio.reshape(-1).view(np.uint8)).hexdigest())
