"""One speech implementation. Managed Windows builds use a private interpreter for Whisper VAD."""
import contextlib
import json
import math
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import time

import numpy as np


class Cancelled(Exception):
    pass


def log(*args):
    print(time.strftime("[%H:%M:%S]"), *args, flush=True)


LANG = os.environ.get("EDITOR_LANG", "auto").strip() or "auto"
NO_WIN = 0x08000000 if os.name == "nt" else 0
FFMPEG = shutil.which("ffmpeg") or "ffmpeg"


_WHISPER = {}
SPEECH_UNAVAILABLE = ("Speech recognition unavailable or failed for this input. "
                      "No automatic model download attempted; speech-derived timing is unverified.")


SPEECH_PARTIAL = "Some invalid speech timestamps were omitted; remaining timed words are retained."


class SpeechModelUnavailable(RuntimeError):
    pass


def local_model_path(name):
    """Use only a complete existing CTranslate2 model or cached snapshot.

    Faster-Whisper 1.2.1 can separately fetch a fallback tokenizer even when
    its model resolver is local-only. Require the local tokenizer before
    constructing the model. This checks presence, not independent weight
    provenance; explicitly provision reviewed local model files beforehand.
    """
    from faster_whisper import download_model
    try:
        path=Path(name).expanduser()
        if not path.is_dir():
            if path.is_absolute() or name.startswith((".","~")) or "\\" in name:
                raise ValueError("Missing configured local speech directory")
            # This upstream helper also resolves an existing HF cache. With
            # local_files_only=True it must not retrieve any files online.
            path=Path(download_model(name,local_files_only=True,use_auth_token=False))
        path=path.resolve(strict=True)
        def present(file):
            return file.is_file() and file.stat().st_size>0
        if (not path.is_dir() or not all(present(path/file) for file in
                ("model.bin","config.json","tokenizer.json")) or
                not any(present(file) for file in path.glob("vocabulary.*"))):
            raise ValueError("Incomplete local model files")
        return str(path)
    except (OSError,ValueError,TypeError) as exc:
        raise SpeechModelUnavailable("Approved local speech model missing or incomplete (including tokenizer); no download attempted.") from exc
    except Exception as exc:
        # The installed hub client can use its own LocalEntryNotFoundError.
        raise SpeechModelUnavailable("Local speech model cache unavailable; no download attempted.") from exc


def get_whisper(force_cpu=False):
    from faster_whisper import WhisperModel
    if not force_cpu and "gpu" not in _WHISPER:
        try:
            import ctranslate2
            if ctranslate2.get_cuda_device_count() > 0:
                name = os.environ.get("EDITOR_GPU_MODEL", "large-v3")
                m_ = WhisperModel(local_model_path(name), device="cuda", compute_type="float16",local_files_only=True)
                list(m_.transcribe(np.zeros(16000, np.float32), beam_size=1)[0])   # missing CUDA libs only show here
                _WHISPER["gpu"] = m_
                log("Speech model on GPU:", name)
        except Exception as e:
            log("GPU speech model not available; checking existing CPU model:", type(e).__name__)
            _WHISPER["gpu"] = None
    if not force_cpu and _WHISPER.get("gpu") is not None:
        return _WHISPER["gpu"], "cuda"
    if "cpu" not in _WHISPER:
        name = os.environ.get("EDITOR_CPU_MODEL", "small")
        _WHISPER["cpu"] = WhisperModel(local_model_path(name), device="cpu", compute_type="int8",local_files_only=True)
        log("Speech model on CPU:", name)
    return _WHISPER["cpu"], "cpu"


def _speech_audio(path):
    """16 kHz mono float32 samples, decoded by ffmpeg. faster-whisper's own file reader goes through PyAV, and
    PyAV 14+ removed an argument it still passes ('metadata_errors') -> every file failed. Samples avoid that."""
    r = subprocess.run([FFMPEG, "-v", "error", "-i", str(path), "-vn", "-ac", "1", "-ar", "16000", "-f", "f32le", "-"],
                       capture_output=True, creationflags=NO_WIN, timeout=600)
    if r.returncode or len(r.stdout)%4:
        raise RuntimeError("Speech source decode failed or produced incomplete PCM samples")
    audio=np.frombuffer(r.stdout,np.float32)
    if not np.isfinite(audio).all():
        raise ValueError("Nonfinite decoded speech samples")
    return audio.copy()


def _time_interval(start, end, duration):
    """Finite source-local interval; tolerate only tiny end quantization."""
    try:
        if isinstance(start,bool) or isinstance(end,bool):
            return None
        a,b=float(start),float(end)
    except (ValueError,TypeError,OverflowError):
        return None
    if not (math.isfinite(a) and math.isfinite(b) and 0 <= a < duration
            and a <= b <= duration + .025):
        return None
    return (a,min(b,duration))


def _timed_result(words, sents, language, duration):
    """Keep independently valid rows; do not turn invalid model time into speech."""
    if not math.isfinite(duration) or duration <= 0:
        return ([],[],None),True
    clean_words=[];clean_sents=[];invalid=False
    for row in words:
        if not isinstance(row,dict) or not isinstance(row.get("w"),str) or not row["w"].strip():
            invalid=True;continue
        interval=_time_interval(row.get("s"),row.get("e"),duration)
        if interval is None:
            invalid=True;continue
        a,b=interval
        e=min(duration,max(b,a+.05))  # existing minimum caption duration, within actual source
        if e <= a:
            invalid=True;continue
        try:
            prob=row.get("p",0.)
            if isinstance(prob,bool):
                raise ValueError("boolean probability")
            prob=float(prob)
            if not math.isfinite(prob) or not 0<=prob<=1:
                raise ValueError("invalid probability")
        except (ValueError,TypeError,OverflowError):
            prob=0.;invalid=True
        clean_words.append(dict(s=a,e=e,w=row["w"].strip(),p=prob))
    for row in sents:
        if not isinstance(row,dict) or not isinstance(row.get("text"),str) or not row["text"].strip():
            invalid=True;continue
        interval=_time_interval(row.get("start"),row.get("end"),duration)
        if interval is None or interval[1]<=interval[0]:
            invalid=True;continue
        clean_sents.append(dict(start=interval[0],end=interval[1],text=row["text"].strip()))
    return (clean_words,clean_sents,language if isinstance(language,str) and language.strip() else None),invalid


def _transcribe(path, dur, progress, prompt=None, vad=True):
    try:
        model, dev = get_whisper()
    except Exception as e:
        log("speech recognition unavailable:", type(e).__name__)
        if progress:
            progress(SPEECH_UNAVAILABLE,stage=True)
        return [], [], None
    try:
        audio = _speech_audio(path)
    except Exception as e:
        log("could not read the audio for speech recognition:", type(e).__name__)
        if progress:
            progress(SPEECH_UNAVAILABLE,stage=True)
        return [], [], None
    if len(audio) < 1600:
        return [], [], None
    # Model times refer to decoded 16kHz mono source. A declared duration
    # alone cannot certify samples beyond the actual decode.
    duration=len(audio)/16000.
    if type(dur) in (float,int) and math.isfinite(dur) and dur>0:
        duration=min(duration,float(dur))

    def go(model, dev):
        o_ = dict(language=None if LANG == "auto" else LANG, word_timestamps=True, vad_filter=vad,
                  vad_parameters=dict(min_silence_duration_ms=500), beam_size=5 if dev == "cuda" else 1,
                  condition_on_previous_text=False, temperature=[0.0, 0.2, 0.4],
                  hallucination_silence_threshold=2.0, multilingual=True)
        if prompt:
            o_["initial_prompt"] = prompt[:800]          # the real lyrics: Whisper hears what is actually sung
        if not vad:
            o_.pop("vad_parameters", None)
        segs = info = None
        for drop in ((), ("multilingual",), ("multilingual", "hallucination_silence_threshold")):  # older versions
            try:
                segs, info = model.transcribe(audio, **{k: v for k, v in o_.items() if k not in drop})
                break
            except TypeError:
                continue
        if segs is None:
            segs, info = model.transcribe(audio, word_timestamps=True, vad_filter=True)
        words, sents = [], []
        for s in segs:
            txt = (s.text or "").strip()
            if txt:
                sents.append({"start": s.start, "end": s.end, "text": txt})
            for w in (s.words or []):
                t = (w.word or "").strip()
                if t:
                    words.append({"s": w.start, "e": w.end, "w": t,
                                  "p": getattr(w, "probability", 1.0) or 0.0})
            interval=_time_interval(s.start,s.end,duration)
            if progress and interval is not None:
                progress(None, frac=min(1.0, interval[1]/duration))
        result,invalid=_timed_result(words,sents,getattr(info,"language",None),duration)
        if invalid and progress:
            progress(SPEECH_PARTIAL if result[0] or result[1] else SPEECH_UNAVAILABLE,stage=True)
        return result

    try:
        return go(model, dev)
    except Cancelled:
        raise
    except Exception as e:
        gpu_err = re.search(r"(?i)cuda|cublas|cudnn|out of memory|gpu|device", str(e))
        if dev == "cuda" and gpu_err:
            log("GPU transcription failed, retrying on CPU:", e)
            _WHISPER["gpu"] = None
            try:
                model, dev = get_whisper(force_cpu=True)
                return go(model, dev)
            except Cancelled:
                raise
            except Exception as e2:
                log("CPU transcription failed:", type(e2).__name__)
        else:
            log("transcription failed:", type(e).__name__)  # Keep the GPU for other inputs.
    if progress:
        progress(SPEECH_UNAVAILABLE,stage=True)
    return [], [], None


def release_whisper():
    """Free the speech model's video memory before the vision AI starts (12 GB cards)."""
    if _WHISPER.get("gpu") is not None:
        _WHISPER.pop("gpu", None)
        import gc
        gc.collect()



def transcribe(path, dur, progress, prompt=None, vad=True):
    # The canonical managed runtime always lives beside its speech environment.
    slot = Path(__file__).resolve().parents[2]
    if os.name != 'nt' or Path(sys.prefix).resolve() != slot/'runtime':
        return _transcribe(path,dur,progress,prompt,vad)
    exe=slot/'speech'/'Scripts'/'python.exe'
    return isolated(exe,path,dur,progress,prompt,vad)


def isolated(exe,path,dur,progress,prompt,vad):
    request=json.dumps([str(path),dur,prompt,vad]).encode()+bytes([10])
    with subprocess.Popen([str(exe),'-I','-B',str(Path(__file__).resolve())],
                          stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,
                          creationflags=NO_WIN) as child:
        try:
            child.stdin.write(request)
            child.stdin.close()
            result=None
            for line in child.stdout:
                event=json.loads(line)
                if 'result' in event:
                    result=event['result']
                elif event in ({'notice':'speech_unavailable'},{'notice':'speech_partial'}):
                    if progress:
                        progress(SPEECH_UNAVAILABLE if event['notice']=='speech_unavailable' else SPEECH_PARTIAL,stage=True)
                elif progress:
                    progress(None,frac=event['frac'])
            if child.wait() or result is None:
                raise RuntimeError('Isolated speech worker failed')
            return tuple(result)
        except BaseException:
            if child.poll() is None:
                child.kill()
            raise


if __name__=='__main__':
    if os.name=='nt':
        torch_lib=Path(sys.prefix).parent/'runtime'/'Lib'/'site-packages'/'torch'/'lib'
        dll_handle=os.add_dll_directory(str(torch_lib))
        os.environ['PATH']=str(torch_lib)+os.pathsep+os.environ.get('PATH','')
    channel=sys.stdout
    def send(**event):
        print(json.dumps(event),file=channel,flush=True)
    with contextlib.redirect_stdout(sys.stderr):
        if sys.argv[1:]==['--smoke']:
            step=31
            try:
                if os.name=='nt':
                    import pkg_resources
                step=32
                import ctranslate2
                step=33
                from faster_whisper import WhisperModel
                from faster_whisper.vad import get_speech_timestamps
                step=34
                get_speech_timestamps(np.zeros(16000,dtype=np.float32))
            except Exception:
                raise SystemExit(step) from None
        else:
            path,dur,prompt,vad=json.loads(sys.stdin.buffer.readline())
            def report(text=None,frac=None,stage=False):
                if text==SPEECH_UNAVAILABLE:
                    send(notice='speech_unavailable')
                elif text==SPEECH_PARTIAL:
                    send(notice='speech_partial')
                elif frac is not None:
                    send(frac=frac)
            send(result=_transcribe(path,dur,report,prompt,vad))
