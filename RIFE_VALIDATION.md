# Optional frame interpolation: RIFE versus DIS

## Recovered checkpoint: default-off challenger, not a measured model win

This reconstruction retains the prior safety/timing design, adds a hard output
frame budget and rechecks configured digests (including timestamp-preserving
changes). The production CPU fallback is OpenCV DIS. No runtime, model, DLL,
CUDA dependency, footage or audio is bundled or fetched by the application.
The interface was exercised with offline mocks, and the same known decoded
visual holdout was rerun on the reconstructed code. **No actual RIFE model
inference, Windows Vulkan/RTX measurement, real-footage subjective gain, or
human preference has been verified.**

### Primary source and provenance

- The [Practical-RIFE author repository](https://github.com/hzwer/Practical-RIFE)
  publishes an MIT project license that also applies to the linked model
  downloads. The newer Practical-RIFE PyTorch models (4.25 was recommended
  there at the earlier check) are not interchangeable with ncnn models; the
  editor does not load Python model code or pickle checkpoints.
- The [MIT ncnn port](https://github.com/nihui/rife-ncnn-vulkan) provides
  portable binaries. The official [20221029 release](https://github.com/nihui/rife-ncnn-vulkan/releases/tag/20221029)
  contains `rife-v4.6`, not the current Practical-RIFE model. In the earlier
  official GitHub release API audit, no asset SHA256 digest was supplied; the
  Ubuntu archive was 431,302,796 bytes. A trusted source build or independently
  approved binary digest is still required. No release binary was fetched or
  executed on either the previous audit or the reconstruction.
- [Official tagged source](https://github.com/nihui/rife-ncnn-vulkan/blob/20221029/src/main.cpp#L704-L731)
  calculates directory-mode timestep scale as `input_count / output_count`,
  clamping at the final native frame. Request `k*factor` outputs, verify exact
  native anchors (every `factor`th frame), and exact terminal repeats, then
  retain `(k-1)*factor+1`. The old output count did not align native times:
  two anchors and three outputs give 2/3, not 1/2. Missing/malformed output
  is failure, never rescale the timeline.
- The reported RTX 3080 Ti (Ampere) should support Vulkan with compatible
  [NVIDIA production drivers](https://developer.nvidia.com/vulkan-driver).
  Actual device, driver, VRAM, latency and inference must be measured. Earlier
  cloud audit found a Vulkan loader only, no ICD/device, no ncnn binary, no
  PyTorch/ncnn runtime and no trusted binary digest. The upstream `-g -1`
  CPU path is an optional future test, not verified here.

The earlier audit streamed the two official release-tagged
[`rife-v4.6` data blobs](https://github.com/nihui/rife-ncnn-vulkan/tree/20221029/models/rife-v4.6)
into hashes, verified the official Git blob identities and sizes, and neither
stored nor executed the weights. Those previously verified fingerprints are
recorded here (no second model download during recovery):

| File | Bytes | SHA256 |
|---|---:|---|
| `flownet.bin` | 10614320 | `f334ed2260149ce0188a6dcf049844e8b0cdd912e01cbcfb63553157d2508958` | <!-- pragma: allowlist secret -->
| `flownet.param` | 16532 | `724569596bcd1e7b9fa50455c604777ebed99746d2ef40aa86e31b5725f1053c` | <!-- pragma: allowlist secret -->

These are data-file identities, not authentication of the release executable,
its DLLs or another bundle. Retain the applicable upstream and third-party
license notices for a vetted package.

### Optional local configuration and safe fallback

Only an explicitly supplied, owner-approved local executable selected by
`EDITOR_RIFE` can run. Empty, unset, `off`, `0`/`no` leave DIS in charge. A
missing explicit path cannot fall through to automatic cache discovery.
`EDITOR_RIFE_MODEL` selects an approved local v4.x directory; otherwise the
highest numeric adjacent `rife-v4` directory in that explicitly selected bundle
is used. Nonempty `flownet.bin` and `flownet.param` must resolve inside it.
The entire native package and any linked libraries must be trusted; never point
the option to an uploaded/unreviewed executable.

Optional `EDITOR_RIFE_SHA256`, `EDITOR_RIFE_MODEL_BIN_SHA256`, and
`EDITOR_RIFE_MODEL_PARAM_SHA256` enforce independently known digests before
execution and on subsequent asset checks. Strongly recommended for reviewed
deployment. Without digests the explicitly selected local package remains the
trust boundary, not a verified publisher identity. A changed asset or selection
fails the process-local gate; restart only after vetting the replacement.
`EDITOR_RIFE_DEVICE` is empty for upstream auto-selection, a single 0–15 GPU
index or `-1` for the upstream CPU mode. None installs a dependency or weight.

The startup control requires zero exit, contiguous exact PNG output count,
geometry and source/tail anchors, and moving-pixel omitted-middle error at least
10% better than both endpoint holds and the dissolving blend. Arbitrary changed
pictures, nonzero exit, partial frames, drifted anchors and ghosted blends fail.
For each shot, invalid continuity/source coverage, combined raw image demand
above 512 MiB, more than 2048 output frames, unexpected names/geometry/count,
changed assets or runtime failure cause DIS fallback. Temporary files are
isolated and cleaned. CPU interpolation also avoids morphing detected scene
discontinuities and reports actual nearest endpoint time. Thumbnail continuity
is conservative, not a complete detector: very fast motion/flash can fall back,
while subtle cuts may evade it. Validate real editing footage before a visual
quality claim.

### Newly rerun decoded holdout on reconstructed code

Run `python -m evaluation.interpolation --method hold` (or `blend`, `dis`,
`dis-hq`, `rife`). The RIFE test is available only with an explicitly approved
local package and the above real startup gate; without it 0/30 valid pairs and
null quality metrics are reported. This uses no audio, external footage or
network/model acquisition. Each method runs separately to attribute memory.

30 independently rendered lossless PNG-decoded 320×192 triplets (6 each of
camera pan, foreground movement, crossing occluders, rotating detail, accelerating
thin features). The decoded middle frame is withheld from both endpoints;
actual changed pixels and visible-surface changes define measured motion and
occlusion masks. The reconstructed fixture's hash matched the previous control.
Separate hard-cut control: no meaningful interpolation ground truth across cuts.

| Method | Valid pairs | Full MAE ↓ | PSNR dB ↑ | Motion MAE ↓ | Occlusion MAE ↓ | Wall s | Python peak RSS MiB |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Hold | 30/30 | 7.433 | 21.513 | 45.629 | 47.906 | 0.374 | 92.02 |
| Blend | 30/30 | 6.676 | 23.109 | 41.835 | 46.554 | 0.399 | 92.11 |
| DIS | 30/30 | 4.098 | 27.275 | 30.752 | 36.412 | 0.521 | 102.91 |
| HQ DIS | 30/30 | 4.260 | 27.245 | 31.067 | 36.659 | 0.602 | 108.91 |
| RIFE unavailable | 0/30 | — | — | — | — | 0.363 (fixture only) | 90.34 (fixture only) |

Linux CPU OpenCV 4.12.0, two OpenCV threads; per-frame mean/p95 latency DIS
3.63/4.54 ms, HQ DIS 7.48/8.17 ms at small control resolution only. Both DIS
methods used exact endpoints at the separated hard cut and no same-scene
fixture was rejected. HQ DIS did not win aggregate error or speed here; both
methods have difficult acceleration cases. Do not select defaults based solely
on this geometric test. It is not representative of faces, realistic hair,
limbs or music-synchronized edits. Real challenger test still requires an
independently approved native binary, exact model, recorded runtime and actual
CPU/RTX inference, authorized silent real footage with manually confirmed cuts,
decimated-frame actual ground truth, artifact review and performance at target
resolution. Compare complete edited results blindly against expert human edits
before claiming superiority.
