"""Evidence comparisons in base units and indirect cash flow checks."""
from decimal import Decimal
from collections import defaultdict
from io import BytesIO
import re
from records import SCALE,key,number,reconcile
from excel_reader import sheets
from importer import csv_grid
from openpyxl.utils import get_column_letter

METRICS={'inventory':'Inventory','receivables':'Trade receivables','payables':'Trade payables',
         'cash':'Cash and cash equivalents','current_assets':'Current assets',
         'current_liabilities':'Current liabilities','revenue':'Revenue','net_income':'Net income',
         'operating_cash_flow':'Net operating cash flow'}

def ref(f):
    return f'{f.document} / {f.section} / {f.location}'

def compare(facts,metric,entity,basis,currency,end,start,unit,raw,style,source,complete):
    if not source.strip() or not complete: raise ValueError('Confirm evidence coverage and enter a source reference.')
    if metric not in METRICS or unit not in SCALE: raise ValueError('Check metric and unit.')
    if metric in ('revenue','net_income','operating_cash_flow') and not start:
        raise ValueError('Income and cash flow comparisons need a period start.')
    amount=number(raw,style)
    if amount is None: raise ValueError('No supporting amount supplied.')
    hits=[f for f in reconcile(facts) if (f.entity,f.basis,f.currency,f.end,f.start,f.metric)==
          (entity,basis,currency,end,start or None,metric)]
    if not hits or any(f.status!='mapped' for f in hits) or len({f.value for f in hits})!=1:
        raise ValueError('No unique confirmed statement amount for this company, period, currency and reporting basis.')
    total=amount*SCALE[unit]
    diff=total-hits[0].value
    return dict(metric=metric,entity=entity,basis=basis,currency=currency,start=start,end=end,
                reported=hits[0].value,support=total,difference=diff,unit=unit,raw=raw,
                result='Difference' if diff else 'Agrees',source=source,statement=[ref(f) for f in hits])

def support_rows(data,name):
    if not data or len(data)>10000000: raise ValueError('Use a file up to 10 MB.')
    if name.lower().endswith('.pdf'):
        import pdfplumber
        with pdfplumber.open(BytesIO(data)) as doc:
            if len(doc.pages)>40: raise ValueError('Use up to 40 pages of supporting evidence.')
            for i,p in enumerate(doc.pages,1):
                for j,s in enumerate(p.extract_text().splitlines(),1):
                    if re.search(r'\d',s): yield f'Page {i} line {j}',s,''
        return
    tables=[('CSV',csv_grid(data),set())] if name.lower().endswith('.csv') else sheets(data,name)
    for title,rows,formulas in tables:
        for i,row in enumerate(rows,1):
            label=next((x for x in row if isinstance(x,str) and re.search(r'[^\d.,()\s+-]',x)),'')
            for j,x in enumerate(row,1):
                if x is None or not re.fullmatch(r'[+−\-()\d,. ]+',str(x).strip()): continue
                loc=f'{get_column_letter(j)}{i}'
                if loc in formulas: label2=str(label)+' [check formula cache]'
                else: label2=label
                yield f'{title} {loc}',str(label2)[:150],str(x).strip()

def bridges(data,name,facts):
    """Read original signed source cells. Only mapped anchors can start a check."""
    if name.lower().endswith('.pdf'): return []
    groups=defaultdict(list)
    for f in reconcile(facts):
        if f.statement=='CF' and f.status=='mapped' and f.metric in ('cash_start_profit','operating_cash_flow'):
            loc=re.fullmatch(r'([A-Z]+)(\d+)',f.location)
            if loc: groups[(f.section,loc[1],f.entity,f.basis,f.start,f.end,f.currency,f.unit)].append((int(loc[2]),f))
    result=[]
    if not groups: return result
    from openpyxl.utils import column_index_from_string
    tables=[('CSV',csv_grid(data),set())] if name.lower().endswith('.csv') else sheets(data,name)
    for title,rows,formula in tables:
        for (sheet,col,entity,basis,start,end,currency,unit),entries in groups.items():
            if title!=sheet or len(entries)!=2: continue
            (first,a),(last,b)=sorted(entries,key=lambda item:item[0])
            if a.metric!='cash_start_profit' or b.metric!='operating_cash_flow': continue
            j=column_index_from_string(col)-1
            total=a.value
            items=[]
            issues=[]
            style='IN' if currency=='INR' else 'US'
            for n in range(first,last+1):
                row=rows[n-1]
                loc=col+str(n)
                label=next((str(x).strip() for x in row[:j] if isinstance(x,str) and x.strip()),'')
                norm=key(label).rstrip(':')
                raw='' if row[j] is None else str(row[j]).strip()
                if loc in formula: issues.append(loc+' formula cache')
                if not raw and (not label or norm.startswith(('adjustments','changes in '))): continue
                try: value=number(raw,style)
                except ValueError: value=None
                if value is None or not label:
                    issues.append(loc+' missing amount or label')
                    continue
                value*=SCALE[unit]
                kind='Adjustment'
                if n in (first,last):
                    kind='Start' if n==first else 'Reported'
                    if value!=(a.value if n==first else b.value): issues.append(loc+' source changed or rescaled')
                elif norm in ('cash generated from operations','cash generated by operations','cash from operations before taxes'):
                    kind='Subtotal check'
                    if value!=total: issues.append(loc+' subtotal mismatch')
                elif norm.startswith(('total ','subtotal','net cash ','cash flows ')):
                    issues.append(loc+' unknown subtotal')
                else:
                    total+=value
                items.append(dict(cell=loc,label=label,amount=value,role=kind))
            result.append(dict(entity=entity,basis=basis,start=start,end=end,currency=currency,source=name,
                               sheet=sheet,opening=a.value,reported=b.value,rebuilt=None if issues else total,
                               residual=None if issues else total-b.value,issues=issues,lines=items))
    return result
