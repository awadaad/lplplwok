"""Deployment checks for the local installation."""
import hashlib
import json
import os
import platform
import re
import shutil
import subprocess
from pathlib import Path


def digest(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f,'sha256').hexdigest()


def check_manifest(model, root, expected):
    name, tag = model.split(':')
    if not all(re.fullmatch(r'[\w-][\w.-]*', part) for part in (name,tag)):
        raise ValueError('Unsafe model tag')
    manifest = root/'manifests'/'registry.ollama.ai'/'library'/name/tag
    if digest(manifest) != expected.removeprefix('sha256:'):
        raise ValueError('Ollama manifest digest mismatch')
    info = json.loads(manifest.read_bytes())
    if not info.get('layers') or info.get('remote_host'):
        raise ValueError('Local model layers required')
    weights = False
    for part in [info['config'], *info['layers']]:
        key = part['digest']
        if not re.fullmatch(r'sha256:[a-f0-9]{64}', key):
            raise ValueError('Bad layer digest')
        blob = root/'blobs'/key.replace(':','-')
        if blob.stat().st_size != part['size'] or digest(blob) != key[7:]:
            raise ValueError('Damaged Ollama blob')
        weights |= part.get('mediaType') == 'application/vnd.ollama.image.model'
    if not weights:
        raise ValueError('Missing local weights')


def verify_model(model, cache, host):
    import requests
    reply = requests.get(host+'/api/tags',timeout=10,allow_redirects=False)
    reply.raise_for_status()
    found = next(m['digest'] for m in reply.json()['models'] if m['name']==model)
    root = Path(os.getenv('OLLAMA_MODELS') or Path.home()/'.ollama'/'models')
    pin = cache/('verified-'+hashlib.sha256(model.encode()).hexdigest()+'.txt')
    expected = os.getenv('EDITOR_MODEL_SHA256') or (pin.read_text() if pin.exists() else found)
    if found.removeprefix('sha256:') != expected.removeprefix('sha256:'):
        raise ValueError('Model has changed. Check its provenance before updating the digest.')
    check_manifest(model,root,expected)
    pin.write_text(found)


def diagnose(folder):
    import psutil
    gpu = []
    if shutil.which('nvidia-smi'):
        try:
            gpu = subprocess.check_output(['nvidia-smi','--query-gpu=name,memory.total,memory.free,driver_version',
                    '--format=csv,noheader,nounits'],text=True,timeout=10).splitlines()
        except subprocess.SubprocessError:
            print('NVIDIA driver query failed')
    print(json.dumps(dict(system=platform.platform(),cpu=platform.processor(),threads=os.cpu_count(),
            ram_gib=round(psutil.virtual_memory().total/2**30,1),
            free_disk_gib=round(shutil.disk_usage(folder).free/2**30,1),
            gpu_name_total_free_mib_driver=gpu, tools={t:bool(shutil.which(t))
            for t in ('ffmpeg','ffprobe','ollama','deno')}),indent=2))
    if not gpu:
        print('No NVIDIA GPU detected. CUDA acceleration has not been established.')
    for tool in ('ffmpeg','ffprobe'):
        subprocess.run([tool,'-version'],stdout=subprocess.DEVNULL,check=True)


def fetch_asset(name, timeout):
    """Use a deployment's licensed HTTPS mirror for optional legacy weights."""
    import requests
    registry = os.getenv('EDITOR_ASSETS')
    if registry:
        record = json.loads(Path(registry).read_text(encoding='utf-8'))[name]
        if record.get('license_approved') is not True:
            raise ValueError(f'License not cleared for {name}')
        url = record['url']
        expected = record['sha256']
        if not url.startswith('https://') or not re.fullmatch('[a-f0-9]{64}',expected):
            raise ValueError(f'Invalid registry entry for {name}')
    else:
        raise ValueError(f'{name} requires a verified asset registry or preinstalled file')
    response = requests.get(url,timeout=timeout,allow_redirects=False)
    if response.status_code != 200 or hashlib.sha256(response.content).hexdigest()!=expected:
        raise ValueError(f'Failed to verify {name}')
    return response
