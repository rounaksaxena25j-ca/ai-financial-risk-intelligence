from html import escape
from reporting import fmt
STYLE="""<style>
[data-testid="stMainBlockContainer"]{max-width:1240px;padding:3.5rem 2rem 5rem}
[data-testid="stMetric"]{background:white;border:1px solid #d9e3e7;border-radius:14px;padding:13px 18px}
[data-testid="stMetricValue"]{font-size:1.6rem}
.stTabs [role="tablist"]{gap:20px}
.stTabs [role="tab"] p{font-size:15px;font-weight:600}
.finhero{background:#102e41;padding:26px 30px 22px;border-radius:18px;color:#fff}
.finhero .overline{letter-spacing:2px;font-size:12px;font-weight:700;color:#91dfca}
.finhero .name{font-size:clamp(24px,3vw,36px);line-height:1.2;font-weight:650;margin:10px 0 5px;overflow-wrap:anywhere}
.finhero .sub{color:#c2d5e1;font-size:14px}
.facts{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:16px;margin-top:24px}
.facts div{border-top:1px solid #496475;padding-top:12px}
.facts small{display:block;color:#cee0e6}
.facts b{display:block;font-size:clamp(15px,1.75vw,24px);overflow-wrap:anywhere;font-variant-numeric:tabular-nums}
@media(max-width:750px){.facts{grid-template-columns:repeat(2,minmax(0,1fr))}.finhero{padding:18px}
[data-testid="stMainBlockContainer"]{padding:3.4rem 1rem 4rem}}
</style>"""
def header(ctx,rows,demo):
    end,v=rows[-1]
    items=[('revenue','Revenue'),('net_income','Net income'),('operating_cash_flow','Operating cash flow'),('current_ratio','Current ratio')]
    if v.get('revenue') is None:
        items=[('current_assets','Current assets'),('current_liabilities','Current liabilities'),('working_capital','Working capital'),('current_ratio','Current ratio')]
    label='INTERVIEW DEMO  /  SYNTHETIC DATA' if demo else 'FINANCIAL REVIEW  /  HISTORICAL'
    parts=''.join(f'<div><small>{name}</small><b>{fmt(v.get(k),k)}</b></div>' for k,name in items)
    return f'<div class="finhero"><div class="overline">{label}</div><div class="name">{escape(ctx[0])}</div><div class="sub">{escape(ctx[1].title())} &nbsp; / &nbsp; {escape(end)} &nbsp; / &nbsp; {escape(ctx[2])} in single units</div><div class="facts">{parts}</div></div>'
