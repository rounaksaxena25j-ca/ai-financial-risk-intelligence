"""Five annual periods. Monetary inputs use a single reporting currency and scale."""
from decimal import Decimal as D
from datetime import date
from scenario import valuation

BASE=('revenue','total_assets','total_liabilities','total_equity')
INPUTS={'cash':'Cash available for equity bridge','debt':'Interest-bearing debt','ppe':'Net fixed assets',
        'oca':'Operating current assets excluding cash','ocl':'Operating current liabilities excluding debt',
        'retained':'Retained earnings','growth':'Annual sales growth (%)','margin':'EBIT margin (%)',
        'tax':'Tax rate (%)','rate':'Debt interest rate (%)','da':'Depreciation / revenue (%)',
        'capex':'Capital spending / revenue (%)','payout':'Dividend payout (%)','wacc':'WACC (%)','g':'Perpetual growth (%)'}
SAMPLE=dict(zip(INPUTS,map(D,[2500000,5000000,10000000,13000000,6200000,8000000,6,13,25,8,3,5,20,11,3])))
def project(end,h,a):
    date.fromisoformat(end)
    if any(h.get(k) is None for k in BASE) or any(a.get(k) is None for k in INPUTS):
        raise ValueError('Complete the opening statement totals and all assumptions.')
    if any(not isinstance(v,D) or not v.is_finite() or abs(v)>D('1e20') for v in [*(h[k] for k in BASE),*a.values()]):
        raise ValueError('Use finite decimal amounts and rates.')
    sales,assets,liabs,equity=[h[k] for k in BASE]
    if sales<=0 or assets!=liabs+equity: raise ValueError('Opening revenue must be positive and the balance sheet must balance.')
    cash,debt,ppe,oca,ocl,re=[a[k] for k in ('cash','debt','ppe','oca','ocl','retained')]
    other_a=assets-cash-ppe-oca
    other_l=liabs-debt-ocl
    capital=equity-re
    if min(cash,debt,ppe,oca,ocl,other_a,other_l)<0:
        raise ValueError('Opening components must be nonnegative and fit within statement totals.')
    if h.get('current_assets') is not None and cash+oca>h['current_assets']:
        raise ValueError('Cash and operating assets exceed reported current assets.')
    if h.get('current_liabilities') is not None and ocl>h['current_liabilities']:
        raise ValueError('Operating liabilities exceed reported current liabilities.')
    if any(not 0<=a[k]<=100 for k in ('tax','rate','da','capex','payout')) or not -100<a['growth']<=100 or not -100<=a['margin']<=100:
        raise ValueError('Check percentages. Growth must exceed −100%.')
    if not 0<a['wacc']<=100 or not -100<a['g']<a['wacc']:
        raise ValueError('Use a positive WACC up to 100% and perpetual growth above −100% and below WACC.')
    periods=[]
    for year in range(1,6):
        growth=1+a['growth']/100
        sales*=growth
        ebit=sales*a['margin']/100
        interest=debt*a['rate']/100
        tax=max(0,ebit-interest)*a['tax']/100
        profit=ebit-interest-tax
        dep=sales*a['da']/100
        spend=sales*a['capex']/100
        delta=(oca-ocl)*(growth-1)
        dividends=max(profit,0)*a['payout']/100
        operations=profit+dep-delta
        fcff=ebit-max(0,ebit)*a['tax']/100+dep-spend-delta
        old_cash,old_re=cash,re
        cash+=operations-spend-dividends
        re+=profit-dividends
        ppe+=spend-dep
        oca*=growth
        ocl*=growth
        assets=cash+ppe+oca+other_a
        liabs=debt+ocl+other_l
        equity=capital+re
        if cash<0 or ppe<0: raise ValueError(f'Year {year} has a funding gap or negative fixed assets. Review spending and funding.')
        row=dict(year=year,revenue=sales,ebit=ebit,interest=interest,tax=tax,profit=profit,
                 depreciation=dep,working_capital_change=delta,operating_cash=operations,capex=spend,
                 dividends=dividends,fcff=fcff,cash=cash,operating_assets=oca,ppe=ppe,other_assets=other_a,
                 assets=assets,debt=debt,operating_liabilities=ocl,other_liabilities=other_l,liabilities=liabs,
                 retained=re,other_equity=capital,equity=equity,
                 balance_gap=assets-liabs-equity,cash_gap=cash-old_cash-operations+spend+dividends,
                 retained_gap=equity-capital-old_re-profit+dividends)
        if any(abs(row[k])>D('0.00001') for k in ('balance_gap','cash_gap','retained_gap')):
            raise ValueError('Statement checks failed.')
        periods.append(row)
    flows=[r['fcff'] for r in periods]
    out=valuation(flows,a['wacc'],a['g'],debt,a['cash'])
    grid=[]
    for dr in range(-2,3):
        rate=a['wacc']+dr
        line={'WACC':rate}
        for dg in range(-2,3):
            g=a['g']+dg
            try: line[str(g)+'%']=valuation(flows,rate,g,debt,a['cash'])['equity']
            except ValueError: line[str(g)+'%']=None
        grid.append(line)
    return dict(date=end,opening={k:h[k] for k in BASE},assumptions=a,periods=periods,valuation=out,sensitivity=grid)

def show_linked(st,ctx,rows,token,demo):
    import json
    end,h=rows[-1]
    missing=[k for k in BASE if h.get(k) is None]
    if missing:
        st.info('Confirm the following latest-year figures first — '+', '.join(missing))
        return
    st.write(f'{ctx[0]} · {ctx[1]} · {ctx[2]} · Valuation at {end}')
    st.caption('Annual periods. Use single currency units. Operating current balances scale with sales. Other balances and debt stay fixed. No loss tax benefits, new financing or cash interest.')
    st.write({k.replace('_',' ').title():f'{h[k]:,.2f}' for k in BASE})
    sample=demo and st.checkbox('Load fictional assumptions for this demo only')
    with st.form('linked'+token+str(ctx)+str(sample)+str(h)):
        src=st.text_input('Source of opening components and assumptions','Synthetic illustration' if sample else '')
        cols=st.columns(3)
        text={k:cols[i%3].text_input(label,str(SAMPLE[k]) if sample else '') for i,(k,label) in enumerate(INPUTS.items())}
        go=st.form_submit_button('Run five-year model')
    cache='five'+token+str(ctx)+str(sample)
    if not go: return st.session_state.get(cache)
    st.session_state.pop(cache,None)
    if not src.strip() or not all(s.strip() for s in text.values()):
        st.warning('Complete each input and provide the source.');return
    try: report=project(end,h,{k:D(s) for k,s in text.items()})
    except (ArithmeticError,ValueError) as exc:
        st.error(str(exc) if isinstance(exc,ValueError) else 'Use plain decimal numbers.');return
    report.update(group=ctx,rationale=src)
    st.caption('Hypothetical scenario. Recalculate after edits. The historical statements are unchanged.')
    out=report['valuation']
    st.metric('Illustrative equity value',f"{ctx[2]} {out['equity']:,.2f}")
    st.table([{'Bridge':label,'Amount':f'{v:,.2f}'} for label,v in zip(['PV of annual FCFF','PV of terminal value','Enterprise value','Less net debt','Equity value'],out.values())])
    for name,keys in [('Income statement','revenue ebit interest tax profit'),('Cash flow and valuation','depreciation working_capital_change operating_cash capex dividends fcff'),('Balance sheet','cash operating_assets ppe other_assets assets debt operating_liabilities other_liabilities liabilities retained other_equity equity'),('Checks','balance_gap cash_gap retained_gap')]:
        st.subheader(name)
        st.table([{'Measure':k.replace('_',' ').title(),**{f"Year {r['year']}":f'{r[k]:,.2f}' for r in report['periods']}} for k in keys.split()])
    st.subheader('Equity sensitivity · WACC by perpetual growth')
    st.table([{k:(str(v)+'%' if k=='WACC' else 'Invalid' if v is None else f'{v:,.2f}') for k,v in row.items()} for row in report['sensitivity']])
    st.caption('Year-end discounting. Terminal value = final FCFF × (1 + growth) ÷ (WACC − growth). Equity assumes only cash and debt adjustments.')
    st.download_button('Download scenario and inputs',json.dumps(report,default=str,indent=2),'scenario.json','application/json')

    st.session_state[cache]=report
    return report
