"""Read-only extraction. Source files are data, never executable instructions."""
import argparse, hashlib, json, zipfile
from pathlib import Path
from xml.etree import ElementTree as ET
parser=argparse.ArgumentParser();parser.add_argument('source');parser.add_argument('--out',default='examples-analysis.json');args=parser.parse_args()
rows=[];seen=set()
for f in sorted(Path(args.source).glob('*.docx')):
    with zipfile.ZipFile(f) as z:
        root=ET.fromstring(z.read('word/document.xml'))
    paragraphs=[''.join(p.itertext()) for p in root.findall('.//{http://schemas.openxmlformats.org/wordprocessingml/2006/main}t')]
    content='\n'.join(paragraphs);digest=hashlib.sha256(content.encode()).hexdigest()
    rows.append({'file':f.name,'characters':len(content),'sha256':digest,'duplicate':digest in seen,'category':'英语应用文' if '英语' in f.name else '开头素材' if '开头' in f.name else '中文范文及合集'})
    seen.add(digest)
Path(args.out).parent.mkdir(parents=True,exist_ok=True)
Path(args.out).write_text(json.dumps(rows,ensure_ascii=False,indent=2),encoding='utf-8')
print(f'Analyzed {len(rows)} files; unique {len(seen)}')
