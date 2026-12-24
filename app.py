import streamlit as st
from hashlib import sha256
from dataclasses import asdict
import json
from importer import load
from audit import correct,resolve,export
from records import LABELS,SCALE
from demo import DEMO
from history import historical,bridge

st.set_page_config(page_title='Statement review',layout='wide')
from dashboard import STYLE,header
from reporting import pdf_report
st.markdown(STYLE,unsafe_allow_html=True)
st.markdown('**FINANCIAL STATEMENT REVIEW**')
hero=st.empty()
pages=None
mode=st.radio('Source',['Interview demo','Upload a statement'],horizontal=True)
if mode=='Interview demo':
    data,company,name=DEMO,'Illustrative company','Example.csv'
    with st.expander('Demo guide and source file'):
        st.write('In Source review, classify both obligations entries as current_liabilities. The fictional company confirms they cover all current liabilities. Then open Due diligence to compare the inventory schedule.')
        st.download_button('Download sample CSV',data,name,'text/csv')
else:
    company=st.text_input('Company name').strip()
    upload=st.file_uploader('One company per file · Trusted files only · Up to 10 MB',type=['xls','xlsx','pdf','csv'])
    if not upload or not company: st.stop()
    data,name=upload.getvalue(),upload.name
    if name.lower().endswith('.pdf'):
        method=st.radio('PDF import',['Find consolidated working capital pages','Choose pages manually','General table reader'])
        if method=='Find consolidated working capital pages':
            from discover import discover
            doc_id=sha256(data).hexdigest()
            if st.session_state.get('scan_id')!=doc_id:
                try:
                    with st.spinner('Checking statement headings and totals'):
                        found=discover(data)
                except Exception:
                    st.warning('Page search failed. Try manual selection or a text PDF.')
                    st.stop()
                st.session_state.update(scan_id=doc_id,found=found)
            pages=st.session_state.found
            if not pages or len(pages)>8:
                st.warning('No clear page selection. Choose pages manually or use the general table reader.')
                st.stop()
            st.info('Suggested PDF pages — '+', '.join(map(str,pages))+'. Check the reporting group and currency before confirming any totals.')
        elif method=='Choose pages manually':
            selected=st.text_input('PDF page numbers separated by commas')
            if not selected: st.stop()
            try: pages=[int(x.strip()) for x in selected.split(',')]
            except ValueError:
                st.warning('Use numbers separated by commas.')
                st.stop()
token=sha256(data+json.dumps([name,company,mode,pages]).encode()).hexdigest()
if st.session_state.get('token')!=token:
    try:
        from liquidity_pdf import liquidity
        facts,issues=liquidity(data,company,name,pages) if pages else load(data,company,name)
    except Exception as e:
        st.error('Unable to read this file. '+str(e)[:200])
        st.stop()
    for old in list(st.session_state):
        if old.startswith(('simple','five')): del st.session_state[old]
    st.session_state.update(token=token,original=facts,issues=issues,edits={},revision=0)
original=st.session_state.original
edits=st.session_state.edits
facts=resolve(original,edits)
structure=[i for i in st.session_state.issues if 'cell' not in i]
if structure:
    st.warning('Some sections require manual inspection. Figures may be incomplete.')
    with st.expander('Inspect import notices'):
        st.dataframe(structure,hide_index=True)
if not original:
    st.warning('No supported rows found. Check statement titles, dates and source format.')
    st.stop()
active=dict(zip([i for i,f in enumerate(original) if edits.get(i,f) is not None],facts))
pending=[i for i,f in active.items() if f.status!='mapped']
a,b,c=st.columns(3)
a.metric('Mapped entries',len(facts)-len(pending))
b.metric('Need review',len(pending))
c.metric('Excluded',len(original)-len(facts))
analysis,review,diligence,scenario,audit=st.tabs(['Overview','Source review','Due diligence','Valuation','Reports'])
with review:
    important={'current_assets','current_liabilities','revenue','net_income','operating_profit','pbt','tax_expense','operating_cash_flow','cash_start_profit','cash_da','finance_costs','other_income','da'}
    options=sorted(pending,key=lambda idx: original[idx].metric not in important)+[i for i in range(len(original)) if i not in pending]
    def describe(i):
        f=original[i]
        return f'{f.section} · {f.location} · {f.raw_label} · {f.end} · '+(active[i].status if i in active else 'excluded')
    revision=str(st.session_state.revision)
    i=st.selectbox('Entry',options,format_func=describe,key=token+revision)
    raw=original[i]
    f=active.get(i,raw)
    st.text(f'Original   {raw.raw_label}   {raw.raw_value or "blank"}   {raw.unit}   {raw.currency}')
    if f.reason: st.warning(f.reason)
    with st.form(f'entry-{token}-{revision}-{i}'):
        def pick(column,title,choices,value):
            return column.selectbox(title,choices,index=choices.index(value) if value in choices else 0)
        a,b,c=st.columns(3)
        metric=pick(a,'Metric',['']+list(LABELS[f.statement]),f.metric)
        amount=b.text_input('Amount in source units',f.raw_value)
        unit=pick(c,'Scale',['']+list(SCALE),f.unit)
        a,b,c=st.columns(3)
        currency=a.text_input('Currency code',f.currency)
        basis=pick(b,'Reporting basis',['','standalone','consolidated'],f.basis)
        style=pick(c,'Number format',['IN','US','EU'],'IN' if f.currency=='INR' else 'US')
        a,b=st.columns(2)
        end=a.text_input('Period end (YYYY-MM-DD)',f.end)
        start=b.text_input('Period start for income and cash flow',f.start or '',disabled=f.statement=='BS')
        confirm=st.form_submit_button('Confirm entry',type='primary')
        exclude=st.form_submit_button('Exclude entry')
        undo=st.form_submit_button('Restore original')
    if confirm or exclude or undo:
        try:
            if confirm: edits[i]=correct(f,metric,amount,basis,currency.strip().upper(),unit,end,start,style)
            elif exclude: edits[i]=None
            else: edits.pop(i,None)
            st.session_state.evidence_key=None
            st.session_state.revision+=1
            st.rerun()
        except ValueError as e: st.error(str(e))
    st.caption('Check source coverage before relying on totals. Changing files resets the current review.')
    st.dataframe([{**asdict(f),'value':str(f.value) if f.value is not None else ''} for f in facts],hide_index=True)
with analysis:
    contexts=sorted({(f.entity,f.basis,f.currency) for f in facts if f.status=='mapped'})
    if not contexts: st.info('Confirm at least one entry first.')
    else:
        ctx=st.selectbox('Reporting group',contexts,format_func=lambda t:' · '.join(t))
        rows=historical([f for f in facts if (f.entity,f.basis,f.currency)==ctx])
        hero.markdown(header(ctx,rows,mode=='Interview demo'),unsafe_allow_html=True)
        def fmt(k,v):
            if v is None: return 'Unavailable'
            if k=='net_margin': return f'{v:.2%}'
            if k in ('current_ratio','cash_conversion'): return f'{v:.2f}×'
            return f'{v:,.2f}'
        measures={'working_capital':'Working capital','current_ratio':'Current ratio','balance_gap':'Assets less liabilities and equity',
                  'revenue':'Revenue','operating_profit':'Operating profit','pbt':'Profit before tax',
                  'tax_expense':'Income tax expense','net_income':'Net income','net_margin':'Net margin','ebitda_proxy':'EBITDA proxy excluding other income',
                  'operating_cash_flow':'Operating cash flow','cash_profit_gap':'Operating cash flow less net income',
                  'cash_conversion':'Operating cash flow / net income'}
        st.table([{'Measure':label,**{end:fmt(k,v.get(k)) for end,v in rows}} for k,label in measures.items()])
        st.caption('Only confirmed or mapped inputs are used. Annual flows only. Missing inputs and zero denominators block affected results. A cash gap alone does not explain its cause.')
        st.subheader('Cross-checks')
        checks={'tax_gap':'Pre-tax profit less tax and net income','cash_start_gap':'Cash flow starting profit less net income',
                'operating_gap':'Pre-tax profit plus finance costs less other income and operating profit',
                'da_gap':'Income statement D&A less cash flow D&A'}
        st.table([{'Difference':label,**{end:fmt(k,v.get(k)) for end,v in rows}} for k,label in checks.items()])
        st.caption('Zero means the amounts agree at source precision. Unavailable means there is insufficient evidence for that check.')
        for end,v in rows:
            for k,label in checks.items():
                if v.get(k) not in (0,None):
                    st.warning(f'{end} · {label} differs by {v[k]:,.2f}. Related calculations withheld. Check the source rows.')
            if v.get('revenue') is not None and v.get('ebitda_proxy') is None:
                needs=[label for key,label in [('pbt','pre-tax profit'),('finance_costs','finance costs'),('other_income','other income')] if v.get(key) is None]
                if v.get('da') is None:
                    needs.append('separate depreciation and amortisation with an operating profit check')
                if needs: st.info(end+' · EBITDA unavailable. Check '+', '.join(needs)+'.')
        with st.expander('Trace earnings and cash flow to source cells'):
            st.dataframe([{'Period':f.end,'Metric':f.metric,'Sheet':f.section,'Cell':f.location,'Label':f.raw_label,
                           'Amount as entered':f.raw_value,'Scale':f.unit,'Status':f.status} for f in facts
                          if (f.entity,f.basis,f.currency)==ctx and f.statement!='BS' and f.metric!='unmapped'],hide_index=True)
        st.subheader('EBITDA reconciliation')
        st.write('Profit before tax + finance costs + depreciation and amortisation − other income. This proxy assumes positive expense amounts. A separate cash flow D&A line can be used when the operating profit check agrees. Combined lines including impairment or other items are excluded.')
        delta=bridge(rows)
        if delta:
            st.write(f'{rows[-2][0]} to {rows[-1][0]}')
            names=['Opening proxy','Change in profit before tax','Change in finance costs','Change in depreciation and amortisation','Less change in other income','Closing proxy','Arithmetic residual']
            st.table([{'Component':k,'Amount':fmt('',v)} for k,v in zip(names,delta.values())])
            st.caption('The residual checks the arithmetic of this bridge. Independent operating expense verification is still required.')
        else: st.info('Two complete periods with finance costs and depreciation shown as positive expenses are required.')
with audit:
    export_area=st.empty()
snapshot=None
with scenario:
    from scenario import show
    if contexts:
        snapshot=show(st,ctx,rows,token+str(st.session_state.revision),mode=='Interview demo')
    else: st.info('Confirm historical figures first.')
with diligence:
    from evidence_ui import panel
    st.caption('Export before changing source entries or switching files. Changes reset supporting comparisons and proposals.')
    evidence_report=panel(data,name,facts,token,mode=='Interview demo')
with export_area.container():
    report=export(original,edits)
    report['diligence']=evidence_report
    report['import_issues']=st.session_state.issues
    st.subheader('Financial review PDF')
    if contexts:
        st.caption('Latest two periods for the selected group. Includes source references and review exceptions. Only the most recent submitted scenario for this group is eligible.')
        selected=snapshot if snapshot and st.checkbox('Include the last calculated hypothetical valuation') else None
        if selected: st.text(selected['rationale'])
        doc=pdf_report(ctx,rows,facts,len(pending),len(edits),len(structure),evidence_report,mode=='Interview demo',selected)
        st.download_button('Download financial review PDF',doc,'Financial_Review.pdf','application/pdf',type='primary')
    else: st.info('Confirm statement entries before exporting a financial report.')
    st.subheader('Decision log')
    st.write('Original entries and latest decisions are preserved in this session. Download before changing files.')
    st.json(report['decisions'])
    st.download_button('Download review record',json.dumps(report,default=str,ensure_ascii=False,indent=2),'review.json','application/json')
