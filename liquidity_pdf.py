"""Review-only PDF mode for two-period reported liquidity totals."""
from datetime import datetime
from io import BytesIO
import re
import pdfplumber
from records import Fact,number

MONTH=r'(?:January|February|March|April|May|June|July|August|September|October|November|December)'
MD=MONTH+r' \d{1,2},'
YEAR=r'(?:19|20)\d{2}'
AMOUNT=r'(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?'

def periods(lines):
    for i,s in enumerate(lines[:12]):
        s=re.sub('as at |as of ','',s,flags=re.I)
        full=re.findall(MD+' '+YEAR,s,re.I)
        md=re.findall(MD,s,re.I)
        years=re.findall(YEAR,s)
        if len(full)==2 and len(md)==len(years)==2:
            pairs=full
        elif len(md)==1 and len(years)==2:
            pairs=[md[0]+' '+y for y in years]
        elif len(md) in (2,4) and not years and i+1<len(lines):
            years=re.findall(YEAR,lines[i+1])
            if len(years)!=len(md): continue
            pairs=[a+' '+b for a,b in zip(md,years)]
        else: continue
        return [datetime.strptime(x,'%B %d, %Y').date().isoformat() for x in pairs]
    return []

def liquidity(data,entity,name,pages):
    if not entity.strip() or not pages or len(pages)>8 or len(set(pages))!=len(pages):
        raise ValueError('Choose one company and one to eight distinct PDF page numbers.')
    if len(data)>10000000: raise ValueError('File exceeds 10 MB.')
    facts,issues=[],[]
    with pdfplumber.open(BytesIO(data)) as doc:
        for p in pages:
            if not 1<=p<=len(doc.pages): raise ValueError('Page outside the PDF.')
            lines=doc.pages[p-1].extract_text().splitlines()
            title=' '.join(lines[:10]).lower()
            change=('increase' in title and '(decrease)' in title) or '(b)-(a)' in title
            dates=periods([s for s in lines if s.strip().lower()!='(b)-(a)'])
            section=f'Page {p}'
            begin=len(facts)
            basis='consolidated' if 'consolidated' in title and 'standalone' not in title else ''
            if 'standalone' in title and 'consolidated' not in title: basis='standalone'
            currency='INR' if '₹ in millions' in title else 'JPY' if 'yen in millions' in title or 'millions of yen' in title else ''
            scale='million' if 'in millions' in title or 'millions of yen' in title else ''
            dual=False
            # Read only the first two dates when the first two currency
            # labels match and a different presentation pair follows.
            for idx,header in enumerate(lines[:12]):
                group=re.fullmatch(r'([A-Z]{3}) \1 ([A-Z]{3}) \2',header)
                if not group or idx<2 or group[1]==group[2]: continue
                unit_names={'KRW':'korean won','JPY':'yen','INR':'indian rupees','USD':'us dollars','EUR':'euros'}
                if group[1] not in unit_names or 'millions of '+unit_names[group[1]] not in title: continue
                primary=re.match('('+MD+') ('+MD+') ',lines[idx-2],re.I)
                years=re.findall(YEAR,lines[idx-1])
                if primary and len(years)==4:
                    dates=[datetime.strptime(m+' '+y,'%B %d, %Y').date().isoformat()
                           for m,y in zip(primary.groups(),years[:2])]
                    currency=group[1]
                    dual=True
            if (len(dates)==2 or dual) and len(set(dates[:2]))==2:
                for i,line in enumerate(lines):
                    for word in ['assets','liabilities']:
                        m=re.fullmatch(r'(total current '+word+r') (.+)',line,re.I)
                        inferred=(i+1<len(lines) and lines[i+1].lower()=='non-current '+word and
                                  any(t.lower()=='current '+word for t in lines[:i]))
                        if not m and not inferred: continue
                        tokens=(m.group(2) if m else line).split()
                        variance=False
                        if change and len(dates)==2 and len(tokens)==3:
                            try:
                                if number(tokens[1],'US')-number(tokens[0],'US')!=number(tokens[2],'US'): continue
                            except (TypeError,ValueError): continue
                            variance=True
                            tokens=tokens[:2]
                        if change and not variance: continue
                        if not all(re.fullmatch(AMOUNT,t) for t in tokens): continue
                        if len(tokens)!=(4 if dual else len(dates)) and not (len(tokens)==3 and len(dates)==2 and
                            'convenience translation' in title and currency=='INR'): continue
                        for col,(date,raw) in enumerate(zip(dates[:2],tokens[:2]),1):
                            msg='Check source, date, basis, currency and scale.'
                            if variance: msg+=' Change column reconciled and omitted.'
                            if not m: msg='Unlabelled possible subtotal. '+msg
                            if len(tokens)>2: msg+=' Translation columns omitted.'
                            facts.append(Fact(name,entity,basis,'BS',None,date,currency,scale,section,
                                f'Text line {i+1}, amount {col}',m.group(1) if m else '[unlabelled] '+line,
                                raw,'current_'+word,number(raw,'US')*1000000 if scale else None,'review',msg))
            if len(facts)==begin: issues.append(dict(sheet=section,reason='No supported two-period liquidity totals.'))
    return facts,issues
