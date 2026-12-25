"""Offline semantic reference-retrieval comparison; no source media or API.

The frozen query labels describe existing measured *metadata*, not expert
ratings or new image observations. The optional model is a separate CPU ONNX
process; nothing here changes the editor's runtime retrieval or installs assets.
"""
import argparse
from hashlib import sha256
import json
from pathlib import Path
try:
    import resource
except ImportError:
    resource=None  # Windows has no POSIX resource module
import sys
import tempfile
import time

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from studio.semantic_retrieval import Encoder, MODEL_REVISION, REVIEW_MARGIN, REVIEW_THRESHOLD, description

# Positions refer to the exact reviewed 22-source corpus, not ranking order.
# Labels and paraphrases were fixed before inference.
LABELS = (
    "Cosmic Cycles 5 Planetary Fantasia",
    "Cosmic Cycles 7 Echoes of the Big Bang",
    "Guadeloupe fortress architecture montage",
    "Cosmic Cycles 2 Earth Our Home",
    "Nature montage around Aberfeldy",
    "Makeup demonstration - Time Lapse",
    "Time Lapse Pregnancy - 6800 pictures in 37 seconds",
    "Port of Amsterdam - SAIL 2015 (no audio)",
    "Colin Wierenga - Steun (2018)",
    "Crunnchy - Lovey Dovey Witches (2020)",
    "Millie Alexandra - Sign Me Up!",
    "Oksval Nesodden (2018-05-26)",
    "Koral Valladolid - Flying the Coop (2021)",
    "Kenta Hiraku - Elegy (2012)",
    "Mirra Tubiolo - Your Precious Moon (2020)",
    "A 4K Video Reel by Bright Side Network Inc.",
    "The Himalayan - Mt. Everest Base Camp trek HD Time Lapse",
    "Biking the Great Wall (no audio)",
    "After Storm (4K Resolution)",
    "Yellow-eyed Penguins (no audio)",
    "2 Weeks In Italy - A Cinematic Travel Film",
    "10 Things to Eat at Rot Fai Night Market in Bangkok",
)
CALIBRATION = (
    ("extraterrestrial worlds", (0, 1)),
    ("brick fortifications and heritage buildings", (2,)),
    ("pastoral grazing livestock", (4,)),
    ("lipstick contouring beauty routine", (5,)),
    ("expectant parents", (6,)),
    ("pedaling off-road on a bike", (17,)),
    ("seabirds in native habitat", (19,)),
    ("snacking at hawker stalls", (21,)),
    ("rapper performing in concert", ()),
    ("vintage racecars at a circuit", ()),
    ("goalkeeper saves a penalty", ()),
    ("luxury wristwatch restoration tutorial", ()),
    ("step by step sushi chef lesson", ()),
    ("home workout pushups tutorial", ()),
    ("wedding ceremony choreography", ()),
    ("boxing championship training", ()),
)
HELD_OUT = (
    ("interstellar star nurseries", (1,)),
    ("world from orbit and global warming", (3,)),
    ("defensive stone ramparts on a Caribbean island", (2,)),
    ("flocks among rural meadows", (4,)),
    ("beauty product application routine", (5,)),
    ("couple expecting their child", (6,)),
    ("harbor full of ships viewed from above", (7,)),
    ("conjurers in a cartoon", (8,)),
    ("sorceresses falling in love", (9,)),
    ("friends communicating with their hands", (10,)),
    ("Scandinavian shoreline aerial views", (11,)),
    ("handmade frame-by-frame Japanese short film", (13,)),
    ("remembering a loved one in a cartoon", (14,)),
    ("gadget brand demo showcasing consumer electronics", (15,)),
    ("high altitude expedition hiking", (16,)),
    ("two-wheel adventure atop ancient Chinese ramparts", (17,)),
    ("rain clearing over the ocean", (18,)),
    ("flightless aquatic birds in a natural habitat", (19,)),
    ("Southern European streets churches and countryside", (20,)),
    ("open-air food vendors after dark", (21,)),
    ("pregnancy couple timelapse", (6,)),
    ("mountain biking Great Wall", (17,)),
    ("a cinematic Tupac performance portrait", ()),
    ("neon JDM drift montage at night", ()),
    ("Messi football goal highlights", ()),
    ("high intensity gym bodybuilding", ()),
    ("streetwear runway sneakers closeup", ()),
    ("skateboard kickflip slow motion", ()),
    ("animation meme about boxing championship", ()),
    ("documentary on shark hunting seals", ()),
    ("nighttime graffiti lettering speedpaint", ()),
    ("cinematic cooking lesson: pizza dough", ()),
    ("neurosurgery magnified robotic operation", ()),
    ("cathedral wedding vows and dance", ()),
    ("dramatic courtroom interrogation", ()),
    ("hairstyle braiding tutorial", ()),
)

def corpus(index):
    index.bootstrap_seed()
    rows=index.db.execute("SELECT payload,profile,mode,key FROM refs WHERE profile IS NOT NULL").fetchall()
    by_title={json.loads(r["payload"])["title"]:r for r in rows}
    assert all(t in by_title for t in LABELS), "Frozen original corpus is missing a source"
    # Isolate this frozen holdout from newly added works. Never use an owner's DB.
    keys=[by_title[t]["key"] for t in LABELS]
    assert len(set(keys))==len(LABELS)
    with index.db:
        marks=",".join("?" for _ in keys)
        index.db.execute(f"DELETE FROM terms WHERE key NOT IN ({marks})",keys)
        index.db.execute(f"DELETE FROM refs WHERE key NOT IN ({marks})",keys)
    text=[]
    for t in LABELS:
        row=by_title[t]
        assert row["mode"]=="curated-visual-only"
        data=json.loads(row["payload"])
        text.append(description(data,json.loads(row["profile"])))
    if sha256(json.dumps(text,ensure_ascii=True).encode()).hexdigest()!=            "ede29df70886b73c63a012fa9fb3dc8d554418cd96be47af53839e0293bb5f8b":  # pragma: allowlist secret
        raise ValueError("Frozen 22-reference text changed; re-audit labels before measuring")
    return keys,text



def summarize(rows, choices):
    positives=sum(bool(r["labels"]) for r in rows)
    negatives=len(rows)-positives
    admitted=sum(bool(c) for c in choices)
    correct=sum(bool(c and c[0] in r["labels"]) for r,c in zip(rows,choices))
    wrong=sum(bool(c and c[0] not in r["labels"]) for r,c in zip(rows,choices))
    return dict(correct_first=correct,wrong_first=wrong,admitted=admitted,
                positives=positives,negatives=negatives,
                negative_false_accept=sum(bool(c and not r["labels"]) for r,c in zip(rows,choices)),
                hit3=sum(bool(set(c[:3]) & set(r["labels"])) for r,c in zip(rows,choices)),
                extraneous=sum(len(set(c[:3])-set(r["labels"])) for r,c in zip(rows,choices)),
                abstained=len(rows)-admitted)


def semantic(rows, threshold, margin):
    return [r["ranking"][:1] if r["top"]>=threshold and r["gap"]>=margin else [] for r in rows]


def compare_split(index,keys,encoder,doc_vectors,queries):
    import numpy as np
    result=[]
    for query,labels in queries:
        t=time.perf_counter()
        lexical=[keys.index(r["key"]) for r in index.retrieve(query,limit=3,measured=True)]
        lexical_ms=(time.perf_counter()-t)*1000
        t=time.perf_counter()
        scores=(doc_vectors@encoder.encode([query])[0]).astype(float);order=np.argsort(-scores)
        dense_ms=(time.perf_counter()-t)*1000
        result.append(dict(query=query,labels=list(labels),lexical=lexical,ranking=order.tolist(),top=float(scores[order[0]]),
                           gap=float(scores[order[0]]-scores[order[1]]),lexical_ms=lexical_ms,dense_ms=dense_ms))
    return result


def vector_speed():
    import numpy as np
    import faiss
    faiss.omp_set_num_threads(1)
    rng=np.random.default_rng(42);report=[]
    for n in (22,1000,10000,50000):
        docs=rng.standard_normal((n,384),dtype=np.float32)
        docs/=np.linalg.norm(docs,axis=1,keepdims=True)
        queries=rng.standard_normal((101,384),dtype=np.float32)
        queries/=np.linalg.norm(queries,axis=1,keepdims=True)
        base=time.perf_counter()
        ix=faiss.IndexFlatIP(384);ix.add(docs)
        added_ms=(time.perf_counter()-base)*1000
        def numpy_rank(q):
            x=docs@q;top=np.argpartition(-x,2)[:3]
            return top[np.argsort(-x[top])]
        numpy_rank(queries[0]);ix.search(queries[:1],3)
        ts=[];tf=[];agreement=0
        for q in queries[1:]:
            t=time.perf_counter();a=numpy_rank(q);ts.append((time.perf_counter()-t)*1000)
            t=time.perf_counter();b=ix.search(q.reshape(1,-1),3)[1][0];tf.append((time.perf_counter()-t)*1000)
            agreement+=int(np.array_equal(a,b))
        report.append(dict(rows=n,vector_mib=round(docs.nbytes/1048576,3),faiss_add_ms=round(added_ms,3),
                           numpy_p50_ms=round(float(np.median(ts)),5),numpy_p95_ms=round(float(np.percentile(ts,95)),5),
                           faiss_p50_ms=round(float(np.median(tf)),5),faiss_p95_ms=round(float(np.percentile(tf,95)),5),
                           exact_order_matches=agreement))
    return report


def run(folder,scale):
    import numpy as np
    sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
    from studio.references import Index
    t=time.perf_counter();encoder=Encoder(folder);startup=time.perf_counter()-t
    with tempfile.TemporaryDirectory() as temp, Index(Path(temp)/"eval.sqlite") as index:
        keys,descriptions=corpus(index)
        t=time.perf_counter();vec=encoder.encode(descriptions);embed=time.perf_counter()-t
        calibration=compare_split(index,keys,encoder,vec,CALIBRATION)
        # Select a simple query-independent threshold and margin on calibration
        # only. Penalize wrong admissions more than abstention, select higher
        # precision if two policies perform equally. No held-out retuning.
        options=[]
        for threshold in (.25,.30,.35,.40,.45,.50,.55,.60,.65,.70,.75):
            for margin in (0.,.025,.05,.075,.10):
                out=semantic(calibration,threshold,margin)
                m=summarize(calibration,out)
                options.append((m["correct_first"]-3*m["wrong_first"],-m["wrong_first"],m["correct_first"],threshold,margin))
        _,_,_,threshold,margin=max(options)
        assert (threshold,margin)==(REVIEW_THRESHOLD,REVIEW_MARGIN), "Calibration or corpus drift: review before retuning"
        held=compare_split(index,keys,encoder,vec,HELD_OUT)
        def report(rows):
            lexical=[r["lexical"] for r in rows]
            full=[r["ranking"][:3] for r in rows]
            gated=semantic(rows,threshold,margin)
            hybrid=[a or b for a,b in zip(lexical,gated)]
            return dict(lexical=summarize(rows,lexical),unthresholded_dense=summarize(rows,full),
                        thresholded_dense=summarize(rows,gated),lexical_first_fallback=summarize(rows,hybrid),
                        lexical_ms=dict(p50=float(np.median([r["lexical_ms"] for r in rows])),
                                       p95=float(np.percentile([r["lexical_ms"] for r in rows],95))),
                        dense_ms=dict(p50=float(np.median([r["dense_ms"] for r in rows])),
                                     p95=float(np.percentile([r["dense_ms"] for r in rows],95))))
        result=dict(model_revision=MODEL_REVISION,docs=len(keys),corpus_text_sha256=sha256(json.dumps(descriptions,ensure_ascii=True).encode()).hexdigest(),
                    threshold=threshold,margin=margin,model_startup_s=startup,embed_all_s=embed,
                    max_rss_mib_before_scale=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/1024 if resource else None,
                    calibration=report(calibration),held_out=report(held),held_out_rows=held,calibration_rows=calibration)
    if scale:result["scale"]=vector_speed()
    print(json.dumps(result,indent=2))


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--model-dir",type=Path,required=True)
    parser.add_argument("--scale",action="store_true")
    args=parser.parse_args()
    run(args.model_dir,args.scale)
