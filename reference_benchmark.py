"""Leave one complete reference out at a time. Scores are cut-weighted."""
from collections import Counter
import json
from pathlib import Path
import tempfile
import os


def reference_records():
    path = Path('refdb.json')
    if path.is_file():
        return json.loads(path.read_text(encoding='utf-8'))['refs']
    # Generated in memory for exercising the classifier only. Never used to style an edit.
    import random
    rng = random.Random(926)
    refs = {}
    for i in range(6):
        cuts = []
        for j in range(40):
            cut = {key: rng.uniform(-1, 1) for key in
                   'out_x in_x out_zoom in_zoom out_mag in_mag subj_in subj_out d_out_b d_in_b hit loud'.split()}
            cut.update(t=(j+1)*.5, label='zoom' if cut['in_zoom']>.35 else 'hard')
            cuts.append(cut)
        name = f'synthetic-{i}'
        refs[name] = dict(file=name, dur=21, cuts=cuts)
    return refs


def measure(refdb):
    refs = reference_records()
    print('Local database' if Path('refdb.json').is_file() else 'Synthetic smoke fixture only')
    complete = refdb({'refs':refs})
    n = baseline = nearest = repeats = pairs = 0
    for key, ref in refs.items():
        training = refdb({'refs':{k:v for k,v in refs.items() if k != key}})
        majority = Counter(training.labels).most_common(1)[0][0]
        for c in complete.cuts:
            if c['ref'] != ref['file']:
                continue
            probs,_ = training.transition(c)
            nearest += int(max(probs,key=probs.get) == c['label'])
            baseline += int(majority == c['label'])
            n += 1
        for a,b in zip(ref['cuts'],ref['cuts'][1:]):
            pairs += 1
            repeats += a['label']==b['label']
    assert n == len(complete.cuts)
    print(dict(refs=len(refs),cuts=n,majority_correct=baseline,knn_correct=nearest,
               adjacent_pairs=pairs,same_label=repeats))


if __name__ == '__main__':
    with tempfile.TemporaryDirectory() as folder:
        os.environ['EDITOR_DATA']=folder
        from editor_ai import RefDB
        measure(RefDB)
