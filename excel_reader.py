"""Local Excel adapter. Input bytes, caller-supplied entity, and document identifier."""
from io import BytesIO
from datetime import date, datetime, timedelta
from dataclasses import asdict,replace
import re, json
from pathlib import Path
from openpyxl import load_workbook
from openpyxl.utils import get_column_letter
from records import read, reconcile, key, LABELS

LABELS['BS']['receivables'] += ['receivables','trade debtors']
LABELS['BS']['inventory'] += ['stock in trade']
LABELS['BS']['current_assets'] += ['current assets total']
LABELS['BS']['current_liabilities'] += ['current liabilities total']
LABELS['IS']['revenue'] += ['operating revenue','sales revenue']
TITLES={'BS':r'balance sheets?|statements? of financial position',
        'IS':r'income statements?|statements? of (?:profit (?:and|or|&) loss|operations|(?:comprehensive )?income)|profit and loss account',
        'CF':r'statements? of cash flows|cash flows? statements?'}

def sheets(data,name):
    if name.lower().endswith('.xls'):
        import xlrd
        b=xlrd.open_workbook(file_contents=data)
        for s in b.sheets():
            def cell(x):
                if x.ctype==xlrd.XL_CELL_DATE: return xlrd.xldate_as_datetime(x.value,b.datemode)
                if x.ctype==xlrd.XL_CELL_ERROR: return '#ERROR'
                return x.value
            yield s.name,[[cell(x) for x in s.row(i)] for i in range(s.nrows)],set()
        return
    if not name.lower().endswith('.xlsx'): raise ValueError('Expected .xls or .xlsx')
    raw=load_workbook(BytesIO(data),data_only=False,keep_links=False)
    saved=load_workbook(BytesIO(data),data_only=True,keep_links=False)
    for s in raw.worksheets:
        if s.max_row*s.max_column>2000000: raise ValueError('Worksheet too large for preview')
        formulas=set()
        def cell(x):
            if x.data_type=='f':
                formulas.add(x.coordinate)
                return saved[s.title][x.coordinate].value
            return x.value
        yield s.title,[[cell(x) for x in row] for row in s.rows],formulas

def parse_date(x):
    if isinstance(x,datetime): return x.date()
    if isinstance(x,date): return x
    if not isinstance(x,str): return
    s=re.sub(r'^(?:as (?:at|of|on)|(?:for (?:the )?)?(?:financial year|year|quarter) ended(?: on)?)\s+','',key(x))
    s=re.sub(r'^([a-z]{3})\. ',r'\1 ',s)
    for fmt in ('%Y-%m-%d','%d %B %Y','%d %b %Y','%B %d, %Y','%d-%b-%Y','%b %d, %Y'):
        try: return datetime.strptime(s,fmt).date()
        except ValueError: pass
    if re.fullmatch(r'(?:1[3-9]|2\d|3[01])/\d\d/\d{4}',s):
        try: return datetime.strptime(s,'%d/%m/%Y').date()
        except ValueError: pass

def single(items):
    return next(iter(items)) if len(items)==1 else ''

def bases(s):
    return {'standalone' if x=='separate' else x for x in re.findall(r'\b(standalone|separate|consolidated)\b',s)}

def units(s):
    s=s.replace('₹',' INR ')
    currencies={x.upper() for x in re.findall(r'\b(inr|usd|eur|gbp|cad|aud|jpy|cny|chf|sgd)\b',s.lower())}
    scales={x for x in re.findall(r'\b(crore|lakh|thousand|million|billion|unit)s?\b',s.lower())}
    return currencies,scales

def extract(data,entity,name):
    return grids(sheets(data,name),entity,name)

def grids(tables,entity,name):
    facts,issues=[],[]
    for sheet,rows,formulas in tables:
        stmt=''
        headers={}
        context=[]
        found=False
        def issue(i,msg):
            issues.append(dict(sheet=sheet,row=i,reason=msg))
        for i,row in enumerate(rows,1):
            words=[(j,key(x)) for j,x in enumerate(row) if isinstance(x,str) and x.strip()]
            text=' '.join(x for _,x in words)
            if text.endswith('[abstract]'): continue
            titles=[k for k,p in TITLES.items() if re.search(r'\b(?:'+p+r')\b',text)]
            if titles and re.search(r'\b(detail|details|parenthetical|schedule|subsidiary|disclosures?)\b',text):
                stmt=''
                headers={}
                context=[]
                issue(i,'Supporting schedule excluded from primary statements.')
                continue
            if titles:
                stmt=single(titles)
                headers={}
                context=[]
                if not stmt: issue(i,'Multiple statement types')
            if not stmt: continue
            dates={j:d for j,x in enumerate(row) if (d:=parse_date(x))}
            split=False
            if stmt!='BS' and not headers and not dates and not str(row[0] or '').strip():
                marks=[(c,t) for line in context for c,t in line if re.search(r'\bmonths ended\b',t)]
                for j,x in enumerate(row):
                    if not re.fullmatch(r'(?:19|20)\d{2}',str(x)): continue
                    heading=next((t for c,t in reversed(marks) if c<=j),'')
                    part=re.fullmatch(r'(?:twelve|12) months ended ([a-z]+ \d{1,2},)',heading)
                    if part:
                        d=parse_date(part[1]+' '+str(x))
                        if d: dates[j]=d
                split=bool(dates)
            if split or (dates and not any(isinstance(x,(int,float)) for x in row)):
                headers={}
                block=context+[words]
                meta=' '.join(x for line in block for _,x in line)
                cur,scale=units(meta)
                for j,end in dates.items():
                    basis=single(bases(meta))
                    for line in block:
                        marks=[(c,single(bases(x))) for c,x in line if bases(x)]
                        if len(marks)>1 or (marks and dates.get(marks[0][0])):
                            basis=next((v for c,v in reversed(marks) if c<=j),'')
                    start=None
                    annual=re.search(r'\b(?:year|12 months|twelve months) ended\b',meta)
                    mixed=re.search(r'quarter|interim|\b(?!12 |twelve )\w+ months\b',meta)
                    if stmt!='BS' and (split or (annual and not mixed)):
                        try: start=(end.replace(year=end.year-1)+timedelta(days=1)).isoformat()
                        except ValueError: start=date(end.year-1,3,1).isoformat()
                    headers[j]=dict(id=name,entity=entity,statement=stmt,basis=basis,
                        currency=single(cur),unit=single(scale),start=start,end=end.isoformat(),
                        number_style='IN' if cur=={'INR'} else 'US',section=sheet)
                continue
            if headers and any(re.fullmatch(r'(?:fy[ ]?)?(?:19|20)\d{2}(?:[-/]\d{2,4})?',key(str(row[j]))) for j in headers):
                left=' '.join(x for c,x in words if c<min(headers))
                if left in ('','year','period','particulars','description','line','item','label','financial year'):
                    issue(i,'Year-only header. Confirm the reporting date.')
                    headers={}
                    context=[]
            if not headers:
                context.append(words)
                continue
            if bases(text) or any(units(text)):
                issue(i,'Reporting context changed. Check the next block.')
                headers={}
                context=[words]
                continue
            labels=[(c,x.strip()) for c,x in enumerate(row[:min(headers)]) if isinstance(x,str) and x.strip()]
            if not labels: continue
            known={key(n) for names in LABELS[stmt].values() for n in names}
            matches=[(c,x) for c,x in labels if key(x) in known]
            if not matches and all(row[j] in ('',None) for j in headers): continue
            col,label=(matches or labels)[0]
            if stmt=='IS' and re.search(r'^(?:weighted average shares|earnings per share|net income per share|basic net income per share)',key(label)):
                issue(i,'End of primary earnings block. Later per-share and segment disclosures excluded.')
                stmt=''
                headers={}
                continue
            if key(label).rstrip(':') in ('current assets','current liabilities','revenues','revenue') and all(
                row[j] is None or not str(row[j]).strip() for j in headers):
                issue(i,'Empty section heading or missing subtotal. Check the explicit total.')
                continue
            for j,doc in headers.items():
                loc=get_column_letter(j+1)+str(i)
                raw='' if row[j] is None else str(row[j])
                f=read(dict(doc,rows=[[loc,label,raw]]))[0]
                if isinstance(row[j],str) and doc['currency'] not in ('INR','USD','GBP') and re.search(r'[.,]',raw):
                    f=replace(f,status='review',value=None,reason='Check text number separators')
                if loc in formulas or len(matches)>1:
                    f=replace(f,status='review',reason='Verify formula result' if loc in formulas else 'Multiple labels')
                facts.append(f)
                found=True
        if not found: issue(0,'No supported table located. Check titles and dates.')
    facts=reconcile(facts)
    issues.extend(dict(sheet=f.section,cell=f.location,reason=f.reason) for f in facts if f.status!='mapped')
    return facts,issues

if __name__=='__main__':
    import argparse
    parser=argparse.ArgumentParser()
    parser.add_argument('workbook',type=Path)
    parser.add_argument('--entity',required=True)
    args=parser.parse_args()
    facts,issues=extract(args.workbook.read_bytes(),args.entity,args.workbook.name)
    print(json.dumps(dict(facts=[asdict(f) for f in facts],issues=issues),default=str,ensure_ascii=False,indent=2))
