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


class ModelError(ValueError):
    def __init__(self, message, retryable=False):
        super().__init__(message)
        self.retryable = retryable


def check_manifest(model, root, expected):
    name, tag = model.split(':')
    if not all(re.fullmatch(r'[\w-][\w.-]*', part) for part in (name,tag)):
        raise ModelError('Unsafe model tag')
    # Ollama resolveManifestPath prioritizes v2. The legacy downgrade anchor
    # can include extra layers and therefore has a different identity.
    paths = [root/store/host/'library'/name/tag for store,host in (
        ('manifests-v2','ollama.com'), ('manifests','registry.ollama.ai'),
        ('manifests','ollama.com'))]
    manifest = next((path for path in paths if path.is_file()),paths[0])
    if not manifest.is_file():
        raise ModelError('Local manifest missing. Check OLLAMA_MODELS for this Windows account.',True)
    content = manifest.read_bytes()
    if hashlib.sha256(content).hexdigest() != expected.removeprefix('sha256:'):
        raise ModelError('Ollama manifest digest mismatch')
    info = json.loads(content)
    if info.get('mediaType') == 'application/vnd.ollama.manifest.list.v2+json':
        verified = 0
        for child in info.get('manifests',[]):
            if child.get('layers'):
                entry = child  # embedded in the verified parent
            else:
                key = child.get('digest','')
                if not re.fullmatch(r'sha256:[a-f0-9]{64}',key):
                    raise ModelError('Invalid child manifest reference')
                path = root/'blobs'/key.replace(':','-')
                if not path.is_file():
                    continue  # other platforms can be absent locally
                raw = path.read_bytes()
                if hashlib.sha256(raw).hexdigest()!=key[7:]:
                    raise ModelError('Child manifest digest mismatch')
                entry = json.loads(raw)
            check_layers(entry,root)
            verified += 1
        if not verified:
            raise ModelError('No local child manifest available',True)
    else:
        check_layers(info,root)


def check_layers(info,root):
    if not info.get('layers') or info.get('remote_host'):
        raise ModelError('Local model layers required')
    weights = False
    for part in [info['config'], *info['layers']]:
        key = part['digest']
        if not re.fullmatch(r'sha256:[a-f0-9]{64}', key):
            raise ModelError('Bad layer digest')
        blob = root/'blobs'/key.replace(':','-')
        if not blob.is_file():
            raise ModelError('Missing model layer. Repair the local Ollama installation.',True)
        if blob.stat().st_size != part['size'] or digest(blob) != key[7:]:
            raise ModelError('Model layer size or SHA-256 mismatch. Repair the local Ollama model.')
        weights |= part.get('mediaType') == 'application/vnd.ollama.image.model'
    if not weights:
        raise ModelError('Missing local weights')


def verify_model(model, cache, host):
    import requests
    reply = requests.get(host+'/api/tags',timeout=10,allow_redirects=False)
    reply.raise_for_status()
    if reply.status_code!=200:
        raise ModelError('Local Ollama tag listing unavailable.')
    found = next((m.get('digest') for m in reply.json()['models'] if m.get('name')==model),None)
    if not found:
        raise ModelError('Selected local model tag missing. Install the authorized tag explicitly.',True)
    found = found.strip().removeprefix('sha256:').lower()
    if not re.fullmatch('[a-f0-9]{64}',found):
        raise ModelError('Invalid model digest from Ollama.')
    root = Path(os.getenv('OLLAMA_MODELS') or Path.home()/'.ollama'/'models')
    pin = cache/('verified-'+hashlib.sha256(model.encode()).hexdigest()+'.txt')
    expected = os.getenv('EDITOR_MODEL_SHA256') or (pin.read_text() if pin.exists() else found)
    expected = expected.strip().removeprefix('sha256:').lower()
    if found != expected:
        raise ModelError('Model has changed. Check its provenance before updating the digest.')
    check_manifest(model,root,expected)
    if not pin.exists():
        import tempfile
        cache.mkdir(exist_ok=True,parents=True)
        with tempfile.NamedTemporaryFile(dir=cache,delete=False) as temp:
            temp.write(found.encode('ascii'))
        try:
            os.replace(temp.name,pin)
        finally:
            Path(temp.name).unlink(missing_ok=True)
    return found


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
