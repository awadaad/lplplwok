# auto-ai-edit

The first working slice of a local short-form video editor: turn your clips and a
soundtrack into a 9:16 MP4 with cuts on a configurable music grid. The JSON
timeline shows exactly which source frames were used and when each cut landed.
No AI model, cloud API, credentials, or downloaded media is required.

## Run on Windows

Install Python 3.10+ and FFmpeg (including `ffprobe`), and make both FFmpeg
commands available on PATH. Use footage and music you have permission to edit.

```powershell
py editor.py --clips clip1.mp4 clip2.mp4 --music track.wav --bpm 120 --beat-offset 0.25 --beats-per-cut 2 --duration 12 --output edit.mp4
```

Set `--beat-offset` to the timestamp of a known beat or drop in the track. The
grid extends forward and backward from that point. With 120 BPM and two beats
per cut, adjacent grid points are one second apart. The renderer center-crops
the footage and selects from your clips in order, rotating through them without
reusing the same source frames. If it runs out, supply longer clips or request
a shorter edit. Existing outputs are not overwritten.

Run unit tests and the generated-media render test with
`py -m unittest discover -s tests -v`. On Linux/macOS, substitute `python3` for `py`.

## What is not in this version

Tempo and the beat anchor are entered manually; clip selection is not AI-driven.
The next milestone is automatic beat/drop detection and a comparison against
this fixed-grid baseline. Creative shot ranking, effects, and Telegram delivery
are separate milestones.
