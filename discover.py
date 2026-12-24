"""Suggest consolidated statement pages by heading and balance sheet content."""
import re
import pypdfium2 as pdf

def discover(data):
    if len(data)>10000000: raise ValueError('PDF exceeds 10 MB.')
    result=[]
    with pdf.PdfDocument(data) as doc:
        if len(doc)>350: raise ValueError('Select pages manually for longer reports.')
        continuation=False
        for i in range(len(doc)):
            page=doc[i]
            try:
                text=page.get_textpage()
                try: t=' '.join(text.get_text_bounded().lower().split())
                finally: text.close()
            finally: page.close()
            head=t[:380]
            title=bool(re.search(r'consolidated (?:balance sheets?|statements? of financial position)',head))
            assets=bool(re.search(r'\bcurrent assets\b',t)) and 'cash and cash equivalents' in t
            liabilities=bool(re.search(r'\bcurrent liabilities\b',t)) and 'total liabilities' in t
            pair=('total current assets' in t and 'total current liabilities' in t and 'total assets' in t)
            eligible=(title and (assets or liabilities)) or (continuation and liabilities) or pair
            if re.search('separate statements?|standalone|segment information',head) or t.count('total current assets')>1 or t.count('total current liabilities')>1:
                eligible=False
            if eligible: result.append(i+1)
            continuation=bool(eligible and title and assets and not liabilities)
    return result
