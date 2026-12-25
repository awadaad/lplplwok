"""Honest selected-window identity diagnostics, independent of eligibility.

A permissive montage decision or a dominant-face cluster is not evidence
of a named identity. A bound-reference match is still sampled source-window
observations, not a guarantee of every displayed face.
"""
import math
from numbers import Integral


def selected_checks(plan, analyses, requested_subject, reference, strict_check):
    """Report actual selected plan windows without changing any shot."""
    name=str(requested_subject or '').strip()
    bound=bool(isinstance(reference,dict) and reference.get('entity_bound') is True)
    rows=[];subjects=matched=context=cards=0
    subject_seconds=matched_seconds=0.
    for p in plan:
        row=dict(status='not_requested',observed_share=None)
        if p.get('card'):
            cards+=1;rows.append(dict(row,status='card'));continue
        idx=p.get('src')
        an=analyses[int(idx)] if isinstance(idx,Integral) and not isinstance(idx,bool) and 0<=idx<len(analyses) else {}
        if an.get('broll'):
            context+=1;rows.append(dict(row,status='context'));continue
        if not name:
            rows.append(row);continue
        subjects+=1
        try:dur=float(p.get('dur',0))
        except (ValueError,TypeError,OverflowError):dur=0.
        dur=dur if math.isfinite(dur) and dur>0 else 0.
        subject_seconds+=dur
        row['status']='unverified'
        # The gallery must be bound to the requested subject AND the same
        # analyzed source must contain actual reference-bound observations.
        # Do not let own footage/no-reference eligibility bypass this check.
        if bound and an.get('id_ref') is True and an.get('main') is not None:
            try:
                strict=dict(an,person_mode=True,own_footage=False,needs_id=True)
                ok,share=strict_check(strict,float(p['s']),float(p['s'])+float(p['span']))
                share=float(share)
                if math.isfinite(share) and 0.<=share<=1.:
                    row['observed_share']=round(share,4)
                    if ok and share>=.6:
                        row['status']='reference_match';matched+=1;matched_seconds+=dur
            except (TypeError,ValueError,KeyError,IndexError,ArithmeticError):
                pass
        rows.append(row)
    if not name:return None,rows
    status=('reference_match' if subjects>0 and matched==subjects else 'partial' if matched else 'unverified')
    return dict(status=status,requested_subject=name,reference_bound=bound,
                scope='selected source-window observations; not proof of every displayed face',
                subject_shots=subjects,reference_match_shots=matched,unverified_shots=subjects-matched,
                context_shots=context,card_shots=cards,
                subject_window_output_seconds=round(subject_seconds,3),
                reference_matched_window_output_seconds=round(matched_seconds,3)),rows


def sheet_label(row):
    status=row.get('status')
    if status=='reference_match':return f"REF MATCH BINS {row['observed_share']:.0%}"
    if status=='unverified':return 'SUBJECT UNVERIFIED'
    if status=='context':return 'CONTEXT / NOT MATCHED'
    return ''


def delivery_notice(identity):
    if not isinstance(identity,dict) or not identity:return []
    selected=identity.get('selected')
    if not isinstance(selected,dict):
        return ['⚠️ Selected-window subject identity evidence was not recorded. Draft title and hashtags refer to the requested subject, not a verified identity.']
    n=selected.get('subject_shots',0);matched=selected.get('reference_match_shots',0);context=selected.get('context_shots',0)
    if (selected.get('status')=='reference_match' and type(n) is int and type(matched) is int
            and n>0 and matched==n and selected.get('reference_bound') is True and identity.get('verified') is not False):
        return [f'🪪 Local bound-reference match: {matched}/{n} selected subject windows passed; {context} contextual insert(s). Sampled evidence, not an identity guarantee.']
    return [f'⚠️ Requested subject not fully verified: {matched}/{n} selected subject windows passed the local bound-reference check; {context} contextual insert(s). Draft title and hashtags refer to the request, not confirmed identity.']


def sheet_caption(identity):
    text='🧾 Sampled shot midpoints (time · source · reference check)'
    if not isinstance(identity,dict) or not identity:return text
    selected=identity.get('selected')
    if not isinstance(selected,dict):
        return text+'\n⚠️ Legacy sheet identity labels are not reliable proof: selected-window checks were not recorded.'
    return text+(f"\n🪪 Selected subject windows: {selected.get('reference_match_shots',0)}/{selected.get('subject_shots',0)} "
                 f"passed the local bound-reference check; {selected.get('unverified_shots',0)} unverified; "
                 f"{selected.get('context_shots',0)} contextual. Labels describe sampled source-window observations, not identity proof.")
