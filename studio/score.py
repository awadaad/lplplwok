"""Original local scores, composed from oscillators and seeded noise. No sampled recordings."""
import hashlib
import re
import wave
from pathlib import Path
import numpy as np


def compose(folder, brief, seconds):
    energetic = re.search(r'fast|sport|football|race|orbit|action|phonk', brief, re.I)
    title, beat, roots = ('Overdrive', .44, [55,55,65.41,49]) if energetic else ('Afterlight', .6, [49,61.74,73.42,55])
    rate = 48000
    path = Path(folder)/(title+'.wav')
    rng = np.random.default_rng(998 if energetic else 912)
    with wave.open(str(path),'wb') as out:
        out.setparams((2,2,rate,0,'NONE',''))
        for bar in range(int(np.ceil(seconds/(4*beat)))+2):
            stereo = np.zeros((round(4*beat*rate),2))
            root = roots[bar%4]
            for i, note in enumerate([4,6,8,9,12,9,6,8]):
                a = round(i*beat*rate/2)
                x = np.arange(len(stereo)-a)/rate
                phase = 2*np.pi*x*root
                # Withhold the bass before a new phrase.
                if i%2==0 and not (i==6 and bar%4==3):
                    bass = np.sin(phase)+.36*np.sin(phase*2)
                    drum = np.sin(2*np.pi*(49*x+2.9*(1-np.exp(-65*x)))) if i%4==0 else rng.normal(size=len(x))*.6
                    stereo[a:] += (.26*bass*np.exp(-5*x)+.58*drum*np.exp(-19*x))[:,None]
                line = .14*np.tanh(2*np.sin(note*phase))*np.exp(-9*x)
                hat = .04*rng.normal(size=len(x))*np.exp(-70*x)
                stereo[a:] += (line+hat)[:,None]*([1,.65] if i%2 else [.65,1])
            stereo[-480:] *= np.linspace(1,0,480)[:,None]
            out.writeframes((np.tanh(stereo*1.6)*31000).astype('<i2').tobytes())
    return path


def verify(reference, decoded, sr=48000):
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
        y = decoded[a:a+width+sr//10].mean(1).astype(float)
        x -= x.mean()
        energy = np.r_[0,np.cumsum(y*y)]
        norm = np.linalg.norm(x)*np.sqrt(np.maximum(0,energy[width:]-energy[:-width]))
        corr = correlate(y,x,mode='valid',method='fft')/(norm+1e-8)
        k = int(np.argmax(corr))
        matches.append(round(float(corr[k]),3))
        delays.append(k)
    valid = [k for k,m in zip(delays,matches) if m>.30]
    ok = len(valid)>=4 and sum(abs(k-np.median(valid))<=48 for k in valid)>=4
    return dict(verified=bool(ok),matches=matches,delay_samples=delays)


def excerpt(music, total, sound):
    if music is None:
        return None, {}
    a = int(music['start']*48000)
    audio = music['audio'][a:a+round(total*48000)]
    return audio, dict(title=(sound or {}).get('title'),source=(sound or {}).get('source'),
                       start_sample=a,samples=len(audio),sha256=hashlib.sha256(audio.tobytes()).hexdigest())
