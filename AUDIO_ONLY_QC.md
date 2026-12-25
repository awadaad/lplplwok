# Avoid redundant picture decoding during rendered-audio QC

Before, the production `qc_render` loudness FFmpeg command used `-af ebur128=peak=true -f null -` without mapping a stream. The null muxer automatically selected both video and audio, so the complete master was decoded again solely to measure its audio. This runs for every candidate and rendered repair, despite existing independent full picture QC.

The correction maps the exact first audio stream (`-map 0:a:0 -vn -sn -dn`) for loudness, true peak and dropout checks, matching independent competition's existing audio decoder and preview's selected stream. No image, candidate count, repair limit, quality threshold, audio filter/format, story clock or selection behavior changed. Picture QC still independently decodes the rendered output. The renderer produces one audio stream; an absent audio stream remains missing (not proof of intentional silence) and the existing multi-stream clock verification still rejects an ambiguous preview master. The separate pre-render audio-only mastering peak check is unchanged.

## Actual paired silent control

FFmpeg7.1.6 cloud CPU, same 1920×1080/60fps 8s H.264 authored test-pattern master and AAC stereo intentional silence. Three alternating old/new command runs each, non-production `-benchmark -progress pipe:1` for telemetry, same ebur128 filter:

| | Old implicit map | Explicit audio-only |
|---|---:|---:|
| Mapped streams | H.264 video + AAC audio | AAC first audio only |
| Decoded video output frames per run | 480 | 0 |
| Integrated LUFS | -70.0 each | -70.0 each |
| True peak | -inf each | -inf each |
| Wall times (s) | .3316 / .3158 / .3079 | .0774 / .0733 / .1038 |
| Median | .3158 | .0774 |

Measured loudness-pass wall time fell 75.5% (4.08× throughput for this specific short fixture); this is not a GPU, Windows, whole-edit or network-speed claim. No candidate or independent picture measurement was skipped. No non-silent audio was generated or obtained.

`tests/test_audio_only_qc.py` runs actual complete QC before/after on the same small encoded silent master; full QC dictionaries and parsed true peak match. Tests also cover a genuine no-audio master and a multi-audio-stream silent master; no assumed silence/clock proof. Three targeted methods passed. Source contains no music, model or external media download.
