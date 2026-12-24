from hashlib import sha256
from itertools import islice
import streamlit as st
from diligence import support_rows,compare,bridges,METRICS,ref
from records import SCALE,number

SAMPLE=b"""Inventory schedule,Amount
Raw materials,22
Finished goods,17
Total inventory,39
"""

def panel(data,name,facts,token,demo):
    if st.session_state.get('evidence_key')!=token:
        st.session_state.update(evidence_key=token,evidence={},adjustments={},bridge_key=None)
    evidence=st.session_state.evidence
    adjustments=st.session_state.adjustments
    revision=st.session_state.revision
    if st.session_state.bridge_key!=(token,revision):
        st.session_state.cash_checks=bridges(data,name,facts)
        st.session_state.bridge_key=(token,revision)
    cash=st.session_state.cash_checks
    st.subheader('Profit to operating cash')
    st.caption('Signed source rows between starting profit and net operating cash. Subtotals are checked separately. A zero difference checks arithmetic only.')
    if not cash: st.info('Provide an Excel or CSV cash flow statement with confirmed starting profit and net operating cash in the same column.')
    for x in cash:
        result='Incomplete' if x['residual'] is None else f"Difference {x['residual']:,.2f}"
        with st.expander(f"{x['end']} · {x['basis']} · {x['currency']} · {result}"):
            st.text(x['source']+' / '+x['sheet'])
            if x['issues']: st.warning(' · '.join(x['issues']))
            st.write({k:str(x[k]) for k in ['opening','rebuilt','reported','residual']})
            st.dataframe(x['lines'],hide_index=True)
    st.subheader('Supporting documents')
    st.caption('Compare a statement amount with a comparable total from an inventory schedule, receivables ageing, payables ledger, cash reconciliation or note. A single bank balance may cover only part of cash.')
    if demo:
        st.info('Synthetic example. The standalone inventory schedule for 31 March 2025 totals ₹39 lakh. The balance sheet shows ₹41 lakh.')
        if st.button('Compare sample inventory',key='sample'+token):
            try:
                loc,label,amount=list(support_rows(SAMPLE,'inventory.csv'))[-1]
                evidence['sample']=compare(facts,'inventory','Illustrative company','standalone','INR','2025-03-31',None,'lakh',amount,'IN','Synthetic inventory.csv / '+loc,True)
            except ValueError as ex: st.warning(str(ex))
        st.download_button('Sample inventory schedule',SAMPLE,'inventory.csv','text/csv')
    doc=st.file_uploader('Supporting file · Upload one at a time',type=['xlsx','xls','csv','pdf'],key='support'+token)
    eligible=[f for f in facts if f.status=='mapped' and f.metric in METRICS]
    if doc and eligible:
        blob=doc.getvalue()
        sid=token+sha256(blob+doc.name.encode()).hexdigest()
        try:
            choices=list(islice(support_rows(blob,doc.name),5001))
        except Exception as ex:
            st.warning('Unable to read evidence. '+str(ex)[:120])
            choices=[]
        if len(choices)>5000:
            st.warning('Narrow the evidence to 5,000 numeric entries or fewer.')
            choices=[]
        if choices:
            idx=st.selectbox('Statement amount',range(len(eligible)),format_func=lambda i:f'{eligible[i].metric} · {eligible[i].end} · {eligible[i].basis} · {eligible[i].currency} · {ref(eligible[i])}',key=sid+'fact')
            f=eligible[idx]
            rid=st.selectbox('Supporting cell or PDF line',range(len(choices)),format_func=lambda i:' · '.join(choices[i]),key=sid+'line')
            loc,label,raw=choices[rid]
            st.text(label)
            prefix=sid+str((idx,rid,revision))
            with st.form('review'+prefix):
                amount=st.text_input('Amount shown in the source',raw)
                unit=st.selectbox('Source scale',['']+list(SCALE))
                style=st.selectbox('Number format',['IN','US','EU'])
                st.text(f'{f.entity} | {f.basis} | {f.currency} | {f.start or "As at"} – {f.end}')
                confirmed=st.checkbox('I verified this amount, period, currency, company, reporting basis and full coverage against the supporting file.')
                submit=st.form_submit_button('Compare with statement')
            if submit:
                try:
                    if raw and amount!=raw: raise ValueError('Select the exact spreadsheet cell. Only PDF amounts require transcription.')
                    if not raw and amount.strip() not in label.split(): raise ValueError('Enter the exact amount visible on the PDF line.')
                    result=compare(facts,f.metric,f.entity,f.basis,f.currency,f.end,f.start,unit,amount,style,doc.name+' / '+loc,confirmed)
                    result.update(source_label=label,file_digest=sha256(blob).hexdigest())
                    evidence[sid+repr((rid,ref(f)))]=result
                except ValueError as exc: st.warning(str(exc))
        else: st.info('No usable numeric entries. Supply a smaller text PDF or tabular schedule.')
    elif doc: st.warning('Confirm at least one comparable statement amount first.')
    st.caption('Difference = supporting amount less reported amount, in single currency units. Coverage is confirmed by the reviewer.')
    for k,r in list(evidence.items()):
        msg=f"{r['metric']} · {r['end']} · {r['currency']} · support {r['support']:,.2f} · reported {r['reported']:,.2f} · difference {r['difference']:,.2f}"
        if r['difference']: st.warning(msg)
        else: st.success(msg)
        st.text(r['source']+' ↔ '+' / '.join(r['statement']))
        if st.button('Remove comparison',key='remove'+k):
            del evidence[k]
            st.rerun()
    st.subheader('Proposed earnings adjustments')
    st.caption('Record a proposal with evidence and tax treatment. It does not change reported profit, EBITDA or valuation.')
    profits=[x for x in eligible if x.metric=='net_income']
    if profits:
        with st.form('adj'+token+str(revision)):
            i=st.selectbox('Reported profit',range(len(profits)),format_func=lambda i:f'{profits[i].end} · {profits[i].basis} · {profits[i].currency} · {ref(profits[i])}')
            reason=st.text_input('Reason for proposed adjustment')
            src=st.text_input('Evidence file and page or cell')
            change=st.text_input('Signed pre-tax adjustment in single currency units')
            tax=st.text_input('Signed tax effect on profit in single currency units')
            treatment=st.text_input('Tax treatment and supporting basis')
            if st.form_submit_button('Record proposal'):
                try:
                    p=profits[i]
                    delta=number(change,'US')
                    effect=number(tax,'US')
                    if None in (delta,effect) or not all(x.strip() for x in [reason,src,treatment]): raise ValueError('Complete the amounts, evidence and tax treatment.')
                    adjustments[(ref(p),src,reason)]=dict(statement=ref(p),period=p.end,basis=p.basis,currency=p.currency,reason=reason,evidence=src,pretax=delta,tax_effect=effect,tax_treatment=treatment,after_tax_effect=delta+effect)
                except ValueError as exc: st.warning(str(exc))
    for i,(k,item) in enumerate(list(adjustments.items())):
        st.json({a:str(b) for a,b in item.items()})
        if st.button('Remove proposal',key='rmadj'+str(i)):
            del adjustments[k]
            st.rerun()
    return dict(cash_checks=cash,comparisons=list(evidence.values()),proposals=list(adjustments.values()))
