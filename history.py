from records import reconcile
from datetime import date
from decimal import Decimal

def historical(facts):
    rows=[]
    for end in sorted({f.end for f in facts}):
        subset=reconcile([f for f in facts if f.end==end])
        if len({(f.entity,f.currency,f.basis) for f in subset})!=1:
            raise ValueError('Select one entity, currency and reporting basis.')
        values={}
        for f in subset:
            if f.status!='mapped': continue
            if f.statement!='BS':
                d=date.fromisoformat(end)
                try: begin=d.replace(year=d.year-1)
                except ValueError: begin=d.replace(year=d.year-1,day=28)
                if (date.fromisoformat(f.start)-begin).days!=1: continue
            values[f.metric]=f.value
        def combine(**terms):
            if terms.keys()<=values.keys():
                return sum(values[k]*v for k,v in terms.items())
        def ratio(a,b):
            if values.get(b) and values.get(a) is not None:
                return values[a]/values[b]
        values['balance_gap']=combine(total_assets=1,total_liabilities=-1,total_equity=-1)
        values['working_capital']=combine(current_assets=1,current_liabilities=-1)
        values['current_ratio']=ratio('current_assets','current_liabilities')
        values['cash_profit_gap']=combine(operating_cash_flow=1,net_income=-1)
        values['cash_conversion']=ratio('operating_cash_flow','net_income')
        values['net_margin']=ratio('net_income','revenue')
        values['tax_gap']=combine(pbt=1,tax_expense=-1,net_income=-1)
        values['cash_start_gap']=combine(cash_start_profit=1,net_income=-1)
        values['operating_gap']=combine(pbt=1,finance_costs=1,other_income=-1,operating_profit=-1)
        values['da_gap']=combine(da=1,cash_da=-1)
        if 'da' not in values and 'cash_da' in values and values['operating_gap']==0:
            values['da']=values['cash_da']
        if (all(values.get(k,0)>=0 for k in ('finance_costs','da')) and
            values['operating_gap'] in (0,None) and values['da_gap'] in (0,None)):
            values['ebitda_proxy']=combine(pbt=1,finance_costs=1,da=1,other_income=-1)
        if values['tax_gap'] not in (0,None):
            values['net_margin']=None
            values['ebitda_proxy']=None
        if any(values[k] not in (0,None) for k in ('cash_start_gap','tax_gap')):
            values['cash_conversion']=None
            values['cash_profit_gap']=None
        rows.append((end,values))
    return rows

def bridge(rows):
    if len(rows)<2: return None
    (_,a),(_,b)=rows[-2:]
    if any(v.get('ebitda_proxy') is None for v in [a,b]): return None
    components={k:(b[k]-a[k])*sign for k,sign in [('pbt',1),('finance_costs',1),('da',1),('other_income',-1)]}
    return dict(opening=a['ebitda_proxy'],**components,closing=b['ebitda_proxy'],
                residual=b['ebitda_proxy']-a['ebitda_proxy']-sum(components.values()))
