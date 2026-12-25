# Installing and switching EditorAI builds

## 10.0 Windows startup and status window

Stop the old bot first with /stopbot in Telegram. Extract the entire new ZIP to a trusted local folder once. Engine updates leave the launcher in place, so the status window needs this launcher. If already paired, open the new start_editor_bot.bat and approve UAC with the same account. First-time users run setup_editor_bot.bat once. The window you opened stays visible as a read-only status window. It shows startup stages, the active version, Telegram reachability and launcher messages, with live progress in the title bar. The bot runs in a separate hidden process. Clicking, selecting text, Pause, Ctrl+C or closing the window only affect the window, never the bot or an edit. Close it at any time. Double-click start_editor_bot.bat again to reopen it. No administrator prompt appears while the bot runs. Background startup failures still appear in a Windows dialog. The editor and its tools inherit administrator rights.

Use /diagnostics for the launcher version, model issue and last failure. Use /status for progress and /cancel for the current edit. The private owner can send /stopbot to finish active and queued work and exit. Start the batch file again to restart. Sleep and shutdown still interrupt work.

If the local model cannot be verified, the editor warns the owner and continues with audio, motion and technical evaluation. It skips Qwen reasoning and visual review. An already installed compatible model is selected without automatic Ollama installation or model downloads; an explicit local tag and an explicit digest pin are not silently replaced. If the NVIDIA memory query is unavailable, an already installed Qwen3-VL 8B can be considered instead of automatically downloading a smaller model. Install or repair the approved local model explicitly, then send /ai on and retry. Never clear a model pin without checking the replacement's provenance. `/diagnostics` reports local service reachability, selected tag, verified file digest prefix and last actual parseable/failed text and visual response evidence without loading a model or starting an edit. Verified bytes and parseable responses are not proof of creative quality; that still needs separate measured and blind comparisons.

## One-time Windows setup

1. Close old launchers and wait for edits to finish. Extract 9.32 into a fresh user-writable folder and keep it. An older launcher cannot update itself to this supervisor. Keep your original EDITOR_DATA setting, Windows account and version store. The existing active version, previous version, installed builds and any earlier local pin carry over. Use /latest with a fresh code in Telegram to release a pin.
2. Install Python 3.12 with the Windows py launcher, Git for Windows, GitHub CLI and FFmpeg including ffprobe. Use Ollama and Deno for AI and discovery. Keep your existing GitHub sign-in. For first access run `gh auth login --hostname github.com --web --git-protocol https` with access to the configured repository.
3. If 9.29 setup already succeeded with this account and data path, skip steps 3 and 4. Otherwise, in Command Prompt in the extracted folder run `start_editor_bot.bat setup`. Use a replacement bot token from BotFather if the original was ever exposed. Enter it at the hidden prompt. Setup verifies the bot and stores the token protected by Windows DPAPI for this Windows user. It can also import an existing process token. Never put secrets in a batch file. Non-Windows test hosts require TELEGRAM_BOT_TOKEN supplied by a trusted environment on every run.
4. Setup keeps an existing paired private owner. For an unpaired installation it prints a five-minute /start command. Send that command privately to your bot. Protect that code. Run setup again only for configuration changes such as token rotation. Never share telegram.json or the editor configuration.

The repository is now named awadaad/lplplwok and is public. Launchers extracted
before this change still check the old name and private visibility. They cannot
discover future updates through the renamed repository until replaced by a
validated launcher that contains the updated repository checks.

### Existing Windows tool installation with a stale PATH

A stale Windows terminal PATH need not force another installation: the launcher uses the normal configured FFmpeg/ffprobe when present. If either is missing, it can reuse the exact reviewed Gyan FFmpeg 9.1 full-build WinGet install in `%LOCALAPPDATA%\Microsoft\WinGet\Packages\Gyan.FFmpeg_Microsoft.Winget.Source_8wekyb3d8bbwe\ffmpeg-9.1-full_build\bin`.

Both executables must be regular files under the expected non-reparse directories and match the jointly observed local executable SHA-256 fingerprints before either version probe runs. Both 9.1 full-build version banners and same-file resolution are then required. The [official WinGet package manifest](https://github.com/microsoft/winget-pkgs/blob/master/manifests/g/Gyan/FFmpeg/9.1/Gyan.FFmpeg.installer.yaml) documents the nested x64 paths and the archive checksum; it does not independently authenticate the two extracted binary hashes.

No archive or installer is downloaded by this rescue. It only prepends the verified directory to the current process PATH, inherited by runtime health checks and the worker; no registry, system PATH or version selection changes. The prerequisite checker shares the fallback, so the reviewed installed pair is not unnecessarily reinstalled. Other approved FFmpeg versions continue to work on their normal PATH; the rescue does not search arbitrary caches, trust changed bytes or guess another version. A missing/unrecognized pair reports a clear startup failure before larger editor dependency downloads.

The Windows batch launcher also checks the existing per-user Python312 interpreter directly if neither the py launcher nor PATH Python supplies 64-bit 3.12. Ollama's existing installed-location handling is unchanged. This fix requires extracting the updated verified launcher once; ordinary subsequent engine updates remain automatic.

## Ordinary launch

The managed version 10.0-dev identifies engine 10.0.0-dev with unchanged
bootstrap protocol 3 and data schema 1. Follow latest automatically only after
the new exact managed build is verified and published. Existing pinned
versions stay pinned until an explicit Telegram version command. The legacy
9.40 release reference is immutable; the earlier extracted pre-rename
launcher does not discover the current repository. One verified full 10.0
launcher ZIP refresh provides the current repository identity and new stable
supervisor fixes; subsequent engine updates remain automatic.

Double-click start_editor_bot.bat. Approve UAC if prompted. With no pin, the supervisor checks the latest compatible verified release and starts the editor. It tries up to five newer candidates. A pinned restart uses the installed copy. GitHub outages and failed upgrades leave the verified saved selection available. A first installation needs network access. Telegram requires connectivity for messaging. A second launcher or setup is blocked while the first runs. Stop old copies on other computers and disable conflicting webhooks separately.

Local commands are limited to setup, run and the read-only status and doctor diagnostics. Run diagnostics with the bot closed. The separate editing CLI still handles local media. Only this launcher manages bot sessions.

Mode-only owner changes (`/pin` to the current installed version, or
`/latest` when already at the newest available version) now check a live
private worker response before committing the new mode. A busy reply is
valid and does not drain, interrupt or restart the existing editor. If
the previous child exited, the launcher reaps it and restores only the
already-saved verified selection when possible; the requested mode change
remains uncommitted and is reported as failed, not activated. Reopening
can retry normally. The check proves the worker answered at that boundary,
not that it cannot fail subsequently. This stable launcher change requires
extracting the verified launcher once; ordinary new engine releases still
update automatically.

## Reading startup progress

The development supervisor now claims its existing single-user launcher lock
before publishing the shared status file and keeps that lock through the final
status snapshot. A concurrent elevated launch that loses the lock does not
publish a false failure, create a second editing worker or replace the active
supervisor's progress with its own error. The read-only viewer no longer
removes an existing status file; on a new launch it ignores snapshots started
before that launch attempt, even if a just-stopped prior process left a fresh
file. A genuine failure by the actual lock owner still shows its stage and
error dialog. Reopen the status window to follow the active supervisor. This is
a stable launcher change, requiring the verified full launcher ZIP once; normal
engine release updates and Telegram-only version controls are unchanged.

Telegram reports the background launch and active version. A startup error dialog shows recent steps. A clean installation has seven stages. A cached launch skips unnecessary stages.

| Stage | Work |
|---|---|
| 1/7 | Check the configured GitHub repository unless pinned |
| 2/7 | Fetch exact commit contents |
| 3/7 | Verify checksums and compatibility |
| 4/7 | Create Python environments |
| 5/7 | Download and install CUDA, editor and speech packages separately |
| 6/7 | Check packages, providers, FFmpeg and editor startup |
| 7/7 | Wait for queued edits if switching, then start the verified worker |

Console diagnostics remain available through the status and doctor commands while the bot is stopped. Each package command has a one-hour timeout. A failure identifies the stage. A verified local fallback keeps the previous selection available. A worker drain waits for existing edits without a forced deadline.

In the development launcher, the new worker has three minutes to load its native runtime and reach the private startup checkpoint. If it fails there, the supervisor ends and reaps that unaccepted process. On an automatic startup, the next eligible verified candidate (up to five newer releases in total) is tried rather than abandoning all newer builds after the first real cold-start failure. If none start, the saved active build is still checked and started when possible; a first install with no usable build reports failure. A cold-failed candidate is never recorded as active or previous. Its byte-verified, health-checked package can remain in the installed cache after a later build starts, avoiding another large download; it must be verified, health-checked and started normally on any later attempt. A pinned startup never silently changes versions. Telegram pin/latest/rollback confirmation and safe queue drain remain unchanged. This retry is only for a conclusively reaped **pre-recovery** worker. Once a child has accepted start, restored jobs may be running: no automatic cold retry, forced kill or deadline is applied to journal recovery, active edits, queued work or delivery. Failed post-start source verification remains fail-closed. It is not a timeout for downloads or a fix for a hung render. This is a stable `updater.py` launcher change: extract the updated verified launcher once after `/stopbot`; normal future GitHub engine versions and Telegram version controls remain automatic. Existing extracted launchers do not acquire the new retry merely by installing an engine.

### Telegram-only recovery for an unavailable saved pin

If a previously pinned release cannot start, the managed launcher can keep
only owner version controls available after verifying the exact distinct
previous local build and its disposable health checks, the saved editor
owner pairing and the authenticated Telegram bot identity. No editing worker
is active, no previous version is started automatically and the saved pin
remains unchanged. The status window explicitly shows recovery controls only.
Send `/versions` in the paired private chat to request a fresh code, then
confirm an exact `/rollback`, `/pin` or `/latest` action. A failed selection
leaves recovery controls available; only a verified started editor reports
activation. A working saved selection may be restored normally.

Existing durable queued/running jobs remain saved for the selected editor to
recover; the supervisor does not attempt to edit or modify them while no
worker exists. New edit requests, media (including version-like captions), callbacks and
ordinary job controls are **not admitted** while in recovery-only mode. The owner receives an
explicit private message to resend the request and its attachments after
activation. The supervisor advances that owner update only after a matching,
positive Telegram notification response; without confirmation it retains the
update offset and retries instead of skipping later messages. No raw-update
replay buffer is created. `/stopbot` stops recovery controls with saved jobs
unchanged. If the previous build cannot be verified, its health check fails,
the owner pairing differs, the data schema is incompatible or Telegram cannot
authenticate the bot, startup fails explicitly instead of offering unsafe
controls. A fixed local pilot cannot enter managed release recovery. No
terminal version menu is introduced. This is a stable launcher change; use
the updated verified launcher once, then normal automatic engine updates
continue.

## Local speech model admission (development)

Speech processing uses already installed complete models only. Set
`EDITOR_GPU_MODEL` or `EDITOR_CPU_MODEL` to an explicitly provisioned local
CTranslate2 model directory or a name already present in the existing model
cache. The normal worker does not download the model or a replacement
tokenizer. GPU failure can fall back to an existing CPU model. If neither
works, the editor reports that speech timing was unverified, including in
the finished preview. A requested talk edit with insufficient recognized
speech due to recognition failure stops with an explanation instead of
silently rendering a different montage. Restart after explicitly restoring
or provisioning complete reviewed local files. Model presence is not a
verified model-license/digest or transcription-quality claim. Other optional
legacy vision-library downloads are separately documented in MODEL_REGISTRY.

## Optional local vision features (development)

Existing CLIP/SigLIP model and processor snapshots are selected from local
files only, not refreshed on the network during an edit. A custom SigLIP
may be explicitly provisioned as a complete local directory and selected
with `EDITOR_SIGLIP`. CLIP's aesthetic head must also be pre-provisioned
from an independently reviewed asset. The existing verified asset registry
helper remains available for explicit setup; no CLIP/SigLIP or aesthetic
head downloads are initiated by the render path. Missing/incomplete files
skip the optional feature scoring rather than silently substitute a model.
`/diagnostics` reports observed process readiness and feature-batch status
without exposing local paths or claiming creative quality. Restart after
approved provisioning. This does not make every other optional legacy vision
library cache-only.

Optional RTMLib gesture ranking also never selects remote defaults during an
edit. If separately installed, it requires explicit reviewed extracted-ONNX
pins for the balanced detector/pose pair (`pose_yolox_m`, `pose_rtmpose_m`
in `EDITOR_ASSETS`; see [MODEL_REGISTRY.md](MODEL_REGISTRY.md)). No model
weights, approval records or further packages are included with the update.
Keep the exact pre-provisioned files in the editor or standard RTMLib cache;
missing, unapproved or altered models skip gesture scoring without downloading.
Do not confuse archive SHA-256 with graph SHA-256. A frame with no person
detection is no longer treated as one whole-image pose. Diagnostics state
what was actually loaded or observed, not a quality guarantee.


## Verified remote footage delivery (development)

Automatic subject footage requests use video-only formats. Each attempt writes
its own temporary staging directory and completed downloader receipts. A clip
is admitted only when its receipt names the requested source and time range,
points to its own newly completed staged MP4, and local checks establish a
readable video stream, no audio stream, a plausible section duration and
first/tail decoded frames. The accepted bytes are SHA-256 hashed before and
after their decode checks, with stable file signatures, then rechecked after
the same-filesystem move. A changed artifact is not admitted. The committed
SHA-256 and actual decoded duration travel with the source metadata so later
coverage checks can reject changed material without guessing. Requested ranges
are not a guarantee of exact first-frame source timestamps, full-frame integrity, subject identity or artistic
quality. Public availability and source-reported license metadata are not reuse
permission; the source license claim is recorded as unverified. Only use media
you have rights to use.

A genuine Windows 2025/Python 3.12.10 run exposed a cross-API timestamp
mismatch: the unchanged local silent staged file had exactly matching volume,
file ID, size and modification time in both path and open-handle stat calls
(and independently verified native FileIdInfo), but path `st_ctime_ns` was
creation time while handle `st_ctime_ns` was change time. The previous all-five
cross-view comparison rejected the file before actual decoding, even though its
receipt, FFprobe, first/tail decode and duration (8.0 seconds) all passed.
See exact-source diagnostic run 51774500322/job 160059425528 following the
failed broader Windows run 51771946694/job 160051159641. The corrected Windows
proof requires positive and exactly matching file identity, size and mtime
across both views, and independent stability of **all five** fields of each view
through hashing and decode, including each view's own ctime. Before a local cut
or promotion the verified open-handle signature is checked again; after a
same-filesystem rename both full signatures remain independently stable during
re-hashing, and identity, size, mtime and digest must match the admitted file.
Rename alone may change either ctime view. Linux/non-Windows retains strict
five-field cross-view matching. The fix does not bypass receipt, video-only,
actual decode, digest, path identity or changed-byte checks.

Verified moments survive a partial or timed-out group; only missing moments are
retried once, without alternate-client or credential workarounds. The stage shows
verified counts, not a guessed download percentage. Authentication, private
content, rate limits and anti-automation checks do not trigger retries; a
service-wide block stops further requests. If no sections succeed and the
source is short enough, one bounded temporary video-only full-source fallback
can cut the requested moments locally. Partial success does not trigger a full
source download just to add more clips. The downloader does not reuse stale
files left by interrupted attempts or overwrite prior accepted clips. Internal
request retries and each group (up to 300 seconds) or whole fallback (up to
360 seconds) are bounded; cancellation prevents subsequent attempts, but a
current remote subprocess can still need to reach a safe exit or timeout. This
is not an instant downloader process-tree cancellation guarantee. An adaptive acquisition caller can pass its existing monotonic soft deadline to the downloader. No later source, retry, or full fallback starts a new remote request after that deadline (including when local downloader setup consumed the remaining time). A running request keeps its own timeout; completed receipts can still undergo bounded local verification and be retained. This is a soft no-new-remote-work ceiling, not a hard kill or an exact finish time.
The combined adaptive-gather regression holds a mocked monotonic clock past
the ceiling during the first transport, delivers one actual silent local clip
and verifies its exact receipt and digest. Before correction, eight transport
attempts ran (seven after the ceiling); the corrected path makes one attempt,
retains that completed clip, and reports incomplete verified coverage and the
time ceiling. The clock/provider/transport are mocked; this does not establish
a real provider latency guarantee.
The private Bot now shares this per-subject deadline with optional symbolic
B-roll discovery and section attempts. If the primary acquisition budget is
spent, B-roll cannot restart it. When a B-roll request was already in flight,
its completed verified receipt remains usable. A mocked elapsed-clock Bot
handoff with one actual 8-second silent clip previously made three extra
B-roll queries after the ceiling and lost the final coverage reason when
rendering advanced; the corrected run makes zero such queries and retains that
reason in the actual active job's `/status` and heartbeat. The existing
successful-preview feedback message also retains the latest completed subject
acquisition summary without displacing creative-review details in the limited
preview caption or requiring an extra Telegram request. This is transient
reporting for the exact active job, not proof of final editorial quality or a
durable historical receipt; another job cannot inherit it. In-flight provider
work still needs to finish or time out, and earlier discovery/reference/preview
substeps have their own bounds rather than an exact wall-clock guarantee.
 A separate
strictly local silent fixture on 127.0.0.1 with installed yt-dlp 2026.12.12 and
FFmpeg 7.1.6 produced both requested 2–6s and 7–11s after-move receipts; both
actual video-only clips decoded to 4.133333s, within the documented section
completion tolerance. This tests the real transport syntax and local admission,
not external provider availability, source rights or creative quality.

Explicit video links and symbolic B-roll use the same staged byte-bound
verification. A link is restricted to one completed result, binds its original
requested URL (and known individual platform video ID), ignores stale files and
arbitrary downloader-reported paths, and retains max-one/no-playlist and
video-only options on a rebuilt retry command even when local JS runtime
capability changes. A playlist-only URL, embedded credentials and extra
arbitrary downloader options are not accepted. The explicit whole-link attempt
is limited to 900 seconds, with at most one retry; a format-unavailable result
is not repeatedly retried without a changed installed runtime. No access
restriction is bypassed. B-roll uses its original category/query choices (no
symbolic B-roll for cars), takes the first unused ranked result and makes at
most one missing-section retry, never a full-video fallback. Both expose actual
video-only SHA-256 metadata, not a rights clearance or creative-quality claim.

## Actual render encoder capability (development)

Before a normal render, test the current output size and frame rate with the
actual master encoder flags, format conversion and H.264 MP4 container.
An eight-frame video-only sample must encode and decode at the requested
size, rate, format and explicitly requested profile. The legacy 1080x1920
30-fps codec-only probe did not establish support for all production options
(e.g. NVENC p6, 60 fps, or landscape). Prefer verified NVENC, AMF, QSV, then
verified libx264 at unchanged quality settings; if all fail, stop before
rendering instead of claiming an unverified CPU fallback. Automatic decisions
are cached for their exact tested output profile and rechecked when it changes.
Explicit CPU evaluation overrides remain separate and reports identify them as
forced, not as evidence of absent GPU capacity. The probe creates only a small
silent disposable video and removes it. It does not establish sustained
throughput, performance under load, later driver availability, or native GPU
behavior on this machine; later actual render errors still surface normally.

## Windows version compatibility

Use the extracted 9.30 launcher for protocol 3. Older launchers cannot provision the new speech runtime and will skip this build. A fresh Windows install of 9.26 through 9.29 requires a missing onnxruntime-gpu 1.20.1 wheel. The launcher checks historical manifests intact and refuses those fresh installs before downloading CUDA packages. Already installed verified versions may still be selected if they pass health checks. Select 9.32-dev for the repaired Windows package plan. If an older working version is pinned, use /latest with a fresh code to move forward.

The editor environment uses onnxruntime-gpu 1.20.2 and opencv-contrib-python. Whisper runs in its own interpreter with CPU ONNX for voice detection. CTranslate2 can still use the GPU for transcription. Health checks run pip check in both environments, voice detection on silence, a small ONNX calculation on CPU and, when PyTorch sees CUDA, a Torch GPU operation and an ONNX calculation with CPU fallback disabled. A CPU-only warning means CUDA execution was not verified. Install the Microsoft Visual C++ x64 runtime and a compatible NVIDIA driver if required. Check dependencies again using start_editor_bot.bat doctor with the bot closed.

## Owner commands in a private Telegram chat

Send `/versions` or `/version` to see the running build, mode, previous activation, installed versions and candidates. The response includes a single-use code and command templates. Substitute the current code for CODE below. Request a fresh code after every change or after five minutes.

| Command | Effect |
|---|---|
| `/pin 9.28-dev CODE` | Select that exact version after verification and keep it across launches. Substitute another listed version as needed. |
| `/rollback CODE` | Check and pin the previous local installation. |
| `/latest CODE` | Follow the latest compatible build now and on later launches. |

The development supervisor also accepts a command addressed to its verified Telegram username (for example `/versions@YourBot`), uppercase command names and ordinary whitespace. It checks the bot's real identity before accepting addressed controls; if identity verification is unavailable, the plain command in your paired private chat still works. If the version-state lookup fails, it revokes old codes and reports the error without stopping ongoing edits. For long version catalogs the reply shows the latest 30 candidates and always keeps the confirmation commands visible; an exact older published version can still be requested. These supervisor fixes require the new extracted launcher.

Only direct text from the paired private owner can request these changes. Edit permissions do not grant version access. The supervisor handles the same commands with older engines, including previously installed healthy 9.27 and 9.28 versions. It accepts no custom sources, file-based updates or callback buttons for releases. Wait for the verified activation message. The development launcher can pause message processing while downloading and checking a candidate; Telegram buffers new messages at those stages. Once the candidate is prepared, the supervisor keeps polling through the queue drain. /status and /cancel continue to reach the current worker; /jobs and job-ID cancellation also work on editors that implement those commands. New edit requests are accepted by the current worker and may delay switching. Version and stop requests received during a pending switch receive an explanation; retry them after the switch reports its result. The old worker only closes when its one consumer finishes work and the album queue is clear. If pending work cannot be inspected, the switch fails without committing the candidate. A candidate checked before a long drain is rechecked against its original selected commit and manifest fingerprint after the idle acknowledgement, before closing the current worker. It is checked again after the old process closes, immediately before starting the new one. A changed candidate (even one with a newly self-consistent checksum list) is not launched. If found before close, the existing worker remains active; if found during close, the supervisor attempts the already verified saved selection. The original post-start source verification remains in place. These checks reduce the pre-launch race; they are not a sandbox against someone who can modify the launcher or its local installation concurrently. Keep the installation private and unchanged while the editor runs. The stable supervisor and pilot launcher must be refreshed once to acquire this check; ordinary verified engine switching stays automatic. A stalled edit can still delay switching indefinitely; no edit is killed to force an upgrade. Commands can still wait for a slow synchronous handler or network availability. This does not make the download phase or /stopbot drain interactive. The bridge and launcher must be replaced together to obtain this development behavior. Process restart and shutdown commands are disabled in managed sessions.

## Local person-mask model admission (development)

Normal source analysis and rendering load MediaPipe Tasks and its
PP-HumanSeg fallback only from existing verified local files, or use an
older installed MediaPipe bundled resource. There is no automatic fetch of
the floating `latest` task model or the fallback weights. Provision the
reviewed cache files explicitly: `selfie_segmenter.tflite` and/or
`pphumanseg.onnx`. Default pins and exact provenance are in MODEL_REGISTRY.
An explicit administrator `EDITOR_ASSETS` entry with a reviewed SHA-256
and approved license can pin a different compatible local model; a bad
pin fails closed. If no verified mask backend loads, mask-dependent work
abstains rather than inventing a foreground, while ordinary HOG/technical
analysis can continue. `/diagnostics` distinguishes missing or failed masks
from a loaded local backend. Loading is not a guarantee of correct subject
boundaries. Restart after approved provisioning. Other existing approved
asset setup functions remain available.

## Storage and recovery

The stable launcher stays in the extracted folder. Each commit has separate app and runtime directories under %LOCALAPPDATA%\EditorAI-versions. The launcher holds a single-user lock during setup and bot operation. It atomically replaces selection.json after verification. After interruption, close previous installers and retry from this launcher. Once the incoming package passes verification, the launcher checks its exact commit directory against all saved installations. It moves only an unregistered directory to a unique unfinished-*/<commit> folder in the version store. It never uses the old runtime for installation. Only a fresh health-checked copy becomes active. If Windows blocks the move, close processes using that directory, check write access and retry. A failed cleanup may leave files for the next retry. A failed switch preserves the saved selection. Use the Telegram rollback command for a verified previous copy.

Keep enough space for both the preserved and new runtime. No automatic backup pruning occurs. Do not delete selection.json, rename managed installations or run anything in preserved directories. If the selection file is damaged, restore a trusted backup of that file and its matching versions before retrying.

## Setup failures

- A list of remote versions confirms the release lookup worked. Only sign in again if the lookup reports a sign-in issue. For other access errors check gh auth status locally, account access to this private repository and Git for Windows.
- Python environment creation needs Python 3.12 with venv and write access. For PyTorch CUDA installation verify 64-bit Python, space on the installation and temporary drives and access to download.pytorch.org. For editor or speech dependency installation check PyPI connectivity and available wheels. Each package stage can take up to an hour.
- For dependency consistency failures retry a fresh install and report repeated conflicts. For startup failures check ffmpeg -version and ffprobe -version in a new terminal. For a failed editor self-test keep the previous working build and report the version and stage. Doctor checks an already selected build.
- Share only the launcher stage, version and exit code. Keep tokens, authentication output, raw package logs and personal paths private.

Data stays under %LOCALAPPDATA%\EditorAI or your original absolute EDITOR_DATA. Use the same path for all launches. Switching code does not restore data or migrate schemas. The launcher accepts schema 1 and assumes unmarked legacy data is schema 1. A conflicting editor-schema.txt blocks startup. Use separate Windows profiles for independent users.

## Trust boundary

Updates trust private repository maintainers, GitHub authentication, local tools and package indexes. The launcher fixes the repository identity, resolves builds/*-dev to a commit and reads regular Git blobs by ID. It checks paths, full SHA256SUMS coverage, engine and declared compatibility, remembers installed commit IDs and checks cached source on launch. Only the exact original 9.26-dev snapshot is accepted without compatibility.json. A changed installed ref cannot replace its saved copy. Runtime packages and local state are outside the source manifest. Checksums do not authenticate authors. No publisher signature or sandbox is provided. Keep repository write access restricted. A future incompatible bootstrap requires a separate reviewed launcher download.

## 9.32 Windows speech repair

The Windows CTranslate2 4.6.0 import uses pkg_resources. In an isolated test of that import block from the Windows wheel, setuptools 84.2.1 failed and 80.9.0 passed. Pin 80.9.0 in the speech environment. Keep real voice detection mandatory and identify import and inference failures separately. Windows native execution remains unverified. If already paired, launch the extracted 9.32 start_editor_bot.bat directly. Earlier unpinned speech environments may still fail.

## 9.38 Ollama manifest compatibility

Follow Ollama's active manifests-v2/ollama.com path before legacy names. A compatibility anchor can differ from the API digest. Keep existing pins, check the selected manifest and verify local child manifests and layer contents. Test fixtures cover different legacy and active bytes, a corrupt layer, and missing or modified referenced manifests. Native Qwen inference remains unverified. A 9.37 launcher can update the engine without replacement. Check /versions and /diagnostics after a new edit.

## 9.40 status window

Replace an older extracted launcher once. Send /stopbot in your private Telegram chat and wait until it reports that EditorAI stopped. Download the ZIP of builds/9.40-dev, extract it into a new folder and double-click its start_editor_bot.bat. Configuration, pairing, pins and installed versions carry over. A /latest or /pin change in Telegram switches the engine only. It never replaces the launcher or adds the window. A launcher before 9.40 that is still running in the background cannot publish status. The new window explains this and asks you to stop it first.

## Development pilot command routing

Use /help directly rather than rely on an older Telegram command menu (the
managed worker does not register that menu). Send one editing brief, or use
/person, /edit or /make. A rating must begin with a distinct 1–5 token; 2Pac
is a subject, not a rating. Upload captions `ref` and `template NAME`
explicitly teach references; ordinary style captions request an edit.
/length accepts 5–180 whole seconds. Unsupported document types are rejected.
Previous uploaded recordings remain available if a replacement fails; a
successful replacement saves a new verified audio-file preference without
deleting a recording that an active job may still be using. Older uploads
remain local; a safe quota/cleanup policy is still needed.

The Another version button is bound to the latest output and its saved
sources, rather than silently remaking an unrelated edit from older buttons.
If the button's sources can no longer be verified, resend them; /again
always refers to the latest saved edit. HQ file transfer and deletion buttons
also check the originating chat. This does not add replay history or durable album ingestion by itself. A legacy engine never interprets /cancel ID as a cancellation of its active edit: the managed development bridge rejects job-ID cancellation unless the selected engine explicitly declares support. Plain /cancel remains available for the current edit.


## Development private job controls

The Telegram update offset for a plain video, person brief, remake or study
request advances only after its durable job admission succeeds (or the same
accepted update is recognized). If local queue storage fails, the worker stops the poll/handoff
without advancing its Telegram update offset, even if its warning cannot be
sent. Repair disk space or permissions and reopen the editor. An update still
retained by Telegram can then be delivered again; the existing accepted-event
ledger prevents duplicate durable jobs after an uncertain commit. An already
accepted update is not an unlimited Telegram recovery archive.

During a queued edit's in-flight local AI request, `/status` and its normal
progress heartbeat report the observed request type, attempt number and
actual elapsed waiting time. There is no model completion percentage: the
service is not providing that evidence. No prompt, image, model response or
internal thinking is included in these counters. `/cancel` still stops at a
safe boundary. If the owner cancels during a blocking local request, the
current request must return or time out, then its result is discarded and
no model retry is launched for that cancelled job. This does not terminate
the shared Ollama process or cancel another caller's work.

Send /jobs in the paired owner's private Telegram chat to see your durable
queued and active jobs, and /jobs 2 (or another page number) for longer queues.
Copy the complete 32-character ID into /cancel JOB_ID. A cancelled waiting
job is removed from the persistent queue; the worker skips its old in-memory
entry, and replay or restart cannot re-enqueue the same accepted Telegram
event. Other jobs and other recipients are untouched. /status reports the
durable waiting count, not the physical queue's stale cancelled entries.

Plain /cancel requests cancellation of your current job only. Both forms
cooperatively stop running work at its next safe progress checkpoint; they
do not force-kill unrelated subprocesses. A native operation or network call
can delay cancellation. Once finalizing output or delivery starts, the
request is refused rather than falsely reporting an interrupted upload.
Previously completed renders and learned evidence stay available. Cancellation
of a running job removes its durable restart entry before setting its stop
flag. A failed storage transaction is not reported as a successful cancellation.

Only direct text from the paired private owner may use these controls; neither
forwarded messages nor media captions may cancel work. Use the plain command,
without an @bot suffix, in that private chat. A different chat's job ID reveals
no details and is not cancellable here. Job-ID cancellation requires a capable
editor and its matching development supervisor: an older legacy engine may
otherwise ignore the ID argument to /cancel. Do not use /cancel JOB_ID with a
legacy launcher that has not acquired the compatibility guard.

### Interrupting the current job's native media subprocesses

After a running cancellation is durably recorded, the worker's exact
configured FFmpeg/ffprobe child handles can be signaled to unblock native
reads or encode waits, rather than waiting for the ordinary process timeout.
Only handles created in that active job's worker thread are admitted: no
global kill, process-tree/PID-wide command, alternate executable, shell,
background process, Ollama service or other model is targeted. Queued-job
cancellation still does not signal the current worker. A process created
while cancellation is committing is checked again at registration; the
worker verifies canceled owned children are reaped before advancing to
other jobs, and fails closed with the waiting journal preserved if exit
cannot be verified. Cancelled reads do not masquerade as EOF/held frames
and a native failure after accepted cancellation is reported as cancellation.
A cancelled learning album does not continue to its next member. Existing
local AI request wait/cancel behavior remains cooperative; external child
trees, arbitrary long model calls and other work are not forcibly stopped.
Tests use harmless sleeping native substitutes and local SQLite; no live
Telegram, user process or native GPU inference is exercised.

## Development pilot album recovery

When recovering a durable job after interruption, the saved SQLite job payload
is authoritative. The running-stage crash marker is diagnostic only for an
existing job ID; it cannot overwrite a more recent committed album member or
source checkpoint. A committed member will not be replayed because the marker
was written before its completion. Work not yet durably committed may still
be retried. Finished or cancelled jobs are not recovered from stale markers;
legacy markers without a durable ID retain their one-time recovery path.

Video-album members are stored in the private SQLite journal with their
Telegram update IDs before the worker acknowledges delivery. A restart can
continue assembling an incomplete album from buffered messages. Members are
ordered by update ID; an ordinary album uses its last nonempty caption.
A complete ten-video batch or a quiet 2.5-second collection becomes one
queued job atomically. Buffer pressure promotes older collections instead of
evicting them. A late part may be queued separately, with an explicit warning
for recently promoted albums. The open-group target is 128 (pressure is
checked after each admission); jobs and the existing accepted-update ledger
remain durable rather than evicted to meet that bound.

An explicit reference or template caption applies to the whole video album,
including earlier uncaptioned members. Those learning jobs run sequentially
with the ordinary queue; cancel between members. Conflicting learning
directives or invalid song times stop the whole collection with a request to
resubmit. A crash during a reference's learning side effects can repeat that
reference; upload admission and job promotion, not every learning side effect,
are deduplicated. Single-video learning behavior is unchanged.
Photo/audio albums are not video-edit assemblies. A forced shutdown by the
managed launcher drains pending video collections before switching versions;
recover a crash using the updated engine before manually rolling back to a
legacy engine that does not understand buffered albums.

If the album journal cannot commit, the worker stops without advancing the
affected Telegram offset. Restart the launcher after fixing disk space or
permissions; do not resend unconfirmed album parts unnecessarily. Startup
age cleanup now uses the journal-aware job-directory pruner, retaining aged
queued/running source files and checkpoint directories. This is simulated
transport and local process-termination evidence, not a live Telegram or
native-Windows validation.

## Durable render handoff cleanup order

A durable editing job retains its private acquisition, rendered and handoff
checkpoints until the worker's SQLite completion transaction actually commits.
Previously the render function deleted that workspace on return, creating a
window where a crash before journal completion left a pending job but no
verified resume evidence, even after an acknowledged preview. A restart of
the same validated engine can now reuse its verified completed render and
existing acknowledgement/handoff without reacquiring footage or sending a
second preview. Only after the journal removal commits does the worker delete
its temporary job workspace; interrupted cleanup remains eligible for normal
startup pruning. Original user footage, HQ outputs and independent outbox
records are unchanged. Non-journal local replays keep their normal cleanup.
The regression uses a real SQLite DELETE failure and reopened journal with
mock transport. This does not claim that Telegram supports exactly-once
external delivery if the process dies before recording a server response.

### Verified preview receipt across a new engine or lost workspace

New verified preview handoffs store compact private delivery evidence in the
existing durable job payload before any upload. This binds the exact bot,
authorized private recipient, immutable queued job, selected trial, master
SHA-256 and preview SHA-256. A **prepared** binding can safely be reused or
replaced after a restart without an upload attempt. An **attempted** binding
is committed immediately before transport, only after the actual preview
and HQ bytes are verified against that preparation. Invalid or uncommitted
preparation/attempt transitions do not send a preview. A crash between marking
attempted and sending the API request is conservatively uncertain, not proof
the request reached Telegram. Ordinary source updates cannot replace or
regress this binding, and a new editing job cannot inherit it.

A restart checks the binding against the real, positive Telegram receipt
including the exact full evidence and acknowledged message/chat. Only this
matching receipt confirms delivery, independent of engine build or surviving
workspace. A separate exact, byte-verified pending retry remains queued
without claiming delivery or rendering a replacement. If an attempted
upload has neither, report the unknown outcome and retain HQ rather than
start a potentially duplicate or different preview. Existing explicit HQ
re-delivery controls are unchanged. Jobs without the new exact preparation
retain legacy same-engine recovery; older pinned engines cannot acquire
this newer guard retroactively. A durable receipt is not evidence that the
owner watched or preferred the edit. The Bot API does not provide an
exactly-once guarantee for a response lost before local commitment; existing
transport/outbox retries can still encounter this gap. Tests use actual
SQLite fault/restart boundaries and mocked acknowledgements, no live bot.

## Development admission snapshots

Each newly accepted editing job freezes the saved creative defaults, AI
setting, named song and timing, style selection, watermark and learned
reference-style values at admission. A multi-file Telegram album receives
its snapshot when it is durably promoted to the editing queue. Later
settings changes apply to new requests, not already queued ones. Explicit
instructions in an individual brief still take precedence. /again and
the preview's Another version action also bind the original saved
subject/title to the selected source paths, even if a different edit
finishes before the remake runs.

A saved Telegram recording is bound by its editor-cache basename and file
digest, not an absolute path or a copied soundtrack. If it is missing or
changed before a new render, the editor explains the issue instead of
substituting another uploaded recording. A verified completed render can
still resume delivery without re-acquiring the recording. Only the normal
authorized local music policy applies; no new audio retrieval is enabled.

Admission snapshots are part of the checkpoint request identity. Jobs
queued before this development change keep the historical live-default
fallback and their previous checkpoint key. Result history and automatic
variety, source eligibility, library contents, models and external
template/style asset files remain live; their contents are not duplicated
in the job journal. Complete learning before admitting a new job if you
want that lesson's saved creative defaults included. Cancel and resubmit
an existing queued job if you need different preferences.

### Private Telegram command discovery and addressed routing

The managed launcher now attempts to register the selected engine's declared
command menu in the paired owner's private chat only, with the launcher-owned
`/versions`, `/stopbot` and `/help` entries. It does not claim successful menu
registration without the Telegram call. Registration is bounded and best effort;
menu failure never prevents the editor starting, and `/help` still lists usage
and aliases. Pinning an older engine keeps that engine's declared capabilities
rather than advertising commands it cannot execute. `/versions` gives the
argumented pin/latest/rollback instructions; the local pilot cannot switch.

The supervisor verifies the actual bot username before forwarding any
`/command@username` from the paired private owner, not merely version commands.
Commands for a different bot, forwarded messages, and addressed media-command
captions cannot accidentally change settings. Send addressed commands as
separate text; ordinary album captions and upload events are unchanged. Invalid
arguments to no-argument mutation commands such as `/nomusic` or `/learnrefs`
are rejected without clearing preferences or starting work. A direct engine
accepts an addressed command only when its `getMe` identity matches the token.

This fixes the launcher (`updater.py` and `engine_bridge.py`) as well as the
engine. Extract the updated verified launcher once after `/stopbot`; an
engine-only switch cannot replace an already extracted older bootstrap. No
change to stored Telegram credentials, pairing, versions or source footage is
needed. The owner-scoped menu and actual dispatch were tested with fake
transport; live Telegram registration has not yet been verified.
