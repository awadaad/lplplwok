"""Optional, offline metadata retrieval for human review, never a style prior.

No asset discovery, model download, media decode, engine import of this module
or database mutation. Use the reviewed CPU artifacts in a separate environment.
"""
import argparse
from contextlib import closing
import json
from pathlib import Path
import re
import sqlite3
from urllib.parse import urlparse

from studio.references import canonical, compact_profile, visual_allowed

MODEL_REVISION = "1110a243fdf4706b3f48f1d95db1a4f5529b4d41"  # pragma: allowlist secret
WEIGHTS = "b941bf19f1f1283680f449fa6a7336bb5600bdcd5f84d10ddc5cd72218a0fd21"  # pragma: allowlist secret
TOKENIZER = "be50c3628f2bf5bb5e3a7f17b1f74611b2561a3a27eeab05e5aa30f411572037"  # pragma: allowlist secret


def digest(path):
    with open(path, "rb") as f:
        from hashlib import file_digest
        return file_digest(f,"sha256").hexdigest()


# Fixed predeclared gate from the separate 16-query calibration, not held-out retuning.
REVIEW_THRESHOLD = .35
REVIEW_MARGIN = .025
MAX_RECORDS = 10000
BATCH = 32


def description(data, profile):
    """Topic-bearing measured metadata (not popularity or aesthetic opinions)."""
    title=data.get("title","")
    tags=data.get("tags",[])
    text=(profile.get("ai") or {}).get("content","")
    return ". ".join((title[:160],", ".join(t[:60] for t in tags[:25]),text[:160]))


class Encoder:
    """Verified model artifact, local-only mean-pooling, no implicit downloads."""
    def __init__(self, folder):
        p=folder/"minilm.onnx";tok=folder/"tokenizer.json"
        if digest(p)!=WEIGHTS or digest(tok)!=TOKENIZER:
            raise ValueError("Challenger weights or tokenizer do not match reviewed SHA-256")
        import onnxruntime as ort
        from tokenizers import Tokenizer
        self.tokenizer=Tokenizer.from_file(str(tok))
        self.tokenizer.enable_truncation(256)
        self.tokenizer.enable_padding()
        options=ort.SessionOptions()
        options.intra_op_num_threads=2;options.inter_op_num_threads=1
        self.session=ort.InferenceSession(str(p),sess_options=options,providers=["CPUExecutionProvider"])
        if self.session.get_providers()!=["CPUExecutionProvider"]:
            raise RuntimeError("The review model must stay on CPU")

    def encode(self,text):
        import numpy as np
        rows=self.tokenizer.encode_batch(text)
        arrays={name:np.asarray([getattr(e,field) for e in rows],np.int64)
                for name,field in (("input_ids","ids"),("attention_mask","attention_mask"),("token_type_ids","type_ids"))}
        x=self.session.run(["last_hidden_state"],arrays)[0]
        mask=arrays["attention_mask"][:,:,None].astype(np.float32)
        pooled=(x*mask).sum(axis=1)/np.maximum(mask.sum(axis=1),1)
        vec=pooled/np.maximum(np.linalg.norm(pooled,axis=1,keepdims=True),1e-8)
        return np.ascontiguousarray(vec,np.float32)


def eligible(row):
    """Only existing measured index records with recognized measurement provenance."""
    try:
        data=json.loads(row["payload"]);profile=json.loads(row["profile"])
        key,mode=row["key"],row["mode"]
        if not isinstance(data,dict) or not isinstance(profile,dict):
            return None
        if mode=="local-authorized":
            if not re.fullmatch(r"local:[0-9a-f]{64}",key) or data.get("site")!="local":
                return None
        elif mode=="curated-visual-only":
            if (not re.fullmatch(r"curated:[0-9a-f]{64}",key) or key!="curated:"+data.get("sha256","")
                    or data.get("site")!="curated" or not all(isinstance(data.get(k),str) and data[k]
                    for k in ("url","rights_url","credit","license")) or not data.get("sample_windows")):
                return None
            if any((u:=urlparse(data[k])).scheme!="https" or not u.hostname or u.username or
                   u.password or u.query or u.fragment for k in ("url","rights_url")):
                return None
        elif mode=="licensed-visual-only":
            if not visual_allowed(data) or canonical(data)[0]!=key:
                return None
        else:return None
        if not compact_profile(profile,mode=="local-authorized"):
            return None
        if not isinstance(data.get("title"),str) or not isinstance(data.get("tags",[]),list) or not all(
                isinstance(t,str) for t in data.get("tags",[])):
            return None
        fields=("title","site") if mode=="local-authorized" else ("title","site","url","credit","license","rights_url","sample_windows","seed_provenance")
        meta={k:data[k] for k in fields if k in data}
        meta.update(key=key,mode=mode)
        return description(data,profile),meta
    except (ValueError,TypeError,KeyError,AttributeError):
        return None


def review_candidate(index_path, query, model_dir):
    """Return one candidate for review or explicit abstention; no engine integration.

    Read only the compact measured records; discovery metadata (even exact
    title matches) is outside the retrieval universe. Never upload or open
    source media. Bounded in memory and rejects oversized libraries explicitly.
    """
    base=dict(status="abstained",review_only=True,model_revision=MODEL_REVISION,
              scope="Measured metadata similarity only; not verified subject, style, or quality")
    if not isinstance(query,str) or not query.strip() or len(query)>512:
        return dict(base,reason="empty or oversized query")
    try:
        uri=Path(index_path).resolve().as_uri()+"?mode=ro"
        with closing(sqlite3.connect(uri,uri=True,timeout=5)) as db:
            db.row_factory=sqlite3.Row
            rows=db.execute("SELECT key,payload,mode,profile FROM refs WHERE profile IS NOT NULL ORDER BY key LIMIT ?",
                            (MAX_RECORDS+1,)).fetchall()
        if len(rows)>MAX_RECORDS:
            return dict(base,reason="review corpus exceeds bounded exact search")
        candidates=[v for row in rows if (v:=eligible(row)) is not None]
        if len(candidates)<2:
            return dict(base,reason="insufficient measured alternatives")
        import numpy as np
        model=Encoder(Path(model_dir))
        q=model.encode([query.strip()])[0]
        scores=[]
        for i in range(0,len(candidates),BATCH):
            rows=candidates[i:i+BATCH]
            scores.extend((model.encode([d for d,_ in rows])@q).astype(float).tolist())
        if len(scores)!=len(candidates) or not np.isfinite(scores).all():
            return dict(base,reason="invalid embeddings")
        order=np.argsort(-np.asarray(scores),kind="stable")
        top=float(scores[order[0]]);gap=top-float(scores[order[1]])
        evidence=dict(score=round(top,5),margin=round(gap,5),measured_candidates=len(candidates),
                      threshold=REVIEW_THRESHOLD,required_margin=REVIEW_MARGIN)
        if top<REVIEW_THRESHOLD or gap<REVIEW_MARGIN:
            return dict(base,reason="insufficient or ambiguous similarity",**evidence)
        return dict(base,status="candidate",candidate=candidates[int(order[0])][1],**evidence)
    except Exception as exc:
        # Do not log paths, local filenames, or database content on failure.
        return dict(base,status="unavailable",reason=type(exc).__name__)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description="Review-only offline metadata similarity")
    parser.add_argument("--index",required=True,type=Path)
    parser.add_argument("--model-dir",required=True,type=Path)
    parser.add_argument("--query",required=True)
    arg=parser.parse_args()
    print(json.dumps(review_candidate(arg.index,arg.query,arg.model_dir),ensure_ascii=True,indent=2))
