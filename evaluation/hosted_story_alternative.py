"""One explicitly authorized, isolated hosted CPU probe; no production adoption.

Run only after review authorization on a disposable GitHub-hosted runner.
No download or inference occurs on import, validation or unit tests.
"""
import argparse
import hashlib
import json
import os
import shutil
import subprocess
import time
from pathlib import Path

from evaluation import native_story_model_compare as h

TAG="gemma4:12b-it-qat"
PIN="38044be4f923e5a55264ed7df4eaac2676651a905f735197c504045140c02bd3"
REGISTRY="https://registry.ollama.ai/v2/library/gemma4"
MANIFEST="{\"schemaVersion\":2,\"mediaType\":\"application/vnd.docker.distribution.manifest.v2+json\",\"config\":{\"mediaType\":\"application/vnd.docker.container.image.v1+json\",\"digest\":\"sha256:c014a34eec1b667dc413619832f8efd2ffb7f2e6acac5a01b077cdb649fe5d34\",\"size\":546},\"layers\":[{\"mediaType\":\"application/vnd.ollama.image.model\",\"digest\":\"sha256:faff1a63667fac17ac5e777f47114688fcefea96e220e211aaa8d62c2c4561f1\",\"size\":6975877728},{\"mediaType\":\"application/vnd.ollama.image.projector\",\"digest\":\"sha256:e70b0e5cd80323d5d588b4ed06780356b7b1ba03995a4b8164c6ae9db0ff5989\",\"size\":175115264,\"from\":\"mmproj-gemma-4-12b-it-qat-q4_0.gguf\"},{\"mediaType\":\"application/vnd.ollama.image.license\",\"digest\":\"sha256:0d542e0c8804e39aa7f37eb00da5a762149dc682d7829451287e11b938e94594\",\"size\":10174},{\"mediaType\":\"application/vnd.ollama.image.params\",\"digest\":\"sha256:56380ca2ab89f1f68c283f4d50863c0bcab52ae3f1b9a88e4ab5617b176f71a3\",\"size\":42}]}".encode()
MODEL_BYTES=7151003754
RUNTIME_VERSION="0.40.17"
RUNTIME_URL="https://github.com/ollama/ollama/releases/download/v0.40.17/ollama-linux-amd64.tar.zst"
RUNTIME_SHA="1df9d6228bac5a22e420b242708c0d10e5b886db97bab99d446a41760f4e79af"
RUNTIME_BYTES=1545470208
MIN_AVAILABLE=12*2**30
DISK_MARGIN=2*2**30
# One bounded attempt only: no automatic other model or backend.
ALTERNATE={"not_authorized_for_download":"qwen3.5:9b-q4_K_M",
    "manifest_sha256":"56671c2ab9385f9cfcb404638e32cd62d88e3501d44822208363c010179a3c90",
    "total_bytes":6550825550}
MAX_FOUR_K_SECONDS=900
MAX_EIGHT_K_SECONDS=180

def emit(event,**fields):
    print(json.dumps({"event":event,**fields},ensure_ascii=True,separators=(",",":")),flush=True)

def validate_manifest(raw):
    if hashlib.sha256(raw).hexdigest()!=PIN or raw!=MANIFEST:
        raise ValueError("Exact reviewed Gemma4 manifest changed")
    m=json.loads(raw)
    files=m["layers"]+[m["config"]]
    if sum(f["size"] for f in files)!=MODEL_BYTES:
        raise ValueError("Unexpected model bundle size")
    return files

def mem_available():
    return int(next(line.split()[1] for line in Path("/proc/meminfo").read_text().splitlines() if line.startswith("MemAvailable:")))*1024

def resources(work,need_disk,need_ram=MIN_AVAILABLE):
    avail=mem_available();free=shutil.disk_usage(work).free
    emit("RESOURCE_PREFLIGHT",available_ram_bytes=avail,free_disk_bytes=free,
         minimum_ram_bytes=need_ram,minimum_free_disk_bytes=need_disk)
    if avail<need_ram or free<need_disk:
        emit("SAFE_STOP_RESOURCE_LIMIT",alternate=ALTERNATE)
        raise RuntimeError("Insufficient bounded hosted resources; no fallback")

def digest(path):
    d=hashlib.sha256()
    with Path(path).open("rb") as f:
        for chunk in iter(lambda:f.read(2**20),b""):d.update(chunk)
    return d.hexdigest()

def verified_download(url,path,size,sha,seconds):
    path=Path(path);partial=path.with_suffix(path.suffix+".part")
    if path.exists() or partial.exists():raise ValueError("Use a new isolated download location")
    try:
        # Exact capped HTTPS download, one attempt, no external unpinned artifact.
        subprocess.run(["curl","--fail","--silent","--show-error","--location",
            "--proto","=https","--proto-redir","=https","--max-filesize",str(size),
            "--max-time",str(seconds),"--retry","0","--output",str(partial),url],check=True)
        if partial.stat().st_size!=size or digest(partial)!=sha:
            raise ValueError("Exact artifact byte count or SHA-256 mismatch")
        partial.replace(path)
        emit("VERIFIED_ARTIFACT",size_bytes=size,sha256=sha)
    finally:
        if partial.exists():partial.unlink()

def prepare_fixture(work):
    out=work/"fixture.json"
    receipt=h.prepare(out)
    assert len(receipt["cases"])==1 and receipt["cases"][0]["name"]=="procedural-box"
    if not all(p["historical_jpeg_match"] for p in receipt["cases"][0]["frames"]):
        raise ValueError("Exact historical model-input pictures did not reproduce; stop before downloads")
    emit("EXACT_SILENT_FIXTURE",**receipt)
    return out,receipt["fixture_sha256"]

def install_runtime(work):
    rt=work/"runtime";rt.mkdir()
    tar=rt/"ollama-linux-amd64.tar.zst"
    verified_download(RUNTIME_URL,tar,RUNTIME_BYTES,RUNTIME_SHA,480)
    subprocess.run(["tar","--zstd","-xf",str(tar),"-C",str(rt),
        "--exclude=lib/ollama/cuda_v12","--exclude=lib/ollama/cuda_v13",
        "--exclude=lib/ollama/cuda_v12/*","--exclude=lib/ollama/cuda_v13/*"],check=True,timeout=180)
    tar.unlink()
    return rt

def install_model(work):
    # Fetch only the exact registry metadata and five explicitly pinned blobs.
    raw=subprocess.check_output(["curl","--fail","--silent","--show-error","--location",
        "--proto","=https","--proto-redir","=https","--retry","0","--max-time","20",
        "--max-filesize","100000","-H","Accept: application/vnd.docker.distribution.manifest.v2+json",
        REGISTRY+"/manifests/12b-it-qat"],timeout=25)
    files=validate_manifest(raw)
    emit("EXACT_MODEL_MANIFEST",tag=TAG,sha256=PIN,model_bytes=MODEL_BYTES,
         layers=[{"kind":f["mediaType"],"size_bytes":f["size"],"digest":f["digest"]} for f in files])
    models=work/"models"
    blobs=models/"blobs";blobs.mkdir(parents=True)
    download_deadline=time.monotonic()+720
    for f in files:
        token=f["digest"].removeprefix("sha256:")
        remaining=int(download_deadline-time.monotonic())
        if remaining<=0:raise TimeoutError("Whole model download budget exhausted")
        verified_download(REGISTRY+"/blobs/"+f["digest"],blobs/("sha256-"+token),f["size"],token,min(remaining,720 if f["size"]>10**9 else 180))
    dest=models/"manifests"/"registry.ollama.ai"/"library"/"gemma4"/"12b-it-qat"
    dest.parent.mkdir(parents=True);dest.write_bytes(raw)
    assert digest(dest)==PIN
    # Second full local verification before model is ever loaded.
    for f in files:
        path=blobs/f["digest"].replace(":","-")
        assert path.stat().st_size==f["size"] and digest(path)==f["digest"].split(":",1)[1]
    emit("MODEL_BUNDLE_VERIFIED",manifest_sha256=PIN,total_bytes=MODEL_BYTES,blob_count=len(files))
    return models

def readiness(rt,models,work):
    env=dict(os.environ,HOME=str(work/"home"),OLLAMA_MODELS=str(models),
            OLLAMA_HOST="127.0.0.1:11434",OLLAMA_NO_CLOUD="1",OLLAMA_NUM_PARALLEL="1",
            OLLAMA_MAX_LOADED_MODELS="1",OLLAMA_CONTEXT_LENGTH="4096",
            OLLAMA_KV_CACHE_TYPE="f16",CUDA_VISIBLE_DEVICES="-1",ROCR_VISIBLE_DEVICES="-1",
            OLLAMA_VULKAN="0",TELEGRAM_BOT_TOKEN="",GH_TOKEN="",GITHUB_TOKEN="")
    Path(env["HOME"]).mkdir()
    # Existing official local CPU runner only, no owner PC.
    log=(work/"ollama.log").open("wb")
    process=subprocess.Popen([str(rt/"bin"/"ollama"),"serve"],env=env,stdout=log,stderr=subprocess.STDOUT)
    try:
        for _ in range(40):
            if process.poll() is not None:raise RuntimeError("Local CPU runtime exited before readiness")
            try:
                version=h.api(11434,"version",timeout=1).get("version")
                if version:
                    if version!=RUNTIME_VERSION:raise RuntimeError("Wrong pinned local runtime version")
                    h.PINS={TAG:PIN}
                    model=h.model_pin(11434,TAG)
                    h.assert_unloaded(11434)
                    emit("CPU_RUNTIME_READY",ollama_version=version,model=model)
                    return process,log
            except OSError:pass
            time.sleep(.5)
        raise RuntimeError("Bounded local readiness failed")
    except BaseException:
        process.terminate();process.wait(timeout=15);log.close();raise

def score_context(report,expected_context):
    rows=report.get("resident_model_after") or []
    return any(m.get("digest")==PIN and m.get("context_length")==expected_context and m.get("size_vram")==0 for m in rows)

def cpu_options(ctx):
    return {"temperature":0,"seed":h.SEED,"num_ctx":ctx,"num_predict":192,
            "num_gpu":0,"num_thread":min(4,os.cpu_count() or 1)}

def bounded_calls(seconds):
    # Each call <=120 seconds, and all 4K calls together <=15 minutes.
    deadline=time.monotonic()+seconds
    original_api=h.api
    original_ask=h.ask
    records=[]
    def api(port,path,payload=None,timeout=10):
        if path=="chat":
            remaining=deadline-time.monotonic()
            if remaining<=0:raise TimeoutError("Inference wall budget exhausted")
            timeout=min(timeout,remaining)
        return original_api(port,path,payload,timeout)
    def ask(port,tag,prompt,image,schema):
        if time.monotonic()>=deadline:
            result={"image_sha256":image["sha256"],"actual_reply":None,"schema_valid":False,
                    "seconds":0,"error":"InferenceWallBudgetExhausted","not_attempted":True}
        else:result=original_ask(port,tag,prompt,image,schema)
        records.append(result)
        emit("CPU_ACTUAL_CALL",context=h.OPTIONS["num_ctx"],call_number=len(records),**result)
        return result
    h.api=api;h.ask=ask
    return original_api,original_ask,records

def unload():
    h.api(11434,"generate",{"model":TAG,"prompt":"","keep_alive":0,"stream":False},timeout=30)
    for _ in range(25):
        if not h.api(11434,"ps",timeout=2)["models"]:return
        time.sleep(.5)
    raise RuntimeError("Previous model did not unload")

def probe(work,fixture,fixture_hash):
    h.OPTIONS=cpu_options(4096)
    api,ask,records=bounded_calls(MAX_FOUR_K_SECONDS)
    try:
        result=h.run(11434,TAG,fixture,fixture_hash)
    finally:
        h.api=api;h.ask=ask
    result.update(actual_attempted_calls=sum(not r.get("not_attempted") for r in records),
                 context_cpu_residence_verified=score_context(result,4096),
                 inference_wall_cap_s=MAX_FOUR_K_SECONDS)
    emit("ACTUAL_HOSTED_4K_RESULT",receipt=result)
    # 8K is a separate representative full-panel capacity check, not a second
    # complete creative gate and not an automatic model challenger.
    if not result["context_cpu_residence_verified"]:
        emit("SAFE_STOP_8K_UNVERIFIED_4K_RESIDENCE");return False
    if not any(r.get("schema_valid") for r in records):
        emit("SAFE_STOP_8K_NO_VALID_4K_RESPONSE");return False
    unload()
    resources(work,0)
    fixture_data=h.load_fixture(fixture,fixture_hash)
    case=fixture_data["cases"][0]
    panel=next(p for p in case["panels"] if p["name"]=="correct-first")
    h.OPTIONS=cpu_options(8192)
    api,ask,_=bounded_calls(MAX_EIGHT_K_SECONDS)
    try:
        with h.MemoryMonitor() as monitor:
            receipt=h.ask(11434,TAG,h.VOTE_PROMPT+case["brief"],panel,h.VOTE_SCHEMA)
        resident=[{k:m.get(k) for k in ("name","digest","size","size_vram","context_length")} for m in h.api(11434,"ps")["models"]]
        slot=receipt.get("actual_reply")
        row=slot["row"] if slot else None
        selected=panel["rows"][row-1] if row in (1,2) else None
        comparison={"context":8192,"fixture_sha256":fixture_hash,"model_manifest_sha256":PIN,
                    "options":h.OPTIONS,"actual_response":receipt,"selected_source_ids":selected,
                    "correct_order":selected==panel["expected"],"memory":monitor.result(),"resident_model_after":resident,
                    "context_cpu_residence_verified":score_context({"resident_model_after":resident},8192),
                    "model_reverified":h.model_pin(11434,TAG)["digest"]==PIN,
                    "complete_8k_semantic_gate_run":False,"creative_quality_proven":False}
        emit("ACTUAL_HOSTED_8K_CAPACITY_PROBE",receipt=comparison)
    finally:
        h.api=api;h.ask=ask
    # Preserve 4K strict semantic gate and meaningful 8K capacity, never rank
    # against native GPU latency or claim human-edit quality.
    strict=bool(result["strict_gate"] and result["context_cpu_residence_verified"] and
                comparison["context_cpu_residence_verified"] and comparison["model_reverified"] and
                receipt["schema_valid"] and comparison["correct_order"])
    emit("INDEPENDENT_GEMMA4_BOX_GATE",passed=strict,creative_quality_proven=False,
         actual_4k_full=result["strict_gate"],actual_8k_representative=comparison["correct_order"])
    return strict

def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument("--work",required=True)
    args=parser.parse_args();work=Path(args.work).resolve()
    # Fail closed outside the explicitly authorized disposable hosted workflow.
    if os.environ.get("GITHUB_ACTIONS")!="true" or os.environ.get("RUNNER_OS")!="Linux" or os.environ.get("EDITORAI_APPROVED_MANIFEST")!=PIN:
        raise RuntimeError("No explicitly approved disposable hosted execution")
    if list(work.iterdir()):raise ValueError("Expected new empty isolated working directory")
    validate_manifest(MANIFEST)
    resources(work,max(4*RUNTIME_BYTES,MODEL_BYTES+3*RUNTIME_BYTES)+DISK_MARGIN)
    fixture,fixture_hash=prepare_fixture(work)
    rt=install_runtime(work)
    resources(work,MODEL_BYTES+DISK_MARGIN)
    models=install_model(work)
    resources(work,0)
    process,log=readiness(rt,models,work)
    try:passed=probe(work,fixture,fixture_hash)
    finally:
        process.terminate()
        try:process.wait(timeout=15)
        except subprocess.TimeoutExpired:process.kill();process.wait(timeout=5)
        log.close()
    raise SystemExit(0 if passed else 1)

if __name__=="__main__":main()
