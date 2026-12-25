"""Atomic snapshot and history-preserving main promotion. No credentials or history imported."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parent
REPO = 'awadaad/lplplwok'
URL = 'https://github.com/' + REPO + '.git'
FILES = set("""
CRITIC_COLOR_SHOTS.md FACTUAL_RENDER_PICTURE.md tests/test_critic_color_shots.py tests/test_factual_render_picture.py
PERMISSIONED_REFERENCE_EVIDENCE.md tests/test_grounded_anchor_repair.py
ADAPTIVE_CANDIDATES.md tests/test_adaptive_candidates.py AWARD_DISCOVERY_LEDGER.md
SCENE_DETECTOR_AUDIT.md evaluation/frozen_scene_detectors_c37.py evaluation/scenedetect_audit.py evaluation/scenedetect_audit_baseline.json evaluation/scenedetect_audit_corrected.json evaluation/scenedetect_audit_holdout.json studio/cut_evidence.py tests/test_cut_evidence.py evaluation/factual_source_clock_actual.json
SELECTED_IDENTITY_EVIDENCE.md studio/identity_evidence.py tests/test_selected_identity_evidence.py studio/acquisition_visual.py tests/test_acquisition_visual.py tests/test_landscape_default.py
FACTUAL_SOURCE_CLOCK.md REPAIR_PREFLIGHT.md SEMANTIC_PACKET_REVIEW.md evaluation/semantic_packet_review.py evaluation/semantic_pts_holdout.json evaluation/semantic_pts_probe.py evaluation/semantic_pts_results.json tests/test_repair_preflight_budget.py tests/test_semantic_packet_review.py
COMPONENT_AUDIT.md
ACQUISITION_COMBINED_PROBE.md evaluation/acquisition_combined_evidence.json evaluation/acquisition_combined_probe.py tests/test_acquisition_combined_evidence.py AUDIO_ONLY_QC.md tests/test_audio_only_qc.py
FIT_MOTION_GATE.md ACQUISITION_ADAPTIVE.md studio/acquisition.py tests/test_acquisition.py
PREVIEW_EVIDENCE.md studio/preview_evidence.py tests/test_acquisition_evidence.py tests/test_footage_download.py tests/test_preview_evidence.py
PIPELINE_AUDIT.md STORY_FACTS_EXPERIMENT.md studio/story_facts.py tests/test_story_facts.py
GRID_ASPECT.md PERFORMANCE_SCENE_REVIEW.md VOCAL_SCENE_SAFETY.md evaluation/frozen_scene_trigger_precision_policy.py evaluation/performance_scene_frozen_runner.py evaluation/performance_scene_holdout.json evaluation/performance_scene_results.json evaluation/performance_scene_review.py evaluation/performance_scene_source_contract.py evaluation/performance_scene_source_contract_results.json evaluation/performance_scene_transfer_results.json evaluation/performance_scene_transfer_review.py evaluation/vocal_scene_safety.py evaluation/vocal_scene_safety_results.json studio/vocal_scene.py tests/test_grid_aspect.py tests/test_performance_scene_review.py tests/test_vocal_scene_safety.py
FACTUAL_CONSTRAINTS.md NATIVE_MODEL_AB_EVIDENCE.md evaluation/native_model_ab_observed.json studio/factual_constraints.py tests/test_factual_constraints.py
SPRITE_FRIGHT_SCOPE.md evaluation/sprite_fright_scoped_probe.py evaluation/sprite_fright_scoped_evidence.json tests/test_sprite_fright_scoped_evidence.py
DASH_PICTURE_EXTRACTS.md evaluation/dash_picture_extract_probe.py evaluation/dash_picture_extract_evidence.json tests/test_dash_picture_extract_evidence.py
SCENE_TRIGGER_PRECISION.md evaluation/frozen_original22_lexical.py evaluation/frozen_sports_scene_policy68.py evaluation/scene_trigger_recovery.py evaluation/scene_trigger_recovery_controls.json evaluation/scene_trigger_recovery_results.json tests/test_scene_trigger_recovery.py
SPORTS_SCENE_SAFETY.md studio/sports_scene.py tests/test_sports_scene_safety.py evaluation/sports_scene_admission_review.py evaluation/sports_scene_holdout_new.json evaluation/sports_scene_transfer_review.py evaluation/sports_scene_frozen_transfer_results.json evaluation/routing_transfer61_holdout_frozen.json
REFERENCE_EXPANSION68.md evaluation/reference_expansion_sports.py evaluation/reference_expansion_sports_evidence.json tests/test_reference_expansion_sports.py
REFERENCE_EXPANSION64.md evaluation/reference_expansion64.py evaluation/reference_expansion64_evidence.json evaluation/sol_levante_partial_evidence.json tests/test_reference_expansion64.py
tests/test_ai_requests.py
CONTENT_ENRICHMENT61.md evaluation/content_enrichment61.py evaluation/content_enrichment_comparison61.py evaluation/content_enrichment61_sources.json evaluation/content_enrichment61_observations.json evaluation/content_enrichment61_holdout.json evaluation/pre_content_enrichment_seed61.json evaluation/frozen_reference_admission_49.py evaluation/frozen_routing_adapter_49.py tests/test_content_enrichment61.py
studio/creative_status.py tests/test_creative_status.py
SEED_ENRICHMENT.md tests/test_seed_enrichment.py
tests/test_crop_coordinates.py tests/test_effect_clock.py tests/test_fast_shutter.py tests/test_kinetic_viewport.py tests/test_transition_direction.py
GENRE_RETRIEVAL_HOLDOUT.md evaluation/genre_retrieval.py evaluation/genre_retrieval_holdout.json tests/test_genre_retrieval.py
tests/test_typography_bounds.py
tests/test_review_sheet.py
studio/semantic_retrieval.py evaluation/semantic_retrieval.py tests/test_semantic_retrieval.py
studio/gpu_compositor.py evaluation/gpu_compositor_probe.py tests/test_gpu_compositor.py
RIFE_VALIDATION.md evaluation/interpolation.py tests/test_rife.py
TELEGRAM_EVIDENCE.md studio/telegram_evidence.py tests/test_telegram_evidence.py tests/test_alpha_fringe.py evaluation/audio_models.py tests/test_audio_models.py evaluation/upscale.py tests/test_upscale.py
.gitignore .env.example updater.py engine_bridge.py cuda.txt speech.txt studio/speech.py studio/runtime_smoke.py tests/test_install.py tests/test_supervisor.py compatibility.json tests/test_publication.py tests/test_updater.py UPDATES.md AGENTS.md ARCHITECTURE.md BENCHMARKS.md CHANGELOG.md
IMPLEMENTATION_STATUS.md KNOWN_ISSUES.md MODEL_REGISTRY.md PROJECT_SPEC.md
README.md RELEASE.md ROADMAP.md SOFTWARE_STACK.md DISCOVERY.md studio/discovery.py tests/test_discovery.py benchmark.py editor_ai.py launch.py
reference_benchmark.py publish_review.py pilot.py start_v10.bat tests/test_pilot.py start_editor_bot.bat setup_editor_bot.bat install_prerequisites.bat windows_prerequisites.py tests/test_prerequisites.py tests/test_candidate_recovery.py requirements.txt windows.txt
studio/__init__.py studio/composition.py tests/test_composition.py studio/competition.py studio/critic.py studio/dashboard.py
studio/momentum.py studio/analysis_memo.py tests/test_analysis_memo.py studio/director.py studio/references.py tests/test_references.py studio/jobs.py studio/checkpoints.py tests/test_checkpoints.py studio/outbox.py studio/titles.py studio/runtime.py studio/score.py studio/timing.py studio/picker.py studio/sections.py tests/test_picker.py
tests/test_av.py tests/test_blind.py tests/test_bot.py tests/test_critic.py
tests/test_momentum.py tests/test_director.py tests/test_jobs.py tests/test_outbox.py tests/test_titles.py tests/test_studio.py evaluation/README.md evaluation/audit_mix.py evaluation/cloud_pilot.py evaluation/fit_motion_probe.py evaluation/story_order_probe.py evaluation/source_quality_probe.py evaluation/source_tail_probe.py evaluation/review_geometry_probe.py evaluation/curated_corpus.py studio/curated_references.py studio/reference_seed.json
evaluation/blind.py evaluation/matched.py tests/test_matched.py evaluation/creative.py evaluation/fixture.py evaluation/frame_tail.py
evaluation/holdout.py evaluation/measure.py evaluation/paired.py evaluation/replay.py evaluation/resources.py evaluation/framing.py evaluation/transit.py studio/tracking.py tests/test_tracking.py
""".split())


def require(ok, reason):
    if not ok:
        raise SystemExit(reason)


def run(cwd, *cmd):
    return subprocess.check_output(cmd, cwd=cwd, text=True).strip()


def inventory(folder):
    return {f.relative_to(folder).as_posix():hashlib.sha256(f.read_bytes()).hexdigest()
            for f in folder.rglob('*') if f.is_file()}


def scan(folder):
    # No network verification of potential findings. Never echo candidate secrets.
    report = json.loads(run(folder,'detect-secrets','scan','--no-verify','--all-files','.'))
    findings = [(name, x['line_number'], x['type']) for name,rows in report['results'].items() for x in rows]
    require(not findings, f'Scanner findings: {findings}')
    patterns = [r'\d{7,}:[\w-]{30,}',r'github_pat_[\w]{30,}',r'gh[pousr]_[\w]{30,}',
                r'-----BEGIN (?:[A-Z]+ )?PRIVATE KEY-----',r'https?://[^/\s]+:[^/\s]+@',
                r'(?im)^\s*(?:set\s+)?(?:TELEGRAM_BOT_TOKEN|GH_TOKEN|GITHUB_TOKEN|AWS_SECRET_ACCESS_KEY)\s*=\s*\S+']
    for name in inventory(folder):
        data = (folder/name).read_text(encoding='utf-8')
        require('\0' not in data and not any(re.search(p,data) for p in patterns), 'Blocked file '+name)


# Reviewed history boundary. Ordinary release promotions remain exact.
# The owner also authorizes verified development checkpoints on main.
# Exact range endpoints bind every intervening first-parent commit. Before a
# release, the integrator records the actual verified main checkpoint here.
DEV_RANGES = {
    '5263a74cd838116dc3219e47c735fb1e36d50fbf': '0041a113d552b94002e07ca0e2fff8e7d3279577',  # pragma: allowlist secret
    '93d91f1542e44298d590013483ea82185b774c3f': '5263a74cd838116dc3219e47c735fb1e36d50fbf',  # pragma: allowlist secret
    'c4268b399c7b77d7b4d71514137d3dc03e7c63b4': '93d91f1542e44298d590013483ea82185b774c3f',  # pragma: allowlist secret
    '15c61de4be12bbf6ac877c166d0a31edaaa03874': 'c4268b399c7b77d7b4d71514137d3dc03e7c63b4',  # pragma: allowlist secret
    '31f7fba7ba7267830fa02fcfeaa47edbb4549e90': '15c61de4be12bbf6ac877c166d0a31edaaa03874',  # pragma: allowlist secret
    'db7d062673a49f2490bf58fb08f1d4e296b785ff': '31f7fba7ba7267830fa02fcfeaa47edbb4549e90',  # pragma: allowlist secret
    '0444cc50a086df05c008c605a9881012937fc3ed': 'db7d062673a49f2490bf58fb08f1d4e296b785ff',  # pragma: allowlist secret
    '9ba74f029ca33beb201e1341a175f9d9dc51fb4b': '0444cc50a086df05c008c605a9881012937fc3ed',  # pragma: allowlist secret
    '4c6722c7d64eae4765161a70669d3aa89772b1d2': '9ba74f029ca33beb201e1341a175f9d9dc51fb4b',  # pragma: allowlist secret
    '94efd100b068cc85696e848072891a38af5edc37': '4c6722c7d64eae4765161a70669d3aa89772b1d2',  # pragma: allowlist secret
    '216c78d47cdd104afb9ddae0458a6f3af32462a5': '94efd100b068cc85696e848072891a38af5edc37',  # pragma: allowlist secret
    '0e8876558373d29cb64ef7cbb571dbea38b38d12': '216c78d47cdd104afb9ddae0458a6f3af32462a5',  # pragma: allowlist secret
    '8f842702f052ebefd80a95418bc3e8c8b18fb655': '0e8876558373d29cb64ef7cbb571dbea38b38d12',  # pragma: allowlist secret
    'e59aca517ebd9bacce5e40c642b715bedbf63da0': 'e16d7f92b8caf330ab42f3820ee196944dd96ed4',  # pragma: allowlist secret
    'e16d7f92b8caf330ab42f3820ee196944dd96ed4': '175c0bdf6af7d04d733d6a35f81aca1ad6d6e968',  # pragma: allowlist secret
    '175c0bdf6af7d04d733d6a35f81aca1ad6d6e968': 'a3993fb5e7c40e2cd320b0aaaba6941f45c68475',  # pragma: allowlist secret
    'a3993fb5e7c40e2cd320b0aaaba6941f45c68475': '4b3471375a02678ef485f2c87e13fe857d7638d5',  # pragma: allowlist secret
    '4b3471375a02678ef485f2c87e13fe857d7638d5': '321602ef1a98a2e2f05d0019599e8e14b8c0f755',  # pragma: allowlist secret
    '321602ef1a98a2e2f05d0019599e8e14b8c0f755': '009fde551332598b1d503470544823067cc9f058',  # pragma: allowlist secret
    '009fde551332598b1d503470544823067cc9f058': 'ab93173823fc8dbc180cfb6a4855f5c68f6fe25c',  # pragma: allowlist secret
    'ab93173823fc8dbc180cfb6a4855f5c68f6fe25c': '2015d948e4dfa5086e236f9d9e610dad5b01e692',  # pragma: allowlist secret
    '2015d948e4dfa5086e236f9d9e610dad5b01e692': 'eaa06a18845e657fb00c18b41a021e32c84362a6',  # pragma: allowlist secret
    'eaa06a18845e657fb00c18b41a021e32c84362a6': 'df5bbaa9f8f36208238562affcb48dda3b602388',  # pragma: allowlist secret
    'df5bbaa9f8f36208238562affcb48dda3b602388': '00582078b9c9a9ec4337ec32723813e03b678b9d',  # pragma: allowlist secret
    '00582078b9c9a9ec4337ec32723813e03b678b9d': 'f42e63915c4cfb871ca0f2c3554bf3e1c2a93497',  # pragma: allowlist secret
    'f42e63915c4cfb871ca0f2c3554bf3e1c2a93497': 'b2116e706c17742073f38df1ba8f938aa5656c2f',  # pragma: allowlist secret
    'b2116e706c17742073f38df1ba8f938aa5656c2f': '103c0206d2f43cfe50933982f1dfd5e0e0c956c7',  # pragma: allowlist secret
    '103c0206d2f43cfe50933982f1dfd5e0e0c956c7': '8f842702f052ebefd80a95418bc3e8c8b18fb655',  # pragma: allowlist secret
}
BASE = '801bf23e62a7b57c894e21bc69aba361c4ffb78a'  # pragma: allowlist secret -- Git main promotion
BASE_BUILDS = {
    'builds/9.26-dev': '635399a81c5308bae1246bd36b3bf496c4dcbff1',  # pragma: allowlist secret -- Git snapshot
    'builds/9.27-dev': 'f7994e5acdf841f78da44f36799fb3d6b03ebfe5',  # pragma: allowlist secret -- Git snapshot
}
IDENTITY = ('-c','user.name=EditorAI Release','-c','user.email=editorai@users.noreply.github.com')


def api(cwd, path):
    return json.loads(run(cwd,'gh','api','--hostname','github.com','repos/'+REPO+path))


def destination(cwd):
    repo = api(cwd,'')
    allowed_visibility = ((repo.get('private') is True and repo.get('visibility') == 'private') or
                          (repo.get('private') is False and repo.get('visibility') == 'public'))
    require(repo.get('id') == 1500521373 and repo.get('full_name') == REPO and allowed_visibility
            and repo.get('permissions', {}).get('push') is True and repo.get('archived') is False
            and repo.get('clone_url') == URL and repo.get('default_branch') == 'main',
            'Destination mismatch or no push')
    for flag in ([],['--push']):
        require(run(cwd,'git','remote','get-url',*flag,'--all','publication')==URL,'Unexpected URL rewrite')
    lines=run(cwd,'git','ls-remote','--heads',URL,'refs/heads/main','refs/heads/builds/*')
    refs={}
    for line in lines.splitlines():
        oid,name=line.split()
        refs[name.removeprefix('refs/heads/')]=oid
    require('main' in refs and BASE_BUILDS.items()<=refs.items(),'Missing main or changed baseline')
    return refs


def order(branch):
    from updater import number
    require(branch.startswith('builds/'),'Unexpected release ref')
    return number(branch.split('/',1)[1])


def history(git, refs, target):
    """Reject unreviewed main commits, rewrites, orphan builds and downgrades."""
    git('fetch','-q','--no-tags','--no-recurse-submodules',URL,refs['main'])
    parent=BASE
    tip=refs['main']
    known=dict(BASE_BUILDS)
    latest=max(known,key=order)
    chain=git('rev-list','--first-parent','--reverse',BASE+'..'+tip).splitlines()
    i=0
    while i<len(chain):
        oid=chain[i]
        row=git('show','-s','--format=%P',oid).split()
        if len(row)==1:
            approved=DEV_RANGES.get(parent)
            require(approved in chain[i:],'Unexpected main development history')
            end=chain.index(approved,i)
            for commit in chain[i:end+1]:
                require(git('show','-s','--format=%P',commit).split()==[parent],
                        'Unexpected ancestry in development checkpoint range')
                parent=commit
            i=end+1
            continue
        require(len(row)==2,'Unexpected main history')
        branch=git('show','-s','--format=%B',oid).removeprefix('Promote ')
        require(git('show','-s','--format=%B',oid)=='Promote '+branch and
                row[0]==parent and refs.get(branch)==row[1] and order(branch)>order(latest),
                'Unexpected main promotion or changed build')
        require(git('rev-list','--parents','-1',row[1])==row[1] and
                git('rev-parse',oid+'^{tree}')==git('rev-parse',row[1]+'^{tree}'),
                'Unexpected promotion tree or snapshot history')
        known[branch]=row[1]
        latest,parent=branch,oid
        i+=1
    require(parent==tip and set(refs)-set(known)<={'main',target},'Unrecognized main or unpromoted builds')
    require(order(target)>=order(latest),'Refusing older version')
    return latest


def confirm(stage, git, refs, branch, expected, tree):
    require(destination(stage)==refs,'Remote refs changed or publication incomplete')
    for name in ('main',branch):
        sha=refs[name]
        require(api(stage,'/git/ref/heads/'+name)['object']['sha']==sha,'GitHub ref mismatch')
        commit=api(stage,'/git/commits/'+sha)
        require(commit['tree']['sha']==tree and [p['sha'] for p in commit['parents']]==
                git('show','-s','--format=%P',sha).split(),'Remote commit mismatch')
    remote=api(stage,'/git/trees/'+tree+'?recursive=1')
    blobs={x['path']:x['sha'] for x in remote['tree'] if x['type']=='blob' and x['mode']=='100644'}
    require(not remote['truncated'] and remote['sha']==tree and set(blobs)==set(expected),'Remote tree mismatch')
    for path, oid in blobs.items():
        require(git('rev-parse','HEAD:'+path)==oid,'Remote blob mismatch '+path)
    print('Verified',branch,refs[branch],'main',refs['main'],'tree',tree,'files',len(blobs),flush=True)


def publish_pair(stage, git, before, branch, sha, expected):
    latest=history(git,before,branch)
    tree=git('rev-parse',sha+'^{tree}')
    updates={}
    if branch in before:
        sha=before[branch]
        git('fetch','-q','--no-tags','--no-recurse-submodules',URL,sha)
        require(git('rev-list','--parents','-1',sha)==sha and git('rev-parse',sha+'^{tree}')==tree,
                'Immutable version collision')
    else:
        updates[branch]=sha
    if branch!=latest:
        updates['main']=git(*IDENTITY,'commit-tree',tree,'-p',before['main'],'-p',sha,'-m','Promote '+branch)
    require(destination(stage)==before,'Remote changed during release checks')
    after=before|updates
    if updates:
        # Match the server advertisement even if main was deleted or rewound
        # between the last check and push. Git checks the advertised IDs again.
        hookdir=stage.parent/'guards'
        hookdir.mkdir()
        hook=hookdir/'pre-push'
        hook.write_bytes(('''#!/bin/sh
set -eu
while read -r localref new ref old; do
  case "$ref:$old:$new" in
'''+''.join(f'    refs/heads/{name}:{before.get(name,"0"*40)}:{oid}) ;;\n'
             for name,oid in updates.items())+'''    *) exit 1 ;;
  esac
done
''').encode())
        hook.chmod(0o700)
        try:
            git('-c','core.hooksPath='+str(hookdir),'-c','push.followTags=false','push','--atomic',
                '--no-follow-tags','--recurse-submodules=no',URL,
                *(oid+':refs/heads/'+name for name,oid in updates.items()))
        except subprocess.CalledProcessError:
            print('Push failed or response lost. Checking remote state without retrying.',file=sys.stderr)
            actual=destination(stage)
            if actual!=after:
                for name in (branch,'main'):
                    print(name,actual.get(name,'absent'),file=sys.stderr)
                raise SystemExit('Publication incomplete. No fallback push performed.')
    confirm(stage,git,after,branch,expected,tree)


def verify(cwd, parent):
    venv = parent/'venv'
    subprocess.run([sys.executable,'-m','venv',venv],cwd=cwd,check=True)
    python = venv/('Scripts/python.exe' if os.name=='nt' else 'bin/python')
    env = {k:v for k,v in os.environ.items() if not k.startswith(('EDITOR_', 'TELEGRAM_', 'GH_', 'GITHUB_', 'PYTHON'))}
    env.update(EDITOR_DATA=str(parent/'data'),PYTHONUTF8='1',PYTHONDONTWRITEBYTECODE='1')
    for args in ('-m pip install -q -r requirements.txt','-m pip check','launch.py --doctor',
                 'editor_ai.py --selftest','-m unittest discover -s tests','reference_benchmark.py',
                 'evaluation/frame_tail.py','benchmark.py'):
        print('Checking',args,flush=True)
        subprocess.run([python,*args.split()],cwd=cwd,env=env,check=True,timeout=1800)


def release(publish):
    require(sys.version_info[:2]==(3,12) and not sys.flags.optimize,'Use unoptimized Python 3.12')
    require(not any(k in os.environ for k in ('GIT_DIR','GIT_INDEX_FILE','GIT_WORK_TREE','GIT_OBJECT_DIRECTORY',
            'GIT_COMMON_DIR','GIT_ALTERNATE_OBJECT_DIRECTORIES','GIT_NAMESPACE')), 'Remove Git overrides')
    version=re.search(r'^VERSION = "(\d+\.\d+)(?:\.0|(\.\d+))?-dev"',(ROOT/'editor_ai.py').read_text(encoding='utf8'),re.M)
    require(version,'Invalid dev version')
    branch='builds/'+version[1]+(version[2] or '')+'-dev'
    require('/tree/'+branch in (ROOT/'RELEASE.md').read_text(encoding='utf8'),'Update RELEASE.md')
    for sub in ('','tests','studio','evaluation'):
        for p in (ROOT/sub).glob('*.py'):
            require(p.relative_to(ROOT).as_posix() in FILES,'Review unlisted Python file '+p.name)
    with tempfile.TemporaryDirectory(prefix='editor-review-') as name:
        tmp=Path(name)
        stage=tmp/'stage'
        stage.mkdir()
        for item in sorted(FILES):
            src=ROOT/item
            require(src.is_file() and src.resolve()==src,'Missing file or symlink '+item)
            (stage/item).parent.mkdir(exist_ok=True,parents=True)
            (stage/item).write_bytes(src.read_bytes())
        hashes=inventory(stage)
        (stage/'SHA256SUMS').write_bytes(''.join(f'{hashes[k]}  {k}\n' for k in sorted(hashes)).encode())
        expected=inventory(stage)
        require(set(expected)==FILES|{'SHA256SUMS'},'Unexpected files')
        git=lambda *args:run(stage,'git','-c','core.hooksPath='+str(tmp/'nohooks'),'-c','core.autocrlf=false',*args)
        git('init','-q','--template=','-b',branch)
        if publish:
            git('remote','add','publication',URL)
            before=destination(stage)
        git('add','--',*sorted(expected))
        git('-c','user.name=EditorAI Release','-c','user.email=editorai@users.noreply.github.com',
            'commit','--no-gpg-sign','-qm','EditorAI '+branch+' verified source snapshot')
        sha=git('rev-parse','HEAD')
        require(git('rev-list','--parents','HEAD')==sha,'Unexpected history')
        require(set(git('ls-tree','-r','--name-only',sha).splitlines())==set(expected),'Tree mismatch')
        clean=tmp/'clean'
        git('archive','--format=zip','-o',str(tmp/'export.zip'),sha)
        with zipfile.ZipFile(tmp/'export.zip') as archive:
            archive.extractall(clean)
        require(inventory(clean)==expected,'Export differs from staged files')
        scan(clean)
        from updater import verify as check_package
        check_package({p:(clean/p).read_bytes() for p in expected},branch.split('/')[1],sha)
        print('Scanned root commit',sha,'files',len(expected),'branch',branch,flush=True)
        verify(clean,tmp)
        require(inventory(clean)==expected,'Test changed release files')
        if publish:
            publish_pair(stage,git,before,branch,sha,expected)


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--publish',action='store_true')
    release(parser.parse_args().publish)


if __name__=='__main__':
    main()
