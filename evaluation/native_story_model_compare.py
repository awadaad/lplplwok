"""Review-only native A/B diagnostic: no editor installation changes or media downloads.

Prepare exact silent authored visuals once, then use an identical local fixture
bundle with the two separately verified model manifests. The caller owns GPU
scheduling and unloading before each run. No model is downloaded or unloaded.
"""
import argparse
import base64
import hashlib
import json
import math
import os
import shutil
import subprocess
import tempfile
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

import cv2
import numpy as np

PINS = {
    "qwen3-vl:8b": "9cf69da2b16d097f7def535917c4b55a95d6c7ee5700eb69ab86b01b3cfca487",
    "qwen3-vl:8b-instruct-q4_K_M": "70e58e37beb15464e19aa903dedb2cba828b89c0fb186f75ff2738c7347b96eb",
}
SEED=919
OPTIONS={"temperature":0, "seed":SEED, "num_ctx":8192, "num_predict":3000}
BOX_BRIEF="A silent short showing a closed blue gift box, an open blue box with empty interior, and the yellow star revealed inside the open box."
HISTORICAL_BOX={
    1.0:"216299ee12a9dfb1ff3c1185554dd0455510f5436734d096ebad192a1f88feda",
    4.0:"fc4a5eb3bd0ee3ba8f396e7260f3e3410debc887717ae27415f8c0ae7710018a",
    7.0:"076d64471045eb19a484a88d6787cfb0b30facc41335cb2587465e80133200f1",
}
GEOMETRY_FILES={
    "01-shape.mp4":"43e51858ebd6440d800596ea0b71b8124732a4252d832cc9b124e416d834d5ba",
    "02-shape.mp4":"a6525b52fc5255bd50c156d49b58da1e85b57255c53e03947d010ff75902ea76",
    "03-shape.mp4":"f7d6ea10417f6ade7e7f4cf5e7eab466e94cb6908036d6cfb76cb56611643521",
}

def encoded(value):
    return json.dumps(value,sort_keys=True,separators=(",",":"),ensure_ascii=True).encode()

def sha(value):
    return hashlib.sha256(value).hexdigest()

def write_json(path,value):
    path=Path(path); tmp=path.with_suffix(path.suffix+".tmp")
    tmp.write_bytes(encoded(value)+b"\n"); tmp.replace(path)

def packet(frame):
    ok,jpeg=cv2.imencode(".jpg",frame,[cv2.IMWRITE_JPEG_QUALITY,85])
    if not ok: raise ValueError("JPEG encode failed")
    raw=jpeg.tobytes()
    return {"sha256":sha(raw),"image":base64.b64encode(raw).decode()}

def decode_packet(item):
    raw=base64.b64decode(item["image"],validate=True)
    if sha(raw)!=item["sha256"]: raise ValueError("Fixture image digest mismatch")
    im=cv2.imdecode(np.frombuffer(raw,np.uint8),cv2.IMREAD_COLOR)
    if im is None: raise ValueError("Bad fixture image")
    return im

def ffmpeg_frame(path,t):
    # Same actual decode/resize as historical editor.grab_frame.
    raw=subprocess.run(["ffmpeg","-v","error","-ss",f"{t:.3f}","-i",str(path),
        "-frames:v","1","-vf","scale=320:-2","-f","rawvideo","-pix_fmt","bgr24","-"],
        check=True,capture_output=True,timeout=60).stdout
    if not raw or len(raw)%(320*3): raise ValueError("No exact decoded frame")
    return np.frombuffer(raw,np.uint8).reshape(-1,320,3)

def indexed_frame(path,index):
    # Decode the exact independently recorded source frame without time rounding.
    raw=subprocess.run(["ffmpeg","-v","error","-i",str(path),"-vf",
        "select=eq(n\\,"+str(index)+"),scale=320:-2","-frames:v","1","-fps_mode","passthrough",
        "-f","rawvideo","-pix_fmt","bgr24","-"],check=True,capture_output=True,timeout=60).stdout
    if not raw or len(raw)%(320*3): raise ValueError("No exact indexed frame")
    return np.frombuffer(raw,np.uint8).reshape(-1,320,3)

def silent_video(path,fps_expected):
    ffprobe=subprocess.run(["ffprobe","-v","error","-show_streams","-of","json",str(path)],
        check=True,capture_output=True,timeout=30)
    streams=json.loads(ffprobe.stdout)["streams"]
    v=[s for s in streams if s["codec_type"]=="video"]
    if len(v)!=1 or any(s["codec_type"]=="audio" for s in streams): raise ValueError("Expected one silent source")
    a,b=map(int,v[0]["r_frame_rate"].split("/"))
    if abs(a/b-fps_expected)>1e-6: raise ValueError("unexpected source fps")
    return float(v[0].get("duration",0)),a/b

def make_box_control(path):
    w,h=640,360
    v=cv2.VideoWriter(str(path),cv2.VideoWriter_fourcc(*"mp4v"),15,(w,h))
    assert v.isOpened()
    for j in range(135):
        phase=j//45
        dx=int(3*math.sin(j*.19))
        f=np.full((h,w,3),238,np.uint8)
        cv2.rectangle(f,(0,260),(w-1,h-1),(193,211,224),-1)
        cv2.ellipse(f,(320+dx,301),(137,14),0,0,360,(145,162,177),-1)
        x=lambda q:q+dx
        blue=(216,98,28);light=(241,131,54);dark=(106,53,20);red=(35,35,213)
        if phase==0:
            cv2.rectangle(f,(x(207),154),(x(433),292),blue,-1)
            cv2.rectangle(f,(x(189),128),(x(451),169),light,-1)
            cv2.rectangle(f,(x(305),128),(x(335),292),red,-1)
            cv2.rectangle(f,(x(189),140),(x(451),155),red,-1)
            cv2.ellipse(f,(x(292),121),(27,13),-25,0,360,red,4)
            cv2.ellipse(f,(x(348),121),(27,13),25,0,360,red,4)
        else:
            lid=np.array([(x(219),150),(x(237),59),(x(403),59),(x(421),150)],np.int32)
            cv2.fillConvexPoly(f,lid,light)
            cv2.polylines(f,[lid],True,dark,5)
            opening=np.array([(x(195),188),(x(228),146),(x(412),146),(x(445),188)],np.int32)
            cv2.fillConvexPoly(f,opening,dark)
            cv2.polylines(f,[opening],True,blue,6)
            cv2.rectangle(f,(x(195),188),(x(445),292),blue,-1)
            cv2.rectangle(f,(x(305),190),(x(335),292),red,-1)
            if phase==2:
                star=[]
                for k in range(10):
                    radius=65 if k%2==0 else 28
                    angle=-math.pi/2+k*math.pi/5
                    star.append((x(int(320+radius*math.cos(angle))),int(121+radius*math.sin(angle))))
                poly=np.array(star,np.int32)
                cv2.fillPoly(f,[poly],(14,230,250))
                cv2.polylines(f,[poly],True,(20,155,190),3)
        v.write(f)
    v.release()

def panel(rows):
    # Source times and identifiers are not written into the picture, just row labels.
    f=np.full((416,1008,3),34,np.uint8)
    for i,images in enumerate(rows):
        y=i*208+14
        cv2.putText(f,str(i+1),(10,y+38),cv2.FONT_HERSHEY_SIMPLEX,1.,(235,235,235),2)
        for j,item in enumerate(images):
            im=decode_packet(item)
            # All exact fixture images are 320x180; preserve entire picture.
            if im.shape[:2]!=(180,320): raise ValueError("unexpected panel image shape")
            f[y:y+180,44+j*320:44+(j+1)*320]=im
    return packet(f)

def box_case(root):
    path=root/"procedural-box.mp4"
    make_box_control(path)
    dur,fps=silent_video(path,15)
    if abs(dur-9)>0.1: raise ValueError("Unexpected box duration")
    cards=[]
    for slot,t in enumerate([4.,7.,1.],1):
        frame=ffmpeg_frame(path,t)
        if not np.array_equal(frame,indexed_frame(path,round(t*fps))): raise ValueError("Time/sample identity mismatch")
        p=packet(frame)
        p.update(id=slot,source_sha256=sha(path.read_bytes()),at=t,source_frame=round(t*fps),
                 historical_jpeg_match=p["sha256"]==HISTORICAL_BOX[t])
        cards.append(p)
    # This state map is independent authored ground truth. Never insert into the model prompt.
    truth={1:{"lid":"open","interior":"empty"},2:{"lid":"open","interior":"yellow_star"},3:{"lid":"closed","interior":"not_visible"}}
    return dict(name="procedural-box",brief=BOX_BRIEF,cards=cards,
                attributes={"lid":["closed","open","uncertain"],
                            "interior":["empty","yellow_star","not_visible","uncertain"]},
                fact_prompt="Describe the visible blue gift box. Report lid state and whether the visible interior is empty, contains a yellow star, is not visible, or is uncertain. Do not infer hidden contents or a previous/future frame.",
                truth=truth,ordered=[3,1,2],wrong=[1,3,2])

def geometry_case(root):
    # Existing owner-PC synthetic, already independently decoded by visual agent.
    # No new media source, no inference from names, no original file modifications.
    by_order=[("02-shape.mp4",26),("03-shape.mp4",34),("01-shape.mp4",64)]
    cards=[]
    for slot,(name,frame) in enumerate(by_order,1):
        path=root/name
        digest=sha(path.read_bytes())
        if digest!=GEOMETRY_FILES[name]: raise ValueError("Exact prior geometry source SHA-256 mismatch")
        dur,fps=silent_video(path,30)
        if abs(dur-5)>0.1: raise ValueError("Unexpected prior geometry duration")
        p=packet(indexed_frame(path,frame))
        p.update(id=slot,source_sha256=digest,at=frame/fps,source_frame=frame)
        cards.append(p)
    truth={1:{"marker":"CONTACT","appearance":"red_square_filled_blue_circle"},
           2:{"marker":"COMPLETE","appearance":"green_circle_white_ring"},
           3:{"marker":"APPROACH","appearance":"red_square_blue_outline_circle"}}
    prior="cinematic geometric shape study, establish action then resolution"
    # The earlier non-explicit brief alone does NOT establish a strict timeline.
    # This paired objective diagnostic explicitly asks for authored visible stages.
    brief=prior+". For this factual sequence test, show the authored visible APPROACH stage, then CONTACT, then COMPLETE."
    return dict(name="prior-geometric-authored-stages",prior_brief=prior,brief=brief,cards=cards,
                attributes={"marker":["APPROACH","CONTACT","COMPLETE","uncertain"],
                            "appearance":["red_square_blue_outline_circle","red_square_filled_blue_circle","green_circle_white_ring","uncertain"]},
                fact_prompt="Read the literal visible authored stage marker and describe actual visible shape arrangement. Do not infer motion or touching from a single still, even if a label suggests it.",
                truth=truth,ordered=[3,1,2],wrong=[1,3,2])

def finish_case(case):
    by={p["id"]:p for p in case["cards"]}
    correct=case["ordered"]; wrong=case["wrong"]
    # Fixed positive swapped pair, then missing-state and equal-evidence controls.
    pairs=[("correct-first",[correct,wrong],correct),("correct-second",[wrong,correct],correct),
           ("missing-state",[[correct[0],correct[0],correct[2]],[correct[0],correct[2],correct[2]]],None),
           ("equal-evidence",[correct,correct],None)]
    case["panels"]=[]
    for name,rows,expected in pairs:
        item=panel([[by[n] for n in row] for row in rows])
        item.update(name=name,rows=rows,expected=expected)
        case["panels"].append(item)
    return case

def prepare(out,geometry=None):
    if Path(out).exists(): raise ValueError("Do not overwrite a frozen fixture bundle")
    with tempfile.TemporaryDirectory(prefix="editor-native-story-fixture-") as tmp:
        cases=[finish_case(box_case(Path(tmp)))]
        if geometry:
            cases.append(finish_case(geometry_case(Path(geometry))))
    manifest={"version":1,"seed":SEED,"recipe":"native-story-facts-and-swapped-v1",
              "opencv":cv2.__version__,"numpy":np.__version__,"cases":cases}
    write_json(out,manifest)
    return {"fixture_sha256":sha(Path(out).read_bytes()),"cases":[{"name":c["name"],
            "frames":[{k:p[k] for k in ("id","sha256","source_sha256","at","source_frame","historical_jpeg_match") if k in p} for p in c["cards"]],
            "panels":[{"name":p["name"],"sha256":p["sha256"]} for p in c["panels"]]} for c in cases]}

def load_fixture(path,digest):
    raw=Path(path).read_bytes()
    if sha(raw)!=digest: raise ValueError("Frozen bundle SHA-256 mismatch")
    q=json.loads(raw)
    if q["version"]!=1 or q["seed"]!=SEED: raise ValueError("Unexpected fixture recipe")
    for case in q["cases"]:
        for item in case["cards"]+case["panels"]: decode_packet(item)
    return q

def object_schema(properties):
    return {"type":"object","properties":properties,"required":list(properties),"additionalProperties":False}

OBS_SCHEMA=object_schema({"visible":{"type":"string","minLength":1,"maxLength":160},"unclear":{"type":"boolean"}})
VOTE_SCHEMA=object_schema({"row":{"type":"integer","enum":[0,1,2]}})
OBS_PROMPT=("Describe only this single actual picture. Mention distinctive visible objects, appearance, "
            "state, and setting; do not infer timing, narrative role, identity or unseen facts. "
            "Return JSON exactly visible (one concrete sentence max 160 characters), unclear (boolean).")
VOTE_PROMPT=("Two rows show competing three-picture sequences, each read left to right. "
             "Choose the one that best visibly fulfils this brief. Choose 0 if both are equally supported "
             "or neither contains sufficient visual evidence. Do not infer missing visual states. "
             "Return JSON exactly row (0, 1 or 2). Brief: ")

def complete_reply(value,schema):
    if not isinstance(value,dict) or set(value)!=set(schema["properties"]): return False
    for name,rules in schema["properties"].items():
        v=value[name]; t=rules["type"]
        if (t=="string" and not isinstance(v,str)) or (t=="boolean" and type(v)is not bool) or (t=="integer" and type(v)is not int): return False
        if "enum" in rules and v not in rules["enum"]: return False
        if t=="string" and not rules.get("minLength",0)<=len(v.strip())<=rules.get("maxLength",10**6): return False
    return True

def final_only(reply,schema):
    if reply.get("done") is not True or reply.get("done_reason")!="stop": return None
    content=reply.get("message",{}).get("content")
    if not isinstance(content,str) or not content.strip(): return None
    try:
        # Duplicate keys and trailing prose are not strict structured replies.
        def pairs(xs):
            d=dict(xs)
            if len(d)!=len(xs): raise ValueError("duplicate key")
            return d
        value=json.loads(content,object_pairs_hook=pairs)
    except (ValueError,TypeError): return None
    return value if complete_reply(value,schema) else None

def api(port,path,payload=None,timeout=10):
    if port not in (11434,11435): raise ValueError("Only fixed local Ollama ports supported")
    url=f"http://127.0.0.1:{port}/api/{path}"
    request=urllib.request.Request(url,data=encoded(payload) if payload is not None else None,
                                 headers={"Content-Type":"application/json"})
    # Explicitly disable environment proxy settings for loopback.
    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self,*args,**kwargs): raise ValueError("Unexpected local endpoint redirect")
    opener=urllib.request.build_opener(urllib.request.ProxyHandler({}),NoRedirect())
    with opener.open(request,timeout=timeout) as response:
        return json.load(response)

def model_pin(port,tag):
    taglist=api(port,"tags")["models"]
    rows=[m for m in taglist if m.get("name")==tag or m.get("model")==tag]
    if len(rows)!=1 or rows[0].get("digest")!=PINS[tag]: raise ValueError("Installed model digest mismatch")
    return {"tag":tag,"digest":PINS[tag],"size_bytes":rows[0].get("size"),"details":rows[0].get("details",{})}

def assert_unloaded(port):
    for p in (11434,11435):
        try: models=api(p,"ps")["models"]
        except (urllib.error.URLError,ConnectionError,TimeoutError):
            if p==port: raise
            continue
        if models: raise ValueError(f"Ollama endpoint {p} still has a loaded model; GPU owner must unload it first")

def memory_sample():
    gpu=None
    nvidia=shutil.which("nvidia-smi")
    if nvidia:
        try:
            rows=subprocess.run([nvidia,"--query-gpu=index,name,memory.used,memory.total",
                "--format=csv,noheader,nounits"],capture_output=True,check=True,text=True,timeout=5).stdout
            gpu=[{"index":int(a),"name":b.strip(),"used_mib":int(c),"total_mib":int(d)}
                 for a,b,c,d in (line.split(",") for line in rows.strip().splitlines())]
        except (ValueError,OSError,subprocess.SubprocessError): pass
    host=None
    try:
        if os.name=="nt":
            import ctypes
            class MEM(ctypes.Structure):
                _fields_=[("dwLength",ctypes.c_ulong),("dwMemoryLoad",ctypes.c_ulong)]+[(s,ctypes.c_ulonglong) for s in
                    ("ullTotalPhys","ullAvailPhys","ullTotalPageFile","ullAvailPageFile","ullTotalVirtual","ullAvailVirtual","ullAvailExtendedVirtual")]
            m=MEM();m.dwLength=ctypes.sizeof(m)
            if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m)): host={"total_mib":m.ullTotalPhys//2**20,"used_mib":(m.ullTotalPhys-m.ullAvailPhys)//2**20}
        elif Path("/proc/meminfo").is_file():
            d={k:int(v.strip().split()[0]) for k,v in (line.split(":",1) for line in Path("/proc/meminfo").read_text().splitlines())}
            host={"total_mib":d["MemTotal"]//1024,"used_mib":(d["MemTotal"]-d["MemAvailable"])//1024}
    except (ValueError,OSError,KeyError): pass
    return {"gpu":gpu,"host":host}

class MemoryMonitor:
    def __init__(self): self.samples=[];self.stop=threading.Event()
    def __enter__(self):
        self.samples.append(memory_sample())
        def monitor():
            while not self.stop.wait(.5): self.samples.append(memory_sample())
        self.thread=threading.Thread(target=monitor,daemon=True);self.thread.start();return self
    def __exit__(self,*_):
        self.stop.set();self.thread.join();self.samples.append(memory_sample())
    def result(self):
        gpu={};host=[]
        for s in self.samples:
            if s["host"]: host.append(s["host"]["used_mib"])
            for p in s["gpu"] or []: gpu[p["index"]]=max(gpu.get(p["index"],0),p["used_mib"])
        return {"baseline":self.samples[0],"last":self.samples[-1],"peak_gpu_used_mib":gpu or None,
                "peak_host_used_mib":max(host) if host else None,"samples":len(self.samples)}

def ask(port,tag,prompt,image,schema):
    req={"model":tag,"messages":[{"role":"user","content":prompt,"images":[image["image"]]}],
         "stream":False,"think":False,"format":schema,"options":OPTIONS,"keep_alive":"5m"}
    start=time.monotonic()
    report={"request_sha256":sha(encoded({"prompt":prompt,"image_sha256":image["sha256"],"schema":schema,"options":OPTIONS,"think":False})),
            "image_sha256":image["sha256"]}
    try:
        result=api(port,"chat",req,timeout=120)
        verdict=final_only(result,schema)
        report.update(done_reason=result.get("done_reason"),prompt_tokens=result.get("prompt_eval_count"),
            completion_tokens=result.get("eval_count"),total_duration_ns=result.get("total_duration"),load_duration_ns=result.get("load_duration"),
            final_content_chars=len(result.get("message",{}).get("content") or ""),schema_valid=verdict is not None,
            actual_reply=verdict)
    except (OSError,ValueError,TimeoutError,urllib.error.URLError) as ex:
        # Never log raw response bodies or model hidden reasoning.
        report.update(error=type(ex).__name__,schema_valid=False,actual_reply=None)
    report["seconds"]=round(time.monotonic()-start,3)
    return report

def score_votes(case,replies):
    by={p["id"]:p for p in case["cards"]}
    results=[]
    for panel,r in zip(case["panels"],replies):
        reply=r.get("actual_reply") if r.get("schema_valid") else None
        row=reply["row"] if reply is not None else None
        selected=panel["rows"][row-1] if row in (1,2) else None
        # Correct expected row is independent authored source-time truth, mapped
        # only AFTER model selection. 0 is an intentional valid abstention.
        correct=(row==0 if panel["expected"] is None else selected==panel["expected"])
        results.append({"name":panel["name"],"row":row,"selected":selected,"correct":correct,
                       "source_times":[{"source_sha256":by[n]["source_sha256"],"at":by[n]["at"],
                                        "source_frame":by[n]["source_frame"]} for n in selected] if selected else None})
    consistency=results[0]["selected"] is not None and results[0]["selected"]==results[1]["selected"]
    return {"panels":results,"swapped_consistency":consistency,"positive_gate":consistency and all(x["correct"] for x in results[:2]),
            "negative_gate":all(x["correct"] for x in results[2:])}

def run(port,tag,fixtures,fixture_digest):
    bundle=load_fixture(fixtures,fixture_digest)
    pin=model_pin(port,tag);assert_unloaded(port)
    report={"fixture_sha256":fixture_digest,"harness_sha256":sha(Path(__file__).read_bytes()),
            "model":pin,"ollama_version":api(port,"version").get("version"),"options":OPTIONS,"cases":[]}
    with MemoryMonitor() as monitor:
        for case in bundle["cases"]:
            calls=[];facts=[]
            for card in case["cards"]:
                obs=ask(port,tag,OBS_PROMPT,card,OBS_SCHEMA);calls.append({"task":"neutral","card":card["id"],**obs})
                attributes={k:{"type":"string","enum":v} for k,v in case["attributes"].items()}
                schema=object_schema({**attributes,"evidence":{"type":"string","minLength":1,"maxLength":120}})
                fact=ask(port,tag,case["fact_prompt"]+" Return exact JSON for the allowed fields and a short factual evidence sentence.",card,schema)
                calls.append({"task":"fact","card":card["id"],**fact})
                truth=case["truth"][str(card["id"])]
                val=fact.get("actual_reply");correct=bool(val and all(val[k]==v for k,v in truth.items()))
                facts.append({"card":card["id"],"schema_valid":bool(fact["schema_valid"]),"semantic_correct":correct,
                    "neutral_observation":obs.get("actual_reply"),"fact_observation":val})
            votes=[]
            for panel in case["panels"]:
                vote=ask(port,tag,VOTE_PROMPT+case["brief"],panel,VOTE_SCHEMA)
                calls.append({"task":"vote","panel":panel["name"],**vote});votes.append(vote)
            report["cases"].append({"name":case["name"],"calls":calls,"facts":facts,
                "fact_gate":all(x["semantic_correct"] for x in facts),"sequence":score_votes(case,votes),
                "schema_valid_calls":sum(c["schema_valid"] for c in calls),"total_calls":len(calls),
                "seconds":round(sum(c["seconds"] for c in calls),3)})
    report["memory"]=monitor.result()
    try:
        report["resident_model_after"]=[{k:m.get(k) for k in ("name","digest","size","size_vram","context_length")} for m in api(port,"ps")["models"]]
        report["model_reverified"]=model_pin(port,tag)["digest"]==pin["digest"] and all(m["digest"]==pin["digest"] for m in report["resident_model_after"])
    except (OSError,ValueError,TimeoutError,KeyError):
        report["resident_model_after"]=None
        report["model_reverified"]=False
    report["strict_gate"]=report["model_reverified"] and all(c["schema_valid_calls"]==c["total_calls"] and c["fact_gate"] and c["sequence"]["positive_gate"] and c["sequence"]["negative_gate"] for c in report["cases"])
    # These are deterministic synthetic factual and ordering checks, NOT human preference.
    report["creative_quality_proven"]=False
    return report

def compare(a,b):
    if (a["fixture_sha256"],a["harness_sha256"],a["options"])!=(b["fixture_sha256"],b["harness_sha256"],b["options"]):
        raise ValueError("Non-identical fixture/harness/settings; comparison refused")
    if a["model"]["tag"]==b["model"]["tag"]: raise ValueError("Expected distinct pinned models")
    for r in (a,b):
        if r["model"]["digest"]!=PINS[r["model"]["tag"]] or not r["model_reverified"]: raise ValueError("Unverified model receipt")
    def metrics(x):
        return {"model":x["model"],"strict_gate":x["strict_gate"],"memory":x["memory"],
          "cases":[{k:c[k] for k in ("name","fact_gate","sequence","schema_valid_calls","total_calls","seconds")} for c in x["cases"]]}
    return {"fixture_sha256":a["fixture_sha256"],"harness_sha256":a["harness_sha256"],
            "comparison":[metrics(a),metrics(b)],"preference":"not assessed","creative_quality_proven":False}

def main():
    parser=argparse.ArgumentParser(description=__doc__);sub=parser.add_subparsers(dest="command",required=True)
    p=sub.add_parser("prepare");p.add_argument("--out",required=True);p.add_argument("--geometry-dir")
    p=sub.add_parser("run");p.add_argument("--fixtures",required=True);p.add_argument("--fixture-sha256",required=True)
    p.add_argument("--port",type=int,choices=(11434,11435),required=True);p.add_argument("--model",choices=PINS,required=True);p.add_argument("--out",required=True)
    p=sub.add_parser("compare");p.add_argument("a");p.add_argument("b")
    args=parser.parse_args()
    if args.command=="prepare": result=prepare(args.out,args.geometry_dir)
    elif args.command=="run":
        if Path(args.out).exists(): raise ValueError("Do not overwrite an existing receipt")
        result=run(args.port,args.model,args.fixtures,args.fixture_sha256);write_json(args.out,result)
    else: result=compare(json.loads(Path(args.a).read_bytes()),json.loads(Path(args.b).read_bytes()))
    print(json.dumps(result,ensure_ascii=True,separators=(",",":")))

if __name__=="__main__": main()
