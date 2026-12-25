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


# Publisher-declared digests for the reviewed, complete local mask assets.
# No model bytes are bundled or fetched by this admission check.
_SEGMENTATION_MODELS = {
    # Google LiteRT community Selfie-Square, revision 051d3732...; upstream /1/.
    'selfie_segmenter': (249537, '191ac9529ae506ee0beefa6b2c945a172dab9d07d1e802a290a4e4038226658b'),  # pragma: allowlist secret
    # OpenCV Zoo PP-HumanSeg 2023mar published LFS digest.
    'humanseg': (6163938, '552d8a984054e59b5d773d24b9b12022b22046ceb2bbc4c9aaeaceb36a9ddf24'),  # pragma: allowlist secret
}
_SEGMENTATION_LIMIT=32*1024*1024


def verified_segmentation_bytes(path, name):
    """Return only exact pre-provisioned mask-model bytes, without a fetch.

    An explicitly approved entry in the existing deployment asset manifest
    may pin an alternate reviewed compatible model. A malformed entry or
    mismatching explicit pin never falls back to the default digest. Read
    once with a bound so the bytes verified here are the bytes the detector
    receives (no re-opening a changing file after checking the hash).
    """
    try:
        size, expected=_SEGMENTATION_MODELS[name]
        registry=os.getenv('EDITOR_ASSETS')
        if registry:
            entries=json.loads(Path(registry).read_text(encoding='utf-8'))
            if not isinstance(entries,dict):
                raise ValueError('Invalid asset manifest')
            if name in entries:
                record=entries[name]
                if (not isinstance(record,dict) or record.get('license_approved') is not True or
                        not isinstance(record.get('url'),str) or not record['url'].startswith('https://') or
                        not isinstance(record.get('sha256'),str) or not re.fullmatch('[a-f0-9]{64}',record['sha256'])):
                    raise ValueError('Invalid or unapproved explicit asset pin')
                expected=record['sha256']
                size=None  # The explicitly approved compatible artifact may differ in size.
        path=Path(path)
        if (path.is_symlink() or path.is_junction() or not path.is_file() or
                not 0<path.stat().st_size<=_SEGMENTATION_LIMIT):
            raise ValueError('Missing or invalid local mask-model file')
        with path.open('rb') as f:
            raw=f.read(_SEGMENTATION_LIMIT+1)
        if (not 0<len(raw)<=_SEGMENTATION_LIMIT or (size is not None and len(raw)!=size) or
                hashlib.sha256(raw).hexdigest()!=expected):
            raise ValueError('Local mask model does not match approved bytes')
        return raw
    except (OSError,ValueError,TypeError,KeyError,AttributeError):
        raise ModelError('Verified local segmentation model unavailable; provision approved files explicitly.') from None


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
