"""Review-only hosted CPU acceptance bootstrap, never a production runtime.

No downloads or subprocesses on import. Requires explicit hosted authorization
at execution. Actual edit is performed by the exact production source and
independent prior acceptance scripts, not by this helper.
"""
import argparse
import hashlib
import json
import os
import signal
import subprocess
import sys
import time
from pathlib import Path

from evaluation import hosted_story_alternative as boot
from evaluation import native_story_model_compare as h

TAG="qwen3-vl:8b-instruct-q4_K_M"
PIN="70e58e37beb15464e19aa903dedb2cba828b89c0fb186f75ff2738c7347b96eb"
REGISTRY="https://registry.ollama.ai/v2/library/qwen3-vl"
MANIFEST="{\"schemaVersion\":2,\"mediaType\":\"application/vnd.docker.distribution.manifest.v2+json\",\"config\":{\"mediaType\":\"application/vnd.docker.container.image.v1+json\",\"digest\":\"sha256:f47408527d21a0dbb64b65c610deb0d553b93f28775ecc417ef8f6b7bf54c12a\",\"size\":206},\"layers\":[{\"mediaType\":\"application/vnd.ollama.image.model\",\"digest\":\"sha256:a0c1f7c1356ebc4135b6d12f726c18487669f1a7099156323d0f7b4ca91aca99\",\"size\":5028391520,\"from\":\"dhiltgen/qwen3-vl:8b-instruct-q4_K_M-llamacpp\"},{\"mediaType\":\"application/vnd.ollama.image.projector\",\"digest\":\"sha256:85aa79666ee786bcc4fe69ac343db5ad468b71ad6272c12bfd8dfb29a8bdf18a\",\"size\":1162568672,\"from\":\"dhiltgen/qwen3-vl:8b-instruct-q4_K_M-llamacpp\"},{\"mediaType\":\"application/vnd.ollama.image.license\",\"digest\":\"sha256:7339fa418c9ad3e8e12e74ad0fd26a9cc4be8703f9c110728a992b193be85cb2\",\"size\":11355,\"from\":\"dhiltgen/qwen3-vl:8b-instruct-q4_K_M-llamacpp\"},{\"mediaType\":\"application/vnd.ollama.image.params\",\"digest\":\"sha256:f6417cb1e26962991f8e875a93f3cb0f92bc9b4955e004881251ccbf934a19d2\",\"size\":42,\"from\":\"dhiltgen/qwen3-vl:8b-instruct-q4_K_M-llamacpp\"}],\"runner\":\"llamacpp\",\"format\":\"gguf\"}".encode()
MODEL_BYTES=6190971795
MODEL_PATH="manifests/registry.ollama.ai/library/qwen3-vl/8b-instruct-q4_K_M"
MAX_MODEL_DOWNLOAD_SECONDS=720
MAX_PRODUCTION_SECONDS=4200
MEDIA_MARGIN=2**30

def validate_manifest(raw):
    if raw!=MANIFEST or hashlib.sha256(raw).hexdigest()!=PIN:
        raise ValueError("Exact reviewed Instruct manifest changed")
    m=json.loads(raw)
    if (m.get("runner"),m.get("format"))!=("llamacpp","gguf"):
        raise ValueError("Unexpected local runner or model format")
    rows=m["layers"]+[m["config"]]
    if len(rows)!=5 or sum(r["size"] for r in rows)!=MODEL_BYTES:
        raise ValueError("Unexpected exact model bundle")
    return rows

def resources(work,need_disk):
    # Reuse the already proven isolated CPU preflight, without the prior
    # diagnostic's candidate-specific alternative suggestion.
    boot.ALTERNATE={"action":"stop; no alternative model or retry authorized"}
    boot.resources(work,need_disk)

def first_disk_need():
    return max(4*boot.RUNTIME_BYTES,MODEL_BYTES+3*boot.RUNTIME_BYTES)+boot.DISK_MARGIN+MEDIA_MARGIN

def preflight(work):
    validate_manifest(MANIFEST)
    resources(work,first_disk_need())
    boot.emit("HOSTED_INSTRUCT_PREFLIGHT",model=TAG,manifest_sha256=PIN,model_bytes=MODEL_BYTES,
              ollama_version=boot.RUNTIME_VERSION,available_ram_minimum_bytes=boot.MIN_AVAILABLE)

def install_model(work):
    raw=subprocess.check_output(["curl","--fail","--silent","--show-error","--location",
         "--proto","=https","--proto-redir","=https","--retry","0","--max-time","20",
         "--max-filesize","100000","-H","Accept: application/vnd.docker.distribution.manifest.v2+json",
         REGISTRY+"/manifests/8b-instruct-q4_K_M"],timeout=25)
    rows=validate_manifest(raw)
    boot.emit("EXACT_INSTRUCT_MANIFEST",body_sha256=PIN,tag=TAG,model_bytes=MODEL_BYTES,
              layers=[{"kind":r["mediaType"],"size_bytes":r["size"],"digest":r["digest"]} for r in rows])
    models=work/"models";blobs=models/"blobs";blobs.mkdir(parents=True)
    deadline=time.monotonic()+MAX_MODEL_DOWNLOAD_SECONDS
    for r in rows:
        digest=r["digest"].removeprefix("sha256:")
        remaining=int(deadline-time.monotonic())
        if remaining<=0:raise TimeoutError("Whole model download budget exhausted")
        boot.verified_download(REGISTRY+"/blobs/"+r["digest"],blobs/("sha256-"+digest),
                               r["size"],digest,min(remaining,720 if r["size"]>10**9 else 180))
    dest=models/MODEL_PATH;dest.parent.mkdir(parents=True);dest.write_bytes(raw)
    verify_bundle(work)

def verify_bundle(work):
    models=work/"models";dest=models/MODEL_PATH
    rows=validate_manifest(dest.read_bytes())
    for r in rows:
        path=models/"blobs"/r["digest"].replace(":","-")
        if path.stat().st_size!=r["size"] or boot.digest(path)!=r["digest"].split(":",1)[1]:
            raise ValueError("Installed model blob mismatch")
    boot.emit("INSTRUCT_BUNDLE_VERIFIED",manifest_sha256=PIN,total_bytes=MODEL_BYTES,blob_count=len(rows))

def prepare(work):
    # Preflight after all authorized silent source preparations and before
    # any runtime/model acquisition. Exact same official archive as measured.
    preflight(work)
    rt=boot.install_runtime(work)
    resources(work,MODEL_BYTES+boot.DISK_MARGIN)
    install_model(work)
    resources(work,0)
    return rt

def stop_child(proc):
    if proc.poll() is not None:return
    try:os.killpg(proc.pid,signal.SIGTERM)
    except ProcessLookupError:return
    try:proc.wait(timeout=15)
    except subprocess.TimeoutExpired:
        try:os.killpg(proc.pid,signal.SIGKILL)
        except ProcessLookupError:pass
        proc.wait(timeout=10)

def env_for(work):
    return dict(os.environ,HOME=str(work/"home"),OLLAMA_MODELS=str(work/"models"),
        OLLAMA_HOST="127.0.0.1:11434",OLLAMA_NO_CLOUD="1",OLLAMA_NUM_PARALLEL="1",
        OLLAMA_MAX_LOADED_MODELS="1",OLLAMA_CONTEXT_LENGTH="8192",OLLAMA_KV_CACHE_TYPE="f16",
        CUDA_VISIBLE_DEVICES="-1",ROCR_VISIBLE_DEVICES="-1",OLLAMA_VULKAN="0",
        EDITOR_MODEL_SHA256=PIN,EDITOR_AI_MODEL=TAG,TELEGRAM_BOT_TOKEN="",GH_TOKEN="",GITHUB_TOKEN="")

def wait_ready(server):
    h.PINS={TAG:PIN}
    for _ in range(40):
        if server.poll() is not None:raise RuntimeError("Pinned hosted runtime exited")
        try:
            v=h.api(11434,"version",timeout=1).get("version")
            if v:
                if v!=boot.RUNTIME_VERSION:raise RuntimeError("Wrong pinned local runtime")
                model=h.model_pin(11434,TAG)
                h.assert_unloaded(11434)
                boot.emit("INSTRUCT_RUNTIME_READY",ollama_version=v,model=model,device_requested="CPU",context_requested=8192)
                return
        except OSError:pass
        time.sleep(.5)
    raise RuntimeError("Bounded local readiness failed")

def run(work,repo,case):
    verify_bundle(work);resources(work,0)
    env=env_for(work);Path(env["HOME"]).mkdir(exist_ok=True)
    env["EDITORAI_EXPLICIT_FACTUAL_STORY"]="1" if case=="family" else "0"
    repo=repo.resolve()
    # Do not replace source production code. Independent family audit lives
    # in the separate review harness and imports the exact checked source.
    if case=="visual":
        command=[sys.executable,"-u",str(repo/"evaluation/cloud_pilot.py"),str(work),"--model",TAG,"--require-clean-opener"]
    elif case=="family":
        command=[sys.executable,"-u",str(Path(__file__).with_name("hosted_independent_narrative.py")),str(work),"--repo",str(repo),"--model",TAG,"--require-clean-opener","--format",os.environ.get("EDITORAI_FAMILY_ACCEPTANCE_FORMAT","landscape")]
    else:raise ValueError("Unknown acceptance case")
    runtime=work/"runtime"/"bin"/"ollama"
    log=(work/"ollama.log").open("wb")
    server=subprocess.Popen([str(runtime),"serve"],env=env,stdout=log,stderr=subprocess.STDOUT,start_new_session=True)
    child=None
    started=time.monotonic()
    try:
        wait_ready(server)
        memory=h.MemoryMonitor()
        with memory:
            child=subprocess.Popen(command,cwd=repo,env=env,start_new_session=True)
            deadline=time.monotonic()+MAX_PRODUCTION_SECONDS
            low_ram=0;reason=None
            while child.poll() is None:
                if server.poll() is not None:reason="verified local runtime exited";break
                if time.monotonic()>=deadline:reason="absolute production wall cap";break
                # Bounded failure rather than forcing a model/render to consume
                # a runner with critically low actual available RAM.
                low_ram=low_ram+1 if boot.mem_available()<2**30 else 0
                if low_ram>=4:reason="available host memory below 1GiB for 4 consecutive checks";break
                time.sleep(2)
            if reason:
                boot.emit("SAFE_STOP_PRODUCTION",reason=reason)
                stop_child(child)
        status=child.returncode
        pin_ok=False;resident=None
        try:
            pin_ok=h.model_pin(11434,TAG)["digest"]==PIN
            resident=[{k:m.get(k) for k in ("name","digest","size","size_vram","context_length")} for m in h.api(11434,"ps")["models"]]
            pin_ok=pin_ok and all(m["digest"]==PIN for m in resident)
        except (OSError,ValueError,TypeError,KeyError):pass
        mem=memory.result()
        # Raw telemetry only, no GPU/CPU residency inference from ambiguous
        # size_vram in a CPU-requested hosted run.
        boot.emit("ACTUAL_HOSTED_PRODUCTION_RESOURCES",case=case,elapsed_seconds=round(time.monotonic()-started,3),
                  exit_status=status,model_reverified=pin_ok,resident_model_raw=resident,
                  memory=mem,requested_cpu=True,hardware_residency_proven=False,
                  creative_quality_proven=False)
        return bool(status==0 and pin_ok and reason is None)
    finally:
        if child and child.poll() is None:stop_child(child)
        if server.poll() is None:stop_child(server)
        log.close()

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command",choices=("preflight","prepare","run"))
    parser.add_argument("--work",required=True,type=Path)
    parser.add_argument("--repo",type=Path)
    parser.add_argument("--case",choices=("family","visual"))
    args=parser.parse_args()
    if os.environ.get("GITHUB_ACTIONS")!="true" or os.environ.get("RUNNER_OS")!="Linux" or os.environ.get("EDITORAI_APPROVED_MANIFEST")!=PIN:
        raise RuntimeError("No explicitly approved disposable hosted execution")
    work=args.work.resolve();work.mkdir(parents=True,exist_ok=True)
    if args.command=="preflight":preflight(work)
    elif args.command=="prepare":prepare(work)
    elif not args.repo or not args.case:raise ValueError("Exact production repository and case required")
    else:raise SystemExit(0 if run(work,args.repo,args.case) else 1)

if __name__=="__main__":main()
