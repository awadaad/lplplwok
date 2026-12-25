# Reproduce the comparison

Use Python 3.12 with requirements.txt, FFmpeg and ffprobe. Run commands from the editor project. Use empty output directories. The archived 9.24 build must have SHA-256 590aeefcbd0d10b19f6ad004e49bc845e5abdbd7593766fc76fec741afb6b54c.

    python -m zipfile -e EditorAI-9.24-dev.zip baseline924
    python evaluation/fixture.py orbit
    python evaluation/replay.py baseline924 orbit before
    python evaluation/replay.py . orbit after
    python evaluation/measure.py orbit/accents.json before after

The two replays supply identical local media and the Telegram message `/local 1 8s fast from start`. This is the local-media Telegram route. Both runs enter Bot.handle and the real queue, then invoke Bot.run_job synchronously. An offline transport intercept checks the preview MP4 header. The master, two trial histories and selection come from the normal editor. Seeds 0 and 1, 640 × 360 at 30 fps, landscape montage and no external research, AI, captions or neural interpolation are deliberate controls. The normal worker loop, fetching by subject, GPU path, Windows and Telegram network are outside this test.

## Blind review

Keep the organizer apart from reviewers. Give each viewer only one assigned directory containing index.html and anonymous MP4s. Open the page locally with a browser, play in order with sound at fixed volume and save a JSON ballot. No services or uploads are involved. Keep private.json and all labelled editions away from viewers. Preserve original ballot filenames. The pilot has two counterbalanced orders. It is for checking playback and collection, excluded from the held-out study.

    python evaluation/blind.py pilot pilot_inputs pilot_packets 2
    python evaluation/blind.py tally pilot_packets/private.json pilot_ballots

Pilot inputs are brief.txt, baseline.mp4 and challenger.mp4. For the supplied Orbit pilot use Orbit-organizer.json as the private key. The public ZIP contains two folders for two different viewers. Anyone who already saw a labelled render is ineligible for a blind comparison of that case.

## Held-out evaluation

Prism and Tide were generated after the editing changes were fixed. They were excluded from tuning and have independent footage, tracks and SHA-256 manifests. The two cases are procedural motion graphics. They do not represent unseen real sports, automotive or performance clips.

1. For a fresh replication, generate new directories with `python evaluation/holdout.py cases orbit`, then run `python evaluation/paired.py baseline924 . cases/Prism` and repeat for Tide. The supplied case archive already includes both machine submissions. Re-encoding can change file hashes. Use the supplied inputs for comparisons against the supplied submissions.
2. For additional real cases, place brief.txt, music.wav and one authorized MP4 under footage/ in a fresh directory. The supplied automated replay assumes an eight-second fast montage from track start and uses the short bot command documented above. For different briefs adapt both replays identically before freezing. Use `python evaluation/blind.py freeze CASE TUNING_DIRECTORY` and record the printed digest externally before editing. The check rejects identical files, not perceptually similar footage, so independently separate creators, subjects and source sessions. Never optimize on held-out votes.
3. Independently recruit skilled short-form editors with verifiable portfolios. Give each only the identical brief, music and footage, never the existing renders. Record qualification, authorization, turnaround and input digest outside the viewer packet. Obtain human.mp4 and human.sha256 containing the exact frozen.json digest attested by that editor. This is a provenance declaration. Hashing alone cannot establish skill, authorship or actual source use. Check compliance, equal duration, no attribution overlays and comparable playback levels before enrollment. Do not substitute downloaded references or generated stand-ins.
4. Allocate fresh reviewers at random in multiples of six per case, with equal counts for all presentation orders. Pre-register sample size, eligible viewers and exclusions before viewing. Use separate cases for different human editors. Example for 24 independent viewers per case

       python evaluation/blind.py study cases/Prism prism_packets 24
       python evaluation/blind.py tally prism_packets/private.json prism_ballots

5. The tool strips metadata, re-encodes each entry once with common settings, creates neutral A/B/C files and records the assignment key privately. The organizer should collect one complete ballot per assigned code. The tally rejects missing forms and invalid labels. Keep engineering metrics hidden until voting closes.

Primary outcome is a single replay choice among the three edits or tie. Secondary choices cover hook, transitions and music fit. Publish raw counts and ties per case, report missing data and qualification separately, and include uncertainty clustered by brief and viewer before generalizing. A three-way choice does not estimate a head-to-head win rate. Do not infer human parity from two generated cases or a technical score.

### Frozen input digests for the supplied archive

| Case | SHA-256 of frozen.json |
|---|---|
| Prism | 1c782d359ee4a5e7076cf03b05f69b3d51c5b7138a713c8d0b4f3dd5fe757f68 |
| Tide | 21325a8b6cd472d91eb26dadd97c7d5ec54ae647704831bf294e751f006d8fe9 |

The separate Prism-brief.zip and Tide-brief.zip contain the inputs and submission instructions only. Use these for editors. The organizer archive contains the full case directories including machine renders, reports and manifests. Never provide this archive to viewers or human editors.

### Playback duration check

The supplied Tide challenger master contains 239 frames (7.967 seconds) and eight seconds of audio. Its original master and metrics are preserved. The other three held-out masters have 240 frames. This is a technical defect in the held-out result. For playback only, the packet builder accepts 640 × 360 at 30 fps within one frame of eight seconds, holds the last video frame or trims the tail to 240 frames and pads or trims audio to eight seconds. Exclude cases outside this tolerance. The padding can itself be perceptible. Do not treat playback normalization as an editor fix.

## 9.26 critique and soundtrack reproduction

From the repository root, with the same environment as the 9.25 pilot, generate the Orbit fixture or extract the preserved Orbit-inputs.zip. Use fresh output folders. The commands below use POSIX shell syntax.

    python evaluation/fixture.py orbit
    python evaluation/creative.py . orbit runs/creative
    SUBJECT=1 python evaluation/creative.py . orbit runs/auto
    SUBJECT=1 EDITOR_ORIGINAL_SCORE=0 python evaluation/creative.py . orbit runs/degraded
    python evaluation/audit_mix.py runs orbit
    python evaluation/frame_tail.py

The creative test sends the same fast eight-second local command and supplied Pulse WAV to both candidates. The second treatment attempts to hold through the pickup before an early strong hit. The final master is edit.mp4. The captured trial_0.mp4 and trial_1.mp4 are the original alternatives and revision-*.mp4 files are individually captured repair attempts when warranted. history.json contains the trial journal. For blind replay use the pilot builder with the two alternatives and avoid showing labels or metrics to viewers.

The subject run enters the ordinary message handler with “Orbit 8s fast”, an exact local subject match and no song attachment or stored track. A single candidate isolates soundtrack behavior. The negative control disables original synthesis. All runs intercept Telegram transport and block network calls. This tests routing, planning, real mixing, encoding, decoding and the preview handoff. It does not evaluate online search, autonomous research or delivery to a phone.

The mix auditor recomposes the source WAV, checks the sample range and SHA-256 against the selected trial, then looks for the waveform in the decoded AAC. It also checks the explicit track and attempts the same test against the effects-only negative control. The separate frame-tail probe creates its own test pattern and AAC tone. Different FFmpeg versions may already fix the legacy behavior.

## Portrait framing comparison

Use a separate checkout at f397353 for BASE and the current checkout as the working
directory. Set the environment variable EDITOR_REPLAY_BRIEF to the exact string
`/local 1 8s aura edit vertical from start`. Then run

    python evaluation/fixture.py KIT
    python evaluation/replay.py BASE KIT before
    python evaluation/replay.py . KIT after
    python evaluation/measure.py KIT/accents.json before after
    python -c "from evaluation.measure import orbit_visibility as check; print(check('before/edit.mp4'),check('after/edit.mp4'))"

Inspect both masters, including each opening and the source change near the end.
The center patch count is specific to the bright racing craft. Do not rank general
edits by brightness. Compare selected seed and source times in history.json before
attributing any difference to a single operation. Test data stay outside Git.

## C1 and I1 — keyframed reveal

Repeat the portrait comparison above with BASE at 66caf73. Use fresh output
folders. Set EDITOR_REVEAL=0 to test the original camera on the new branch.
Leave it unset for the composition. From the project root run

    python -c "from evaluation.measure import reveal_comparison as check; from pathlib import Path; import json; print(check(Path('before'),Path('after'),json.loads(Path('KIT/accents.json').read_text()),30))"

Compare the source windows, decoded audio and planned peak before interpreting
any difference. The peak is a scheduled frame. Check visible motion in the
decoded video separately. Inspect both directions of the zoom for duplicated
edges, clipped subjects, and conflicts with transitions.

## C2 and V1b — reproduce the camera decision

Use the current scripts with a checkout at `46e2f12` in BASE. The example
uses POSIX shell syntax. Use new output directories outside the source tree.
All inputs come from the Orbit generator. Start with the normal checks.

    python -m unittest discover -s tests
    python reference_benchmark.py
    python evaluation/frame_tail.py
    python benchmark.py
    python evaluation/fixture.py ../kit

First hold the shot and music fixed. The controls bypass the planner and
quality-control replacements. The renderer still tracks, animates, mixes
and encodes the result. The ordinary camera retains its programmed push-in.

    EDITOR_REVEAL=1 python evaluation/framing.py BASE ../kit ../previous
    EDITOR_REVEAL=0 python evaluation/framing.py BASE ../kit ../previous-off
    EDITOR_REVEAL=0 python evaluation/framing.py . ../kit ../clean
    EDITOR_REVEAL=1 python evaluation/framing.py . ../kit ../reviewed
    python evaluation/framing.py --compare ../clean ../reviewed
    python -c "from evaluation.measure import orbit_visibility as check; print([check('../'+d+'/boundary.mp4') for d in ('previous','previous-off','clean','reviewed')])"

The comparison decodes the files again and checks their video and audio
hashes against framing.json. The two rejected effects should reproduce the
clean video exactly. Inspect frame 15 and the opening and closing motion
in large.mp4. The boundary clip ends precisely where the next scene starts.

Then test both settings through the same simulated Telegram handler.

    export EDITOR_REPLAY_BRIEF='/local 1 8s aura edit vertical from start'
    export EDITOR_CAPTURE_TRIALS=1
    EDITOR_REVEAL=0 python evaluation/replay.py . ../kit ../off
    EDITOR_REVEAL=1 python evaluation/replay.py . ../kit ../on
    python evaluation/measure.py ../kit/accents.json ../off ../on
    python -c "from evaluation.measure import reveal_comparison as check; from pathlib import Path; import json; print(check(Path('../off'),Path('../on'),json.loads(Path('../kit/accents.json').read_text()),30))"

Capture saves the pre-repair alternatives and any transition revision next
to the final edit. Check history.json for a matching seed, source windows
and decoded audio before comparing. The local framing review records
estimated fractions in opening, peak and hold order. Review each decoded
result visually, including samples between the three probes.

## V1 — Transit tracking

Use the current scripts and a separate BASE checkout at 1873647. Use fresh
directories. The fixed comparison uses no models, network or credentials.

    python evaluation/transit.py generate ../kitV1
    python evaluation/transit.py render BASE ../kitV1 ../before
    python evaluation/transit.py render . ../kitV1 ../after
    python evaluation/replay.py . ../kitV1 ../bot

Compare the metrics and frame traces in each trace.json. Registration matches
the decoded full-height portrait crop to its corresponding source frame.
Uncertain positions fail the run. Only unobstructed frames count toward error
and clipping. Recovery begins when the car fully clears the post and needs
three consecutive frames within 10% of center. Null means no such run.
The separate bot replay types "Transit 8s hard edit vertical from start"
with an exact local clip and supplied score in a disposable profile. Cut times,
effects and speed can change, so fixed-frame registration is inappropriate here.

## Profiling the offline Telegram replay

Use the checked-out development source, an installed Python 3.12 environment
with the editor dependencies, FFmpeg and two fresh directories. In PowerShell
from the repository root run

    python evaluation/transit.py generate ../probe-media
    $env:EDITOR_PROFILE = '1'
    $env:EDITOR_REPLAY_MIXED = '1'
    python evaluation/replay.py . ../probe-media ../probe-result
    Get-Content ../probe-result/resources.json
    Remove-Item Env:EDITOR_PROFILE, Env:EDITOR_REPLAY_MIXED

The replay intercepts Telegram, disables external models and network
requests, and uses synthetic footage. It writes local resources.json,
history.json and edit.mp4. The profiler measures the job including preview
delivery. Stage durations include nested calls and retries. Do not sum them.
RSS is sampled across Python and descendants roughly every 200 ms and can
double-count shared pages. NVIDIA readings use nvidia-smi roughly once a
second. They cover the entire device, including other programs. A missing
reading is unknown. Short spikes can escape sampling. The selected encoder
and any probe fallback are reported separately. This test cannot predict
model memory or full-resolution performance.

## Preregistered matched AI vs human study (v10)

This is the actual preference protocol, separate from the synthetic engineering
fixtures and old three-way pilot. It uses only explicitly supplied authorized
local media. It never acquires songs or footage, uploads packets, recruits
reviewers, or invents votes.

1. Recruit independent, skilled short-form editors, record qualifications and
   source compliance privately, and choose unseen, representative briefs
   across several genres and source sessions. Randomly allocate independent
   reviewers who have not seen labelled edits; each reviews only one case.
   Agree budget/turnaround, duration, display format, and allowed source
   materials in the brief, including whether sound is permitted. Give both
   editors the same brief and media, not one another's work.
2. Create a private directory outside the repository. Add protocol.json with
   an exact 40-character AI commit and one case object per brief. Set
   `"study_mode":"rehearsal_v1"` for software checks, pilot ballots, or simulated
   data. This is the default for newly frozen studies. Only set
   `"study_mode":"human_panel_v1"` for a real independent panel booked *before*
   either side edits; modes cannot be changed after freezing. Example rehearsal:

       {"build":"<exact AI commit>","study_mode":"rehearsal_v1","cases":[
         {"id":"case01","genre":"sport","source_group":"session01",
          "width":1080,"height":1920,"fps":60,"frames":1800,
          "human_editor":"editor01","reviewers":["r01","r02"],"audio":"silent"}
       ]}

   Preflight a real panel with `python -m evaluation.matched audit-plan PRIVATE_STUDY`.
   Inspect `eligible` and every listed issue; `freeze` enforces eligibility for
   human panels. A minimum crossed allocation uses three genres and three skilled
   editors A/B/C: four independent source groups per genre; in genre 1 assign two
   cases each to A/B, in genre 2 two each to B/C, in genre 3 two each to C/A.
   Use six *different* reviewers per case (72 in this design); do not reuse a viewer.
   With larger designs use at least two cases per represented genre/editor cell,
   at least two editors per genre and at least three cases per editor. No editor
   can account for more than half of any genre, and no genre for more than half
   the panel. Record who made the cuts, not different aliases for one editor.

   Under cases/case01/ place brief.txt and assets/ containing the authorized
   original footage and, for musical briefs, the supplied permitted recordings.
   For a silent brief use audio:"silent"; any audio stream must be silent.
   Formats can be portrait or landscape, 24/25/30/50/60 fps, one to 180 seconds.
   Use actual held-out source sessions and subjects, not merely different file
   hashes. Distinct reviewer and editor pseudonyms are required.
3. Before editing, freeze against the actual tuning corpus:

       python -m evaluation.matched freeze PRIVATE_STUDY TUNING_CORPUS
       python -m evaluation.matched token PRIVATE_STUDY case01

   Freeze also inventories the complete supplied tuning and held-out media:
   for each exact file SHA-256, decode the entire unambiguous visual stream in
   its native pixel format and geometry, and seal the exact frame-sequence
   identity. Container metadata, timestamps and audio do not make a visual
   source independent. Identical decoded sequences across tuning/held-out or
   distinct held-out groups reject before sealing. Bytes and all held-out
   inputs are rechecked after decoding. The audit never follows playlists or
   URLs; unsupported, ambiguous, corrupt or over-budget sources abstain rather
   than hashing a prefix. A real human panel requires complete coverage (at
   least one verified visual in the supplied tuning corpus and each case).
   Current bounds are 2,048 unique files, 2 GiB encoded per file, 4,096 pixels
   per dimension, 18,000 frames/12 billion decoded pixels per visual source,
   120 billion total decoded pixels, 150 seconds per decode and 900 seconds
   overall. Do not omit actual tuning files merely to fit a study's budget;
   a rehearsal can retain incomplete coverage but cannot make a human claim.
   Only exact native frame identity is checked, not scene-level leakage under
   crops, excerpts, re-encoding or similar footage. Organizer verification of
   true unseen source sessions remains necessary.

   Record the freeze digest outside the editable study folder, before either
   editor renders. For each case, collect ai.mp4 and human.mp4 plus ai.json
   and human.json. Each attestation specifies the case token and master hash:

       {"input_digest":"<case token>","media_sha256":"<master SHA-256>",
        "author":"<AI commit or human_editor ID>","same_inputs":true,"authorized":true}

   Attestations are declarations, not proof of actual author identity, source
   compliance or skill. The organizer independently verifies them and checks
   that no visual watermarks or attribution spoil blinding. Do not tune on
   these held-out cases or substitute a new reviewer after looking at results.
4. Build packets after all masters arrive. Use the externally recorded digest:

       python -m evaluation.matched pack PRIVATE_STUDY PRIVATE_PACKETS FROZEN_DIGEST

   Every master must have the exact registered dimensions, decoded frame count
   and cadence, duration and a decoded audio track: silence for silent briefs, non-silent PCM for sound
   briefs. Nonzero samples do not establish provenance, audibility or musical fit. Do not repair
   masters for evaluation. The tool strips metadata and creates identically
   encoded playback copies, with hashes preserved in the private assignment
   key. Packaging also decodes the final playback copies and compares exact
   frame and PCM-block hashes, rational presentation timestamps, and stream
   interpretation. It rejects identical presented cuts within or across cases
   even when container bytes differ, before publishing any packets. This is
   exact identity, not a perceptual-duplicate or source-leakage detector.
   The private key also seals the exact generated index.html of each
   anonymous packet, including its frozen brief, neutral presentation and
   assigned-code export logic. Record the printed key digest before sending
   packets. Give each
   reviewer only their assigned random-code folder (not private.json);
   privately track delivery by reviewer pseudonym. The viewer opens index.html
   locally, watches A then B with the same display and volume, and saves the
   named ballot. New packets embed only their assigned anonymous random code
   in the ballot JSON; no reviewer name, author label or presentation mapping
   is disclosed. Verify the actual reviewer identity separately.
5. Collect unchanged ballot files and filenames into a fresh private directory.
   Keep the original retained index.html, A.mp4 and B.mp4 in every assigned
   packet directory next to private.json; do not edit the page, re-encode or
   swap the files. Never fill
   a missing assignment by renaming or copying a different ballot:

       python -m evaluation.matched tally PRIVATE_PACKETS/private.json BALLOTS KEY_DIGEST

   The primary outcome is strict AI replay/share majority across all assigned
   viewers of a case. Ties count against the AI threshold; missing ballots
   block the gate. The one-sided exact binomial case sign test requires p<=.05.
   Human-panel evidence additionally requires an eligible preregistered design
   and a strict majority of cases won in **each genre and against each represented
   editor**, a sealed complete visual source-identity inventory from freeze,
   and a sealed, complete distinct-decoded-playback inventory from packaging.
   New assignment keys also seal the anonymous-packet ballot schema; each
   exported ballot must carry exactly the assigned code matching its filename.
   Missing, mismatched and copied-under-another-filename ballots reject.
   Identical answer patterns from different correctly bound packets remain
   valid; code binding catches assignment errors, not dishonest people or
   altered JSON. A historical key without either inventory or without the
   ballot-binding schema can reproduce explicitly named numerical thresholds,
   but cannot authorize a human-panel preference claim. Tally also hashes
   every retained A/B file against the sealed playback hash of that case and
   assigned side. The report counts exact matches, missing/unreadable and
   mismatched copies. Missing packets, modified bytes, swapped sides or
   missing/invalid sealed playback hashes block human and generic preference
   authorization while keeping the numerical ballot arithmetic visible.
   A byte-identical retained copy is valid. Tally independently verifies
   each retained index.html against its sealed packet-specific page hash;
   a missing/altered/swapped page or absent/invalid page inventory also
   blocks authorization even with unchanged media and bound ballots.
   The original frozen brief and anonymous playback instructions must remain
   intact. These are local retained-file checks, not proof of the actual
   page or files seen or watched by a reviewer. An unbound key cannot
   authorize the generic preference threshold either. These subgroup
   checks prevent a pooled win from masking an editor
   matchup; they are not per-subgroup tests of significance or a power calculation.
   The report distinguishes the historical case-mix threshold, numerical panel
   threshold, and the actual human-panel threshold. A rehearsal never counts as
   human evidence. Keys frozen before these modes retain their historical result;
   they cannot be promoted to the new human-panel threshold.

   Review raw replay/share counts and individual cases. `presentation_choice_counts`
   tracks A/B/tie choices; extreme side preference is a warning, not a way to
   exclude reviewers after the fact. Within-case agreement counts unordered
   pairs agreeing on AI/human/tie after undoing the random order; pairs are
   not independent votes and are not used in the sign test. Genre, human editor
   and sound/silent breakdowns report [case wins, enrolled cases]. Secondary
   questions cover hook, story, clips, flow, supplied-audio fit (sound only),
   effects and impact. Report every case and every tied/missing vote. A silent
   study says nothing about music choice, sync, or mixed audio.

   Private attestations and hashes bind exact files and declarations, not the
   authors' identities, licenses, honest ballots or absence of near-duplicates.
   Verify those and expert qualifications separately. The sign test is conditional
   on independent cases and the sampled genres and editors. Do not infer universal
   human superiority. No actual human comparisons are reported here.

### Is the visual critic seeing the actual framing?

From the repository root run `python -m evaluation.review_geometry_probe`.
Five one-second silent, locally constructed masters carry the same moving disk
through known positions, including a non-square-pixel master and an MP4 with
90-degree display rotation. No downloaded footage, model or user PC is needed.
The probe decodes the final master, exercises the normal review-sheet path,
and independently measures the disk outline and trajectory on each of the
four JPEG samples. It compares with the old fixed 16:9 layout using identical
frames. On Linux CPU with FFmpeg 7.1.6, the median displayed width/height of a
round subject changed from 3.154 to 1.000 on portrait and rotated masters,
and 1.783 to 1.000 on square. Ordinary and anamorphic 16:9 JPEGs did not
change by a byte. All 12 frames were decoded per master; all numerical QC
reports matched; maximum coordinate error was below 0.4% of either axis.

This corrects the reviewer's view, not the output master, rankings, or timing.
The temporal sheet reuses 96×54 grayscale QC samples, so small titles, texture
and fine details still need separate inspection. Unavailable geometry metadata
or unsupported rotation omits only the optional temporal sheet. This does not
test Qwen/Ollama, Windows GPU, subjective transition quality or blind viewer
preference; those remain independent gates.

## Related measured reference sources

A reviewed curated manifest entry may declare `source_group` (for example
`sports-event-2025-organizer`). Use the same stable lowercase slug for distinct
works from a known common event/session, or leave it absent. It accepts a
leading alphanumeric and up to 79 additional lowercase alphanumeric, period,
underscore or hyphen characters. This field is optional in the measured
`record.payload` of the checksum-validated seed, not in untrusted discovery
metadata or the model's technique response. The cohort is not a search label.

Every independently measured file remains one distinct work. Style retrieval
takes at most one representative per declared cohort; general inspiration
excludes cohorts already selected. The default `Index.retrieve(...,measured=True)`
is balanced; `diverse=False` permits measured individual review, retaining the
existing creator cap. `Index.stats()` still counts works. `Index.cohort_stats()`
reports group count, grouped/ungrouped works and potential votes. Import never
rewrites existing seed or local records. The group is descriptive provenance,
not a new measurement, score, rights grant or guarantee of true independence.

### Optional ModernGL alpha-correct compositing prototype

Run from the repository root:

    python -m evaluation.gpu_compositor_probe
    # In a disposable environment with explicitly installed optional wheels:
    python -m evaluation.gpu_compositor_probe --gl --backend egl --profile

The GL path is completely disabled unless explicitly instantiated. It uses
the [ModernGL 5.12.0](https://pypi.org/project/moderngl/5.12.0/) and
[glcontext 3.0.0](https://pypi.org/project/glcontext/3.0.0/) MIT-licensed
packages, neither a required dependency. The fixed GLSL 330 source is
local and uses the [Khronos GLSL 3.30 specification](https://registry.khronos.org/OpenGL/specs/gl/GLSLangSpec.3.30.pdf)
and [official standalone-context API](https://moderngl.readthedocs.io/en/stable/topics/context.html).
It does not accept generated shader programs or install anything. Three
bounded layers, at most 3840 × 2160 pixels per image (and maximum dimension
4096), use source-to-destination pixel-center homographies and straight
BGRA input, premultiply each texel before bilinear sampling, and composite
over an opaque BGR frame. Two RGBA8 targets ping-pong and are released with
per-pass source textures. This is the existing 8-bit encoded-color
sample space, not physically linear-light blending, HDR or color management.

**Paired results.** A constructed identical-color foreground/background
control reproduces the original perspective-card blend's zero-border
interpolation and subsequent, erroneous second multiplication by its
coverage mask. There are 315–344 fractional-coverage edge pixels per
orientation. Legacy mean absolute channel error is 30.43–31.04 out of 255
(maximum 59). A minimal CPU correction (add the already-premultiplied
warped color directly instead of multiplying by coverage again) reduces
MAE to 0.44–0.45, maximum 1. Float premultiplied OpenCV and the GLSL shader
both give exactly zero error on that invariant. The original card's white
decorative border fully conceals that edge in these small completed-card
controls; do not infer a visible final-card preference gain from the
isolated blend alone.

In a three-panel unbordered affine eye-strip control with the original
shadow treatment, 1,402 edge pixels remain. Relative to an independent
double-precision bilinear reference, legacy MAE is 20.74227/max 70;
minimal CPU correction 0.54422/max 3; float premultiplied OpenCV
0.17190/max 2; actual GLSL 0/max 0. This uses a constructed picture band,
not a real face or the identity detector. The equivalent minimal production
change would replace `warped*msk` with `warped` in the alpha-over
blend in `fx_eyestrip`, and `card*m3` with `card` in `fx_card`,
clip before uint8 conversion, keep identical geometry and review actual
rendered effects. No production renderer change is included here.

For overlapping color/mask/title-stroke controls, compare each rendered
pixel to an independently computed double-precision four-source-pixel
reference. On portrait, square and landscape the actual GLSL maximum
error is 1, with no channel error >2; OpenCV corrected maximum is 3–4
due to quantized sampling. A separate nine-frame subpixel moving disk
has target centroid and step errors of 0.00000 pixels with GLSL, versus
0.01369/0.00117 pixels with corrected OpenCV. Asymmetric channel and
position controls also verify image orientation and native dimensions.

The observed backend was **software EGL Mesa llvmpipe** (LLVM 19.1.7,
256 bits, OpenGL 4.5 core, Mesa 25.0.7, texture limit 16384) on the cloud
Linux host. Five 1080 × 1920 one-layer samples after warm-up, including
allocation and GL upload/readback, had median latency 37.20 ms legacy
OpenCV; 31.32 ms minimal CPU correction; 54.53 ms float premultiplied
OpenCV; 25.04 ms software GLSL. Times vary with CPU load; these are not
RTX 3080 Ti/WGL timings, native decoding, or complete-render speed.
First validate the actual Windows context, texture memory, upload/readback,
duration and rendered pixels on the target machine. Keep this isolated
default-off prototype until matched decoded output and actual artistic
benefit justify integrating it. No human-preference, masking-model,
real-footage, audio or GPU-capacity claim is made.

## Reproduce the text-only semantic reference review (optional)

In a fresh Python 3.12 x64 CPU virtual environment outside the editor (Linux
verified; native Windows not yet verified), install for this evaluation:

    python -m pip install --only-binary=:all: numpy==2.2.6 onnxruntime==1.20.1 tokenizers==0.21.1 faiss-cpu==1.11.0

FAISS is used only with the benchmark's `--scale` flag; it is not needed for
review. Fetch the exact upstream `onnx/model_quint8_avx2.onnx` (rename to
`minilm.onnx`) and `tokenizer.json` from the pinned
[model revision](https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2/tree/1110a243fdf4706b3f48f1d95db1a4f5529b4d41) (public model revision, pragma: allowlist secret)
into a separate local model directory. The script refuses mismatched hashes
locally; it never downloads any asset itself.

    OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 python evaluation/semantic_retrieval.py --model-dir /path/to/verified/model --scale

The calibration/query split is fixed in source, the 22-text fixture digest
is checked, and calibration must reproduce the fixed threshold and margin.
The scale experiment is seeded random *vectors only* to compare exact search;
its match rates are not semantic relevance or editing quality.

For an intentionally requested review against an already existing measured
metadata index (no auto-discovery, no files accessed except database and
model artifacts):

    python -m studio.semantic_retrieval --index /path/to/reference_index.sqlite3 --model-dir /path/to/verified/model --query "beauty product application routine"

Output is a JSON candidate with provenance or explicit abstention/unavailable,
not a new edit instruction. Inspect it before using it. It reads a closed
SQLite index without writing to it; do not send its output from a private
index to third parties. This tool is not invoked by normal planner operation.

### Preserve actual picture pixels in the color review sheet

The old color midpoint sheet painted a black 34-pixel metadata rectangle
(with an inclusive OpenCV endpoint, 35 pixel rows) directly on top of each
real picture. In a 384 × 216 landscape tile that hid roughly one sixth of
the original frame; top captions or subjects could disappear before the
vision critic even saw the edit. The color sheet also filled unused grid
slots with unlabeled black tiles. The color midpoint/temporal review is
diagnostic imagery, not the video itself.

Run `python -m tests.test_review_sheet --probe` and
`python -m unittest tests.test_review_sheet`. The control encodes three
ephemeral, intentionally silent two-second masters with white top-picture
marks and an asymmetric moving marker. It uses the same actual decoded
midpoint sampling, 384-pixel real-picture width, aspect and JPEG quality in
the previous in-picture-label layout and the corrected external-header
layout. No reference footage, audio, model or identity inference is used.
The local Linux paired results were:

| Native format | Picture pixels under metadata bar | Legacy white-mark recall | Corrected white-mark recall | Top-row MAE before → after |
| --- | ---: | ---: | ---: | ---: |
| 180×320 portrait | 8160 | 0% | 99.877% | 85.59852 → 1.43317 |
| 180×180 square | 4488 | 0% | 100% | 76.22847 → 1.28124 |
| 320×180 landscape | 2604 | 0% | 99.232% | 70.06318 → 1.22263 |

Picture rasters remain 384 × 682, 384 × 384 and 384 × 216 respectively.
The largest measured movement-marker center error was under 0.08 pixels.
Labels remain in a separate 34-pixel header; the unused image slots are
neutral gray with a marked NO FRAME header. The comparison and repair
prompts explicitly exclude diagnostic labels/grid/unused slots from
their visual judgment. The exact revised JPEG reaches the comparison
mock. This measures evidence preservation at the actual model-input
boundary, not a change in real model decisions or human preferences.

The image raster is not downsampled further: only the external label
header adds space (68 extra rows in the six-picture/two-row controls).
Sheets with fewer than five pictures no longer contain unnecessary
empty columns. Maximum is still 40 sampled pictures and five columns,
bounded to picture width 384 and height at most 768 plus header;
out-of-range decoded aspect omits this optional sheet. There is no
claim about model-side resizing, token/latency cost or whether Qwen
can recognize a particular font from the sheet. Ending/card selection
and the 40-picture limit are unchanged; long edits may have unsampled
ending information. Temporal sheet, numerical QC, ranking and master
render contents are unchanged.

### Reference typography: keep the complete text block visible

The actual TypeLayer renderer previously constrained horizontal width but
allowed reference-derived line centers to extend beyond the picture after
wrapping or adapting the same text to another aspect. This could truncate
entire words, even though the underlying video and timings were correct.

Run `python -m tests.test_typography_bounds --probe` and
`python -m unittest tests.test_typography_bounds`. The control executes the
production TypeLayer class and its exact font/animation helpers with the
built-in Pillow font, a plain constructed picture, and three independently
colored generic words. A legacy control bypasses only the new vertical fit.
The centered control has the same font size, words, reveal timing and
styling. Frames are encoded and decoded as ephemeral silent H.264 masters.
Color masks count visible glyph cores per word rather than trusting a
planned text position, artistic score or OCR result. The lower-aligned
three-line block at normalized center 0.86 loses the last word as follows:

| Native format | Font size (unchanged) | Final word peak core pixels, old → new | Minimum decoded word retention, old → new |
| --- | ---: | ---: | ---: |
| 180×320 portrait | 46 | 956 → 1410 | 67.80% → 100.00% |
| 240×240 square | 62 | 260 → 2358 | 11.03% → 100.04% |
| 320×180 landscape | 46 | 201 → 1471 | 13.65% → 99.93% |

Retention is relative to the fully visible centered reference of the
same text/font and may slightly exceed 100% due to decoded codec/color
threshold variation. The already-safe centered raw output is
byte-identical. Exact reveal timestamps, relative integer line spacings,
font size and order are unchanged for these measured controls. Actual
scaled glyph envelopes at five animation instants are in frame and
disjoint. An additional raw-output 1080×1920 control verifies safe
byte-identity and complete, disjoint upper/lower-aligned glyph bands.

The correction fits the whole block vertically using actual nonzero
glyph-ink extents, the existing maximum pop scale, and a small rounding
guard. If possible it only translates the block, not individual lines.
If it is physically too tall, font size is reduced only as required
within the existing minimum-size constraint; at the floor, excessive
line spacing may be compacted without overlap. Tiny-frame controls
verify complete disjoint ink at the floor and explicitly reject an
impossible block before any frame is produced, including repeated
preflight. Optional reference lyric styling preflights before replacing
the existing subtitle fallback; on a layout failure those selected
lyrics stay in the subtitle lane. Automatically generated optional
template name/topic typography may be omitted with a progress warning,
while explicitly requested hook/reference text fails with a clear
UserError rather than being silently clipped or removed. No new font,
music, model, protected media, or mandatory dependency is used.

This is a specific actual-output correctness improvement; it is not
evidence of chosen typography taste, general subtitle readability,
safe social-media UI overlay zones, or human preference. Horizontal
line behavior outside this vertical-fit defect remains unchanged.

### Source-to-active-picture tracking coordinates

The scene/shot trackers observe the complete source canvas, including any
black side bars. Previously, the renderer used the returned full-source
normalized x-coordinates directly in the narrower active-picture crop
(and supplied a crop-width ratio in the wrong units to the tracker).
That could hide a tracked object even though a feasible portrait crop
existed. The corrected tracker clamp ratio uses the actual uncropped
width; interpolate the same source-time path and then convert once using
the exact integer crop-left offset and active width. Full-width crops
remain identity; the camera and reveal review share the mapped centers.

Run `python -m tests.test_crop_coordinates --probe` and
`python -m unittest tests.test_crop_coordinates` in an isolated runtime.
The test constructs and encodes silent moving-target sources with asymmetric
and symmetric side bars, vertical-only bars, and no bars. Real decoded
bar analysis, subject_path, ShotReader timestamps, camera transforms,
and decoded output measure the unique bright object's area; there is
no identity-model claim. The fixed camera transform is the same in
each pair except for the source/crop coordinate correction. At 180×320
the following 44-frame controls were measured (a frame is counted as
clipped when decoded core-area retention falls below 96%):

| Control | Minimum visible core area, old → new | Clipped frames, old → new |
| --- | ---: | ---: |
| Left side bar | 58.07% → 97.49% | 44 → 0 |
| Right side bar | 56.14% → 97.40% | 44 → 0 |
| Symmetric side bars | 97.46% → 97.61% | 0 → 0 |
| .75× retimed left side bar | 58.07% → 97.46% | 44 → 0 |

No-bar and vertical-only letterbox controls are byte-identical in both
raw and decoded pictures. All corrected controls have decoded object
centroid step-change at most 2 output pixels, the same maximum measured
in those normal controls. Correct tracking can move the camera farther
than the erroneous compressed coordinate, and camera/centroid variation
was not identical to the clipped legacy output; peak corrected source
camera step-change remained under 1.5 pixels of 640 source width.
The source-time sampling error was zero on these paired traces.

Two additional controls execute the actual production render frame writer;
only the audio-master boundary and FFmpeg mux are substituted with a
video-only path, explicitly removing the second input/audio map before
launch. No audio file is created or opened. The ordinary shot tracker
retained 44 identical native source times from .20–1.63333 s and improved
minimum visible area 58.08% → 97.78%, clipped frames 44 → 0. A known-cut,
fast-moving target at .75× used the actual reusable scene tracker in both
pairs (no shot fallback), preserved all 44 identical retrieved source
times .20–1.275 s, and improved minimum area 64.97% → 99.40%, clipped
frames 16 → 0. The hold/reversal control verifies one conversion after
source-time interpolation rather than a second time transform.

These are isolated actual-pixel/source-clock controls, not evidence of
general identity recognition, multi-target or arbitrary action understanding,
real footage preference, or native GPU performance. No effect intensity,
transition timing, source order, or creative selection is changed.
