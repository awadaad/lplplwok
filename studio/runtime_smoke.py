"""Small offline numerical smoke test. No network, downloaded models or private media."""
import importlib.metadata as meta
import sys


def add_model():
    # Minimal ONNX protobuf, opset 13. All fields here are shorter than 128 bytes.
    def field(n, payload):
        if isinstance(payload,int):
            return bytes([8*n,payload])
        return bytes([8*n+2,len(payload)])+payload
    def value(name):
        shape=field(1,field(1,4))
        tensor=field(1,1)+field(2,shape)
        return field(1,name)+field(2,field(1,tensor))
    node=field(1,b'x')+field(1,b'x')+field(2,b'y')+field(4,b'Add')
    graph=field(1,node)+field(2,b'probe')+field(11,value(b'x'))+field(12,value(b'y'))
    return field(1,8)+field(7,graph)+field(8,field(2,13))


def probe(ort, cuda):
    import numpy as np
    ep='CUDAExecutionProvider' if cuda else 'CPUExecutionProvider'
    if ep not in ort.get_available_providers():
        raise RuntimeError('Required provider absent')
    options=ort.SessionOptions()
    options.intra_op_num_threads=1
    if cuda:
        options.add_session_config_entry('session.disable_cpu_ep_fallback','1')
    session=ort.InferenceSession(add_model(),sess_options=options,providers=[ep])
    session.disable_fallback()
    if session.get_providers()[0]!=ep:
        raise RuntimeError('Unexpected provider fallback')
    v=np.arange(4,dtype=np.float32)
    np.testing.assert_array_equal(session.run(None,{'x':v})[0],v+v)


def check_imports():
    import cv2
    import mediapipe
    import numpy as np
    from mediapipe.tasks.python.vision import ImageSegmenter
    from scenedetect import AdaptiveDetector
    import sklearn
    import transformers
    import sentencepiece
    import onnxruntime as ort
    names={dist.metadata['Name'].lower().replace('_','-') for dist in meta.distributions()}
    if {n for n in names if n.startswith('opencv-')}!={'opencv-contrib-python'}:
        raise RuntimeError('Conflicting OpenCV distributions')
    if 'onnxruntime' in names or 'onnxruntime-gpu' not in names:
        raise RuntimeError('Incorrect ONNX distribution')
    cv2.cvtColor(np.zeros((4,4,3),np.uint8),cv2.COLOR_BGR2GRAY)
    AdaptiveDetector()
    probe(ort,False)
    return ort


if __name__=='__main__':
    import torch
    import torchvision
    runtime=check_imports()
    if 'CUDAExecutionProvider' not in runtime.get_available_providers() or not torch.version.cuda:
        raise RuntimeError('CUDA package unavailable')
    if torch.cuda.is_available():
        torch.ones(1,device='cuda').cpu()
        probe(runtime,True)
        print('CUDA_OK')
    else:
        print('CPU_ONLY')
