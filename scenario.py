"""Illustrative annual end-of-year FCFF model. Rates are in percentage points."""
from decimal import Decimal as D
from datetime import date

def valuation(flows,rate,growth,debt,cash):
    if not flows or any(x is None or not x.is_finite() for x in [*flows,rate,growth,debt,cash]):
        raise ValueError('Complete all amounts and rates.')
    if rate<=growth or rate<=0 or growth<=-100 or flows[-1]<=0 or min(debt,cash)<0:
        raise ValueError('Use a positive discount rate above growth, growth above −100%, a positive final cash flow and nonnegative debt and cash.')
    r,g=rate/100,growth/100
    explicit=sum(flow/(1+r)**i for i,flow in enumerate(flows,1))
    terminal=flows[-1]*(1+g)/(r-g)/(1+r)**len(flows)
    return dict(explicit=explicit,terminal=terminal,enterprise=explicit+terminal,
                net_debt=debt-cash,equity=explicit+terminal-debt+cash)

def show(st,ctx,rows,token,demo=False):
    st.subheader('Illustrative valuation')
    st.caption('Optional hypothetical scenario. Historical amounts are unchanged. Use single currency units.')
    if not st.checkbox('Enable a hypothetical discounted cash flow scenario',key='enable'+token+str(ctx)): return
    if st.radio('Method',['FCFF margin','Linked statements'],horizontal=True)=='Linked statements':
        from linked import show_linked
        return show_linked(st,ctx,rows,token,demo)
    end,v=rows[-1]
    revenue=v.get('revenue')
    if revenue is None or revenue<=0:
        st.warning('A positive annual revenue figure for the latest period is required.')
        return
    st.write(f'Valuation at {end} · {ctx[0]} · {ctx[1]} · {ctx[2]} · Starting revenue {revenue:,.2f}')
    st.caption('Three annual periods with constant revenue growth and free cash flow to the firm (FCFF) margin. Enter assumptions as percentages, e.g. 10 for 10%.')
    with st.form('scenario'+token+str(ctx)+str(rows)):
        src=st.text_input('Assumption source or rationale')
        values=[]
        for pair in [('Revenue growth (%)','FCFF margin (%)'),('Discount rate / WACC (%)','Perpetual growth (%)'),('Interest-bearing debt','Available cash')]:
            for col,label in zip(st.columns(2),pair):
                values.append(col.text_input(label))
        submit=st.form_submit_button('Calculate scenario')
    cache='simple'+token+str(ctx)
    if not submit: return st.session_state.get(cache)
    st.session_state.pop(cache,None)
    if not src.strip() or not all(x.strip() for x in values):
        st.error('Provide all six inputs and their rationale.');return
    try:
        growth,margin,wacc,g,debt,cash=map(D,values)
        if not all(x.is_finite() and abs(x)<D('1e20') for x in (growth,margin,wacc,g,debt,cash)) or growth<=-100:
            raise ValueError('Check input ranges.')
        rev=[revenue*(1+growth/100)**j for j in range(1,4)]
        flows=[v*margin/100 for v in rev]
        out=valuation(flows,wacc,g,debt,cash)
    except ArithmeticError:
        st.error('Use plain decimal numbers.');return
    except ValueError as exc:
        st.error(str(exc));return
    st.text('Hypothetical assumptions · '+src)
    st.table([dict(Year=i,Revenue=f'{r:,.2f}',FCFF=f'{f:,.2f}') for i,(r,f) in enumerate(zip(rev,flows),1)])
    names=['PV of annual FCFF','PV of terminal value','Enterprise value','Less net debt','Illustrative equity value']
    st.table([{'Bridge':k,ctx[2]:f'{v:,.2f}'} for k,v in zip(names,out.values())])
    st.write('Equity sensitivity · WACC by perpetual growth')
    grid=[]
    for rate in (wacc-1,wacc,wacc+1):
        line={'WACC':str(rate)+'%'}
        for pg in (g-1,g,g+1):
            try: line[str(pg)+'%']=format(valuation(flows,rate,pg,debt,cash)['equity'],',.2f')
            except ValueError: line[str(pg)+'%']='Invalid'
        grid.append(line)
    st.table(grid)
    st.caption('Cash flows are discounted at each year-end. Terminal value equals final FCFF × (1 + growth) ÷ (WACC − growth). Equity assumes debt and cash are the only adjustments. Recalculate after editing inputs.')

    report=dict(valuation=out,sensitivity=[{'WACC':r,**{str(pg)+'%':valuation(flows,r,pg,debt,cash)['equity'] if r>0 and r>pg and pg>-100 else None for pg in (g-1,g,g+1)}} for r in (wacc-1,wacc,wacc+1)],
        assumptions=dict(zip(['Sales growth','FCFF margin','WACC','Perpetual growth','Debt','Cash'],[growth,margin,wacc,g,debt,cash])),rationale='Three-year FCFF margin case / '+src)
    st.session_state[cache]=report
    return report
