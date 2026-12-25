# Native pinned 8B Thinking / Instruct observations

This is a cloud-side **observed evidence summary**, not a new inference run
or a copy of the original machine receipt JSON. The owner-PC synthetic
receipts were saved before the PC went offline; this note and
evaluation/native_model_ab_observed.json preserve the concrete
measurements already returned by those tools. No original media, images,
model weights, private paths or hidden reasoning are included. No model
default changed. No human preference or expert-editor superiority has
been established.

## Model identity and installation boundary

The local default qwen3-vl:8b alias was the Q4_K_M Thinking variant,
manifest 9cf69da2b16d097f7def535917c4b55a95d6c7ee5700eb69ab86b01b3cfca487.
The separately authorized trial used
[qwen3-vl:8b-instruct-q4_K_M](https://ollama.com/library/qwen3-vl:8b-instruct-q4_K_M),
exact official registry manifest
70e58e37beb15464e19aa903dedb2cba828b89c0fb186f75ff2738c7347b96eb,
6,190,971,795 bytes. The publisher's
[model card](https://huggingface.co/Qwen/Qwen3-VL-8B-Instruct) and official
Ollama tag identify Apache-2.0. All five downloaded layer sizes and
SHA-256 values were independently verified before inference (see JSON).
Two graceful same-service resumes verified exact saved offsets, not a
restart or repeat download. The separate temporary model store and
loopback service preserved the original Thinking installation. Both
models were unloaded and the isolated service stopped before owner-PC
access ended; verified trial files remain intact.

## Matched full native edit

On exact source commit 326cfc6d0e5c1c6e48a6a7042434c93d84fe8238
(tree 06eb34135ec964371deea8238f536a68e92227c5), both models ran the
actual two-candidate pipeline on the same three authored 5-second
silent geometric sources, same brief, seeds 42/43, 480x854 at 30 fps.
No source, music or reference download and no fabricated upstream reply.

| Actual observation | Thinking | Instruct |
|---|---:|---:|
| Whole pipeline seconds | 542.08 | 91.92 |
| Parseable finals | 5/10 | 10/10 |
| Typed accepted final calls | 4/7 | 7/7 |
| Transport attempts | 16 | 11 |
| Footage label rows | 18/18 | 18/18 |
| Directed candidates | 0/2 | 2/2 |
| Actual retained story anchors | no valid requested anchors | 6/6 |

Both rendered two clean 9-second/270-frame H.264 NVENC silent masters:
all black/frozen/flashcut/soft/repeat fault lists empty, zero A/V-duration
gap, source-audio silence provenance verified, and preview clock/audio
preserved. Instruct returned valid optional title, style, alternate
pace, and two story replies on their first request; all six actual
reader anchors were retained (maximum source sampling error 15.295 ms).
A validated allowed gentle push was rendered in candidate 2 for both
models. Instruct temporal output retained four advisory establishment
rows, **not** verified subject motion. Instruct comparative final JSON
parsed but failed the independent preference validator; Thinking
exhausted context. Neither had validated pairwise preference votes.
Both selected technically by the existing competition fallback.

Crucially both Instruct story orders used CONTACT then APPROACH then
COMPLETE, not an evidently linear progression. The broad original brief
was not an explicit real-world chronology instruction, but this is a
real semantic shortcoming for requested progression, not a victory
from six retained anchors. On an earlier actual Thinking run of the
same settings (staged tree 457a1afaf4e8cdca2c49a53b999b6ecc08d1a6b5),
7/10 finals parsed, 6/7 typed accepted, 6/6 real anchors retained;
the exact same first-story input later failed in the latest run. One
run cannot establish stable quality or attribute all wall-time change
solely to model choice.

The exact committed hardware gate
b0f841cec448db445bf49ef34c5c93b83afb41ec separately passed actual
portrait 1080x1920/60 and landscape 1920x1080/60 using production NVENC
p6 VBR CQ17 High yuv420p BT.709 flags. FFprobe decoded eight H.264 High
frames with correct geometry/rate on each; zero CPU fallbacks. This is
hardware admission, not rendered aesthetic quality.

## Actual compact visual review and order bias

The exact earlier two silent masters were reused, not re-rendered for
the comparison. Original four-image request had 6,843 actual input
tokens; identical images with fewer duplicate numeric fields still
consumed 5,224. One combined chronological color panel, 16 samples
per candidate, 108x192 native-aspect color tiles, actual opening and
final frames and every writer shot, used 1,871 tokens on both models.
Actual maximum sample gaps were 25 and 31 frames; this sparse view
does not establish unseen motion, audio or fine-detail quality.
Exact ordered/swapped panel and original image digests are recorded
in the companion JSON.

Thinking returned two validated swapped replies (3.86/3.92 s), but
both selected the first slot and hence opposite actual candidates.
Instruct returned two validated first-attempt null preferences
(0.55/1.34 s), not a forced positional winner, yet described visibly
different progressions as similar. There is no validated non-null
preference for either. Fixed interior representative frames from each
writer shot plus true endpoints yielded accurate independent Thinking
descriptions on both candidates, but subsequent cited swapped votes
still selected the first position twice. Instruct's same fixed-interior
observation requests returned short final JSON on both attempts but
failed the independent complete-frame/description validator; no
dependent rank was evaluated. This establishes measured headroom
and a factual evidence method, not reliable creative ranking.

## Frozen objective box test and explicit constraint assembly

Standalone exact harness commit 7455219b888ccd3c812fb7d7cb71190cadcd5dab,
script SHA-256 e044a7a28d86f0a08a66966e6f6f1fbb62667eaee76cead67daeaa67dc11b210;
one local frozen authored box fixture
9f59d3a468f4b824486c1035fd7fbcc8d87780911360c4a4be439cf05af63cd5.
Native JPEG bytes differed from earlier cloud historical checksums;
both native models received the same frozen actual inputs. The
harness used fixed seed 919, temperature 0, context 8192, output cap
3000 and requested think=false. Ten actual calls per model.

| Objective observation | Thinking | Instruct |
|---|---:|---:|
| Valid schema calls | 10/10 | 10/10 |
| Correct typed visible states | 2/3 | 3/3 |
| Both swapped positive rows correct | yes | no |
| Missing state abstention | no | no |
| Equal evidence abstention | yes | no |
| Total seconds including load | 53.438 | 10.828 |
| Peak observed GPU use MiB | 8335 | 8335 |

Neither passed all strict gates. Typed Instruct perception recognized
open/empty, open/yellow star, and closed/not visible; Thinking saw
a star in its neutral description but incorrectly typed that same
open box as empty. Thinking nevertheless chose the objective order
in both swapped panels; Instruct always chose the first positive
slot. These are complementary strengths, not justification to use
one model as an aesthetic judge.

A separate actual Instruct text-only request extracted the three
explicitly ordered box requirements, each with a literal brief
quote. It left interior uncertain for the quote requiring a closed
box. The first overly strict validator rejected that answer.
Replaying the **same actual** extraction and independently observed
facts, with the unspecified interior unconstrained rather than
invented, yielded the unique legal cards [3,1,2], actual source frames
15,60,105 forward. An external feasibility check gave row 1 in the
first panel, row 2 when swapped, abstention when a required state was
missing and abstention when two rows had identical evidence. Four
of four narrow objective legality controls passed. Actual Thinking
ambiguous/missing factual states were rejected. A removed factual
observation and a nonexplicit brief abstained. This is a deliberately
narrow lexical box-domain diagnostic, not general narrative
understanding, human preference or a production adoption decision.
No generalized separate geometric-constraint inference/render was
performed before owner-PC access ended.

The companion observed summary preserves known hashes, real model
facts, actual anchor samples, result timings and limitations, rather
than claiming that unavailable native raw receipts were fetched or
revalidated from cloud.

Public model/source/Git and authored synthetic evidence digests;
pragma: allowlist secret.
