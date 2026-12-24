from dataclasses import replace,asdict
from records import LABELS,read,reconcile,working_capital
from datetime import date

def correct(f,metric,amount,basis,currency,unit,end,start,style):
    if metric not in LABELS[f.statement]: raise ValueError('Choose a metric for this statement.')
    doc=dict(id=f.document,entity=f.entity,statement=f.statement,basis=basis,currency=currency,
             unit=unit,section=f.section,start=start or None,end=end,number_style=style,
             rows=[[f.location,LABELS[f.statement][metric][0],amount]])
    candidate=read(doc)[0]
    if candidate.status!='mapped': raise ValueError(candidate.reason)
    return candidate

def resolve(original,changes):
    active=[changes.get(i,f) for i,f in enumerate(original) if changes.get(i,f) is not None]
    current=reconcile(active)
    # If the reviewer rejects one of two conflicting originals, require
    # explicit confirmation of the retained amount before calculating.
    return current

def summary(facts):
    rows=[]
    for entity,basis,currency,end in sorted({(f.entity,f.basis,f.currency,f.end) for f in facts if f.statement=='BS'}):
        group=[f for f in facts if (f.entity,f.basis,f.currency,f.end)==(entity,basis,currency,end) and f.statement=='BS']
        good={f.metric:f.value for f in reconcile(group) if f.status=='mapped'}
        wc=working_capital(group)
        ratio=None if wc is None or not good['current_liabilities'] else good['current_assets']/good['current_liabilities']
        rows.append(dict(entity=entity,basis=basis,currency=currency,end=end,working_capital=wc,current_ratio=ratio))
    return rows

def export(original,changes):
    facts=resolve(original,changes)
    return dict(original=[asdict(f) for f in original],
                decisions=[dict(index=i,action='exclude' if v is None else 'confirm',record=asdict(v) if v else None)
                           for i,v in changes.items()],current=[asdict(f) for f in facts],summary=summary(facts))
