from io import BytesIO
from decimal import Decimal as D
from reportlab.pdfgen.canvas import Canvas
from reportlab.lib.pagesizes import A4
from reportlab.lib.colors import HexColor
from reportlab.pdfbase.pdfmetrics import stringWidth
from history import bridge

navy='#102D40'
teal='#06665E'
grey='#486074'
pale='#EEF5F6'
def fmt(n,k=''):
    if n is None: return 'Unavailable'
    if k=='net_margin': return f'{n:.2%}'
    if k in ('current_ratio','cash_conversion'): return f'{n:.2f}x'
    return f'{n:,.2f}'

def pdf_report(ctx,rows,facts,pending,decisions,issues,evidence,demo=False,scenario=None):
    entity,basis,currency=ctx
    buf=BytesIO()
    c=Canvas(buf,pagesize=A4)
    c.setTitle('Financial review | '+entity)
    def label(x,y,s,size=10,color=navy,bold=False,right=False,width=510):
        font='Helvetica-Bold' if bold else 'Helvetica'
        s=' '.join(str(s).split()).encode('cp1252','replace').decode('cp1252')
        while size>7 and stringWidth(s,font,size)>width: size-=.5
        if stringWidth(s,font,size)>width:
            while s and stringWidth(s+'...',font,size)>width: s=s[:-1]
            s+='...'
        c.setFillColor(HexColor(color))
        c.setFont(font,size)
        (c.drawRightString if right else c.drawString)(x,y,s)
    def box(x,y,w,h,col):
        c.setFillColor(HexColor(col));c.rect(x,y,w,h,fill=1,stroke=0)
    def heading(title,sub):
        box(0,719,596,124,navy)
        label(38,806,'FINANCIAL REVIEW    /    '+('SYNTHETIC CASE' if demo else 'REVIEW COPY'),10,'#9BE6D4',True)
        label(38,765,title,25,'#ffffff',True)
        label(38,739,sub,10,'#DAE7EB')
        label(38,28,'Illustrative case' if demo else 'For review only',9,grey)
        label(557,28,f'{currency}    /    {c.getPageNumber():02}',9,grey,True,True)
    def table(y,headers,body,step=23):
        n=len(headers)-1
        w=min(155,322/n)
        for i,line in enumerate([headers]+body):
            if i==0 or i%2==0: box(38,y-6,519,step,navy if not i else pale)
            for j,s in enumerate(line):
                label(46 if not j else 549-(n-j)*w,y,s,9,'#FFFFFF' if i==0 else navy,i==0,j>0,500-w*n if j==0 else w-7)
            y-=step
        return y
    def title(y,s): label(38,y,s,14,teal,True)
    points=rows[-2:]
    end,v=points[-1]
    heading(entity,f'{basis.title()}   /   Through {end}   /   {currency} in single units   /   Latest two available periods')
    title(683,'Financial highlights')
    metrics=[('revenue','Revenue'),('operating_profit','Operating profit'),('pbt','Profit before tax'),('net_income','Net income'),('net_margin','Net margin'),('operating_cash_flow','Operating cash flow'),('cash_profit_gap','Operating cash flow less net income'),('ebitda_proxy','EBITDA proxy excluding other income'),('current_assets','Current assets'),('current_liabilities','Current liabilities'),('working_capital','Working capital'),('current_ratio','Current ratio')]
    def measures(y,fields):
        table(y,['Measure']+[d for d,_ in points],[[s]+[fmt(v.get(k),k) for _,v in points] for k,s in fields])
    measures(652,metrics)
    title(335,'Reconciliation differences')
    measures(305,[('balance_gap','Assets less liabilities and equity'),('tax_gap','Pre-tax profit less tax and net income'),('cash_start_gap','Cash flow starting profit less net income'),('operating_gap','Derived less reported operating profit')])
    label(38,180,'Zero indicates agreement. Missing or unresolved inputs can make a calculation unavailable.',9,grey)
    box(38,79,519,79,'#FFF2DC' if pending or issues else pale)
    label(49,136,f'File review    /    {pending} unresolved entries    /    {decisions} decisions    /    {issues} import notices',10,navy,True)
    label(49,114,'Amounts use mapped or confirmed entries. Review the source for omitted rows and incomplete periods.',9,grey)
    label(49,95,'EBITDA proxy = pre-tax profit + finance costs + depreciation and amortisation less other income.',9,grey)
    c.showPage()
    heading('Evidence and review',f'{entity}   /   {basis.title()}   /   {end}')
    title(684,'Selected source references')
    seen=set()
    source=[]
    for f in facts:
        if (f.entity,f.basis,f.currency,f.end)!=(*ctx,end) or f.status!='mapped' or f.metric in seen: continue
        seen.add(f.metric)
        source.append([f.metric.replace('_',' ').capitalize(),f.section+' / '+f.location,fmt(f.value)])
    table(650,['Latest period','Sheet or page / location','Base units'],source[:13],21)
    label(38,350,'Source file   /   '+(facts[0].document if facts else 'Unavailable'),9,grey)
    label(38,333,'The JSON review record preserves all source references and original labels, including non-Latin text.',9,grey)
    title(299,'Review findings')
    findings=[]
    for x in evidence.get('comparisons',[]):
        if (x['entity'],x['basis'],x['currency'])==ctx:
            findings.append(f"{x['end']}   /   {x['metric']}   /   support less statement    {fmt(x['difference'])}")
    for x in evidence.get('cash_checks',[]):
        if (x['entity'],x['basis'],x['currency'])==ctx:
            findings.append(f"{x['end']}   /   rebuilt less reported operating cash    {fmt(x['residual'])}")
    if not findings: findings=['No supporting comparison or detailed cash rebuild is available for this group.']
    for i,line in enumerate(findings[:5]): label(38,271-20*i,line,10)
    label(38,156,'Up to five checks shown. Investigate nonzero differences using the original documents.',9,grey)
    label(38,135,'Proposed adjustments are excluded from reported results. See the decision log for supporting evidence.',9,grey)
    if scenario is None: label(38,90,'Historical review only. No hypothetical scenario is included.',10,teal,True)
    c.showPage()
    if scenario:
        heading('Illustrative valuation',f'Hypothetical scenario   /   {entity}   /   {end}   /   {currency}')
        title(684,'Enterprise to equity')
        val=scenario['valuation']
        table(653,['Component','Amount'],[[s,fmt(val[k])] for k,s in [('explicit','PV of annual cash flows'),('terminal','PV of terminal value'),('enterprise','Enterprise value'),('net_debt','Less net debt'),('equity','Equity value')]])
        title(490,'Scenario assumptions')
        label(38,468,scenario['rationale'],10,grey)
        from linked import INPUTS
        for i,(k,n) in enumerate(scenario['assumptions'].items()):
            x=38+260*(i%2)
            label(x,441-18*(i//2),INPUTS.get(k,k),9,grey,width=143)
            label(x+244,441-18*(i//2),fmt(n),9,navy,True,True,99)
        label(38,284,'Rates are percentage points. Monetary inputs use single currency units.',9,grey)
        title(250,'Equity sensitivity by discount rate and perpetual growth')
        grid=scenario['sensitivity']
        table(220,list(grid[0]),[[str(row['WACC'])+'%']+[fmt(n) for n in list(row.values())[1:]] for row in grid],20)
        label(38,78,'Year-end discounting. Terminal value uses perpetual growth. Only debt and cash adjust enterprise value.',9,grey)
        label(38,60,'This hypothetical scenario is separate from historical results and does not represent a company forecast.',9,grey)
        c.showPage()
    c.save()
    return buf.getvalue()
