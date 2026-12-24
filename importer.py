from io import BytesIO, StringIO
import csv,re
from dataclasses import replace
from excel_reader import grids,extract
from records import reconcile

def csv_grid(data):
    text=data.decode('utf-8-sig')
    if '\x00' in text: raise ValueError('Save the CSV as UTF-8.')
    choices=[]
    for delim in [';',',','\t','|']:
        try:
            rows=list(csv.reader(StringIO(text,newline=''),delimiter=delim,strict=True))
        except csv.Error:
            continue
        sizes=[len(r) for r in rows if len(r)>1]
        if sizes: choices.append((len(sizes),rows))
    if not choices: raise ValueError('No separated columns detected.')
    choices.sort(key=lambda x:x[0],reverse=True)
    if len(choices)>1 and choices[0][0]==choices[1][0]:
        raise ValueError('Unclear delimiter. Quote text and amounts or export to Excel.')
    rows=choices[0][1]
    width=max(map(len,rows))
    if width>512 or len(rows)*width>500000: raise ValueError('CSV exceeds preview limits.')
    if len({len(row) for row in rows if len(row)>1})>1:
        raise ValueError('Inconsistent CSV widths. Check quoted amounts and empty fields.')
    return [r+[None]*(width-len(r)) for r in rows]

def pdf_tables(data,issues):
    import pdfplumber
    with pdfplumber.open(BytesIO(data)) as doc:
        if len(doc.pages)>80: raise ValueError('Select up to 80 statement pages.')
        for i,page in enumerate(doc.pages,1):
            section=f'Page {i}'
            tables=page.find_tables()
            if tables:
                prev=0
                for n,t in enumerate(tables,1):
                    top=t.bbox[1]
                    heading=page.crop((page.bbox[0],prev,page.bbox[2],top)).extract_text() if top>prev else ''
                    rows=[[heading]]+t.extract()
                    w=max(map(len,rows))
                    yield f'{section} / table {n}',[r+[None]*(w-len(r)) for r in rows],set()
                    prev=t.bbox[3]
            else:
                lines=page.extract_text(layout=True).splitlines()
                if not any(s.strip() for s in lines):
                    issues.append(dict(sheet=section,reason='No readable text. Supply a text PDF or Excel.'))
                    continue
                rows=[re.split(r'\s{2,}',s.strip()) for s in lines]
                w=max(map(len,rows))
                yield section+' / text',[r+[None]*(w-len(r)) for r in rows],set()
            page.close()

def load(data,entity,name):
    if not data or len(data)>10_000_000: raise ValueError('Choose a nonempty file up to 10 MB.')
    if not entity.strip(): raise ValueError('Enter the company name.')
    if name.lower().endswith('.csv'):
        return grids([('CSV',csv_grid(data),set())],entity,name)
    if name.lower().endswith('.pdf'):
        messages=[]
        facts,issues=grids(pdf_tables(data,messages),entity,name)
        facts=[replace(f,status='review',reason='Check PDF alignment and source. '+f.reason) for f in facts]
        return facts,messages+[x for x in issues if 'cell' not in x]+[
            dict(sheet=f.section,cell=f.location,reason=f.reason) for f in facts]
    return extract(data,entity,name)
