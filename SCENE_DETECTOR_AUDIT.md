# PySceneDetect + dense visual cut audit and narrow corrections

Exact audited parent c37f5dcdeae3e8e355a722ae22c25ae1d0044981,
tree 903bf587db8a11276585a44161256f58fddd8ebf. The existing pinned
PySceneDetect 0.6.7.1 wheel was imported in a separate cloud test target;
no model/media packages or dependency upgrades were installed. Actual
detector version and FFmpeg 7.1.6 local tools were tested. User PC,
Windows/backend performance and alternative FFmpeg version not tested
here. Optional package import remains local-only, never an installer
during a render.

## Actual independent authored controls

Five locally authored silent landscape CFR30/CFR60/VFR visual sources,
24 predetermined hard-cut frame indices, distinct 1/2/native-frame
foreign inserts and deliberate returning brightness flashes, gradual
dissolves and motion. Actual decode frame count and native source PTS
were independently read from local FFprobe, not FPS estimates. Controls
frozen before detection (manifest SHA-256
1df556c03e627da68dcfe494a34652ea3439a303e11334caf118077bdd712d82,
Git blob 671e3e09a38c374eab6a6028c425c97b45e2a782).
The fixed detector thresholds were not fitted or changed. A match means
one-to-one actual hard boundary within 0.05s, with separate ±0.0015s
native timestamp match. Intentional flashes and transitions are labeled
separately instead of being called real hard cuts. Original detector
source is archived exactly; its actual replay reproduces all original
event lists, metrics, and stale-cache result.

| Existing actual comparator | Hard hits | Missed | Unmatched |
|---|---:|---:|---:|
| Dense alone | 14/24 | 10 | 9 |
| Adaptive (production >=20s, nominal times) | 4/24 | 20 | 8 |
| Adaptive forced on short + long, nominal times (review) | 14/24 | 10 | 10 |
| Adaptive forced on short + long, native remap (review) | 19/24 | 5 | 5 |
| Original production union | 15/24 | 9 | 15 |
| **Corrected production union (native Adaptive only)** | **16/24** | **8** | **9** |

Native timestamp matches of the union 14→15. Every dense detector event
list is unchanged. Long VFR production Adaptive originally emitted all
six nominal-time events incorrectly positioned by 2.15–3.19 seconds
from actual decoded frame PTS (0/6 hard-cut hits). Its decoded frame
ordinals corresponded to 241 actual native frames. Native remapping
recovers five hard cuts and one intentional-flash event from the
unchanged detector; dense contributes the second rapid insert return.
Corrected VFR union recognizes all 6 hard boundaries rather than 5,
removes six false nominal-time events, and the isolated scope probe
no longer admits the one previously missed unsafe cross-cut window.

The final VFR native decoded tick is 24.0s despite the container's
declared duration23.8s. The corrected mapper admits only actual native
in-range cut times, does not extend source duration, and makes no
positive-origin or unverifiable clock assumption. It requires strictly
increasing actual FFprobe presentation ticks, stream and format zero
origin, exact contiguous detector start/end ordinals through the full
independent decoded frame count and stable source bytes. The detector
frame-index correspondence is that of the pinned default no-frame-skip
decoder; it is not a separate pixel-by-pixel cross-backend identity
proof. A missing, nonzero or ambiguous clock, count mismatch, decoder
failure or unsupported detector version does not emit nominal times as
exact; the existing dense fallback remains available.

The dense detector is still a 30fps resampled grayscale candidate
detector, not native-frame PTS proof. Intentional one/two-frame returning
flashes can still create false cut candidates (not repaired by assuming
all rapid returns are flashes: foreign single-frame inserts also exist).
The current short-duration Adaptive gate remains unchanged. On the fixed
short60 control, dense1/8 vs forced Adaptive6/8 with two native return
boundaries missed; short30 is complementary (dense misses a chroma cut,
Adaptive misses rapid return). This is promising evidence for separately
evaluating the short gate, not authority to change it on the already
observed controls. Hypothetically combining native-remapped Adaptive
for all lengths with unchanged dense yields22/24 hits and9 unmatched,
but is not installed here. Flash/dissolve thresholds, quality selection,
coarse guard and creative effects remain unchanged.

## Exact content/config cache correction

The prior on-disk dense cache depended on resolved path, file size and
integer modification time. The actual held-out replacement control
uses two valid silent source MP4 files padded with ISO free atoms to
identical 397670 bytes, exactly equal mtime nanoseconds
1700000000123456789, same path, different actual SHA-256. First picture
contains a strong cut at3.0s, second is uninterrupted motion. Original
cache incorrectly returned [3.0] after replacement while fresh detector
returned []; corrected cache returns [] matching fresh actual detection.

The new private cache binds exact content digest, declared duration,
actual implementation/source/config, decoder tool binary identity, NumPy
version or pinned PySceneDetect/OpenCV build as applicable. Old partial
path/stat-based cache entries are not reused. Only complete verified
detector observations are persisted, with atomic write and bounded valid
cache checks; failed/incomplete decode observations are not persisted.
Source replacement or config/tool change during detection fails closed.
Native Adaptive evidence is also safely cached to amortize its independent
frame-clock verification; no pictures/media/model data are cached.

Small local authored fixture production measurements (not user-hardware
benchmark): cold dense ~0.17–0.27s, warm content-bound dense ~0.001–0.004s;
cold native Adaptive ~0.14–0.37s on 22–24s fixtures, warm ~0.004–0.008s.
Cold native mapping adds an independent decoder clock pass; byte hashing
may cost more for large media. Ordinary job-local raw analysis memoization
still avoids repeated identical observations when possible. No claim that
the small synthetic performance predicts large 4K or Windows runtime.

## Reproduce

With locally installed exact pinned scenedetect==0.6.7.1:

    python -m evaluation.scenedetect_audit --frozen
    python -m evaluation.scenedetect_audit
    python -m unittest discover -s tests -p test_cut_evidence.py

The original and corrected measured reports retain exact authored
source digests, actual native PTS cut targets, event lists, score details,
scope probes and wall measurements. Five targeted controls passed
including actual pinned replay, exact source-cache replacement,
incomplete/config/mutated-source rejection, zero-origin count/continuity
and range proof, and unchanged short/disabled gate. These are engineering
boundary/clock safety checks, not actual artist edit preference, human
performance, or universal optimal detector thresholds. No real media,
protected music, owner hardware or model retrieval was performed.

Independent short-duration proposal rejected: review/v10-scene-short-gate-rejected commit 243da024fcfc1f0357c0d8887fd6fdf9c9b49836, actual authored6 cases (22 hard cuts). More hits16→18 and unsafe admits20→12 did not justify extra safe-window exclusions30→42 and loss of a previous 60fps foreign-insert return. Keep existing ≥20s gate, no threshold fitting; exact rejected data/standalone tests remain in that review, not runtime package.
