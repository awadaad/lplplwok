"""Independent hosted receipt gate for exact public family pilot (no visual oracle)."""
import base64
import hashlib
import json
import re

MODEL_PIN="70e58e37beb15464e19aa903dedb2cba828b89c0fb186f75ff2738c7347b96eb"
MODEL_TAG="qwen3-vl:8b-instruct-q4_K_M"
SOURCE_SHA=("2f790fbd0c8634f42e15cd6d55b358565fb412ba577aa99c7ef8cbb6bd41e28e",
            "7299b92f92f652966009012e7cc191d09c9acc839d882305cd1dd931fd189007",
            "a6a3d545b1748e1fc3e07ed08e08cd818adb1aaed252265463e29b98a8a06be7")
STATES=("early pregnancy","the growing belly","the two parents holding their newborn baby")
PHASES=("hook","payoff","resolution")
_SHA=re.compile(r"[0-9a-f]{64}")
PREFIXES=(("Extract literal chronological requirements:","brief",1),
          ("Independently check the original chronology:","brief",2),
          ("Observe this one source picture:","picture",1),
          ("Independently re-observe this one picture:","picture",2))


def digest(raw):return hashlib.sha256(raw).hexdigest()


def receipt(prompt,reply,kwargs):
    """Call only after verifying the exact public silent fixture bytes."""
    kind=next(((k,i) for prefix,k,i in PREFIXES if prompt.startswith(prefix)),None)
    if not kind:return None
    d=(kwargs.get("_request_evidence") or {}).get("accepted_request")
    out=dict(kind=kind[0],round=kind[1],request_sha256=d,valid=bool(reply and kwargs.get("optional") is True and isinstance(d,str) and _SHA.fullmatch(d)))
    if kind[0]=="brief":out["verdict"]=(reply or {}).get("verdict")
    else:
        try:
            images=kwargs.get("images")
            if not isinstance(images,list) or len(images)!=1:raise ValueError("exact one image")
            out["image_sha256"]=digest(base64.b64decode(images[0],validate=True))
            data=json.loads(prompt.split("Conditions: ",1)[1])
            out["fields"]=list(data)
            if isinstance(reply,dict) and set(reply)==set(data):
                out["verdicts"]={k:v.get("verdict") for k,v in reply.items()}
                out["cue_sha256"]={k:digest(str(v.get("cue","")).encode()) for k,v in reply.items()}
                # Actual bounded cues for external review of this exact
                # public fixture, not images, hidden reasoning or private data.
                out["public_fixture_cues"]={k:str(v.get("cue",""))[:120] for k,v in reply.items()}
        except (ValueError,TypeError,KeyError,AttributeError):out["valid"]=False
    return out


def errors(result,calls):
    err=[]
    story=result.get("story") or {};audit=story.get("factual_audit") or {}
    if (audit.get("route")!="explicit_literal_facts" or audit.get("status")!="unique"
            or audit.get("model")!=MODEL_TAG or audit.get("model_sha256")!=MODEL_PIN
            or "same weights" not in str(audit.get("verification_scope"))):
        return ["No unique actual opt-in literal fact arc with the exact pinned shared weights"]
    receipts=[c.get("factual_receipt") for c in calls if isinstance(c.get("factual_receipt"),dict)]
    requests=audit.get("requests") or [];cards=audit.get("verified_cards") or []
    selected=audit.get("selected_samples") or [];rows=audit.get("fact_receipts") or []
    if not 3<=len(cards)<=8 or len(selected)!=3 or len(requests)>18:
        return ["Incorrect bounded fact/card request inventory"]
    valid=[r for r in requests if r.get("valid") is True]
    ds=[r.get("request_sha256") for r in valid]
    if any(not isinstance(d,str) or not _SHA.fullmatch(d) for d in ds) or len(ds)!=len(set(ds)):
        err.append("A repeated/invalid accepted request digest was admitted")
    def matches(r):
        return [x for x in receipts if x.get("valid") is True and x.get("request_sha256")==r.get("request_sha256")
                and (x.get("kind"),x.get("round"),x.get("image_sha256"))==(r.get("kind"),r.get("round"),r.get("image_sha256"))]
    if any(not matches(r) for r in valid):err.append("Admitted request lacks exact actual request/image receipt")
    brief=[r for r in valid if r.get("kind")=="brief"]
    if [r.get("round") for r in brief]!=[1,2] or not all(any(x.get("verdict")=="complete" for x in matches(r)) for r in brief):
        err.append("Literal brief lacks two actual complete corroborating verdicts")
    fields=["state_"+digest(x.encode())[:16] for x in STATES]
    by_card={c.get("card_id"):c for c in cards};by_row={r.get("card_id"):r for r in rows}
    if len(by_card)!=len(cards) or len(by_row)!=len(rows):err.append("Duplicate card/fact audit")
    confirmed=0;proved=set()
    for cid,row in by_row.items():
        card=by_card.get(cid)
        if card is None or set(row.get("fields",{}))!=set(fields):
            err.append("Fact audit references unknown card/condition");continue
        rr=[r for r in valid if r.get("kind")=="picture" and r.get("card_id")==cid]
        if len(rr)!=2:continue
        a,b=rr
        if (a.get("round"),b.get("round"))!=(1,2) or any(r.get("image_sha256")!=card.get("image_sha256") for r in rr):
            err.append("Corroboration does not share exact sample");continue
        ra,rb=matches(a),matches(b)
        if not any(list(x.get("fields",[]))==list(reversed(y.get("fields",[]))) and set(x.get("fields",[]))==set(fields) for x in ra for y in rb):
            err.append("Actual picture criterion order was not independently reversed");continue
        for k,pair in row.get("fields",{}).items():
            if list(pair) not in (["visible","visible"],["contradicted","contradicted"]):continue
            confirmed+=1
            hashes=(row.get("cue_sha256") or {}).get(k) or ()
            if len(hashes)!=2 or not all(isinstance(h,str) and _SHA.fullmatch(h) for h in hashes):
                err.append("Missing exact cue digest");continue
            if (not any(x.get("verdicts",{}).get(k)==pair[0] and x.get("cue_sha256",{}).get(k)==hashes[0] for x in ra)
                    or not any(x.get("verdicts",{}).get(k)==pair[1] and x.get("cue_sha256",{}).get(k)==hashes[1] for x in rb)):
                err.append("Corroborated fact differs from actual bounded replies")
            else:proved.add((cid,k))
    if confirmed!=audit.get("corroborated_facts"):err.append("Corroborated fact count mismatch")
    anchors=story.get("anchors") or {};alignment={x.get("phase"):x for x in result.get("story_alignment") or []}
    for i,(phase,sample,field) in enumerate(zip(PHASES,selected,fields)):
        card=by_card.get(sample.get("card_id"),{});anchor=anchors.get(phase,{})
        row=by_row.get(sample.get("card_id"),{});aligned=alignment.get(phase,{})
        source=anchor.get("source");when=sample.get("source_time_us")
        if (card!={**sample,"fits":card.get("fits")} or i+1 not in (card.get("fits") or [])
                or type(source) is not int or not 0<=source<len(SOURCE_SHA)
                or sample.get("source_sha256")!=SOURCE_SHA[source]
                or type(when) is not int or type(sample.get("source_frame")) is not int
                or any(anchor.get(k)!=sample.get(k) for k in ("source_sha256","source_frame","source_time_us","image_sha256"))
                or abs(float(anchor.get("at",-100))-when/1e6)>1e-6
                or (sample.get("card_id"),field) not in proved
                or list((row.get("fields") or {}).get(field,()))!=["visible","visible"]
                or aligned.get("retained") is not True or aligned.get("rendered_evidence")!="source-time"
                or not isinstance(aligned.get("source_sample_s"),(int,float))
                or abs(aligned["source_sample_s"]-when/1e6)>.05):
            err.append("Selected literal phase lacks exact source/frame/request/render provenance: "+phase)
    return err
