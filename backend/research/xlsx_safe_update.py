"""Fail-closed update of existing research worksheet cells, without workbook resave."""
from copy import copy, deepcopy
from datetime import datetime, date
from pathlib import Path
import hashlib
import os
import posixpath
import re
import shutil
import tempfile
import uuid
import zipfile
import xml.etree.ElementTree as ET

NS = 'http://schemas.openxmlformats.org/spreadsheetml/2006/main'
REL = 'http://schemas.openxmlformats.org/officeDocument/2006/relationships'
PKG = 'http://schemas.openxmlformats.org/package/2006/relationships'
Q = lambda name: '{'+NS+'}'+name
ET.register_namespace('', NS)
ET.register_namespace('r', REL)


def _parts(z):
    names = z.namelist()
    if len(names) != len(set(names)) or any(n.startswith('/') or '..' in n.split('/') for n in names):
        raise ValueError('不安全的 XLSX 封裝')
    if any('signature' in n.lower() or 'calcchain' in n.lower() or 'vbaproject' in n.lower() for n in names):
        raise ValueError('不支援簽章、巨集或計算鏈活頁簿')
    book = ET.fromstring(z.read('xl/workbook.xml'))
    rels = ET.fromstring(z.read('xl/_rels/workbook.xml.rels'))
    paths = {}
    for r in rels:
        if r.get('Type','').endswith('/worksheet') and r.get('TargetMode') != 'External':
            t = r.get('Target')
            paths[r.get('Id')] = t.lstrip('/') if t.startswith('/') else posixpath.normpath('xl/'+t)
    result = {s.get('name'): paths[s.get('{'+REL+'}id')] for s in book.find(Q('sheets')) if s.get('{'+REL+'}id') in paths}
    if len(set(result.values())) != len(result) or not set(result.values()) <= set(names):
        raise ValueError('不安全的工作表對應')
    return result


def inspect_sheets(filename):
    with zipfile.ZipFile(filename) as z:
        return list(_parts(z))


def _digest(path):
    with open(path,'rb') as f:
        return hashlib.file_digest(f,'sha256').hexdigest()


def _day(v):
    return v.date().isoformat() if isinstance(v, datetime) else v.isoformat() if isinstance(v,date) else str(v)


def _cells(root):
    data = root.find(Q('sheetData'))
    if data is None:
        raise ValueError('找不到工作表資料')
    rows = {int(r.get('r')): r for r in data}
    cells = {}
    for r in data:
        for c in r:
            if c.tag != Q('c') or c.get('r') in cells:
                raise ValueError('不支援工作表儲存格結構')
            cells[c.get('r')] = c
    return rows,cells


def _cell_spans(xml):
    from xml.parsers import expat
    parser=expat.ParserCreate(namespace_separator='}')
    stack=[]; result={}; active=None
    def start(name, attrs):
        nonlocal active
        stack.append(name)
        if stack[-3:]==[NS+'}sheetData',NS+'}row',NS+'}c']:
            pos=parser.CurrentByteIndex
            end=xml.index(b'>',pos)+1
            active=(attrs['r'],pos,end if xml[end-2:end]==b'/>' else None)
    def end(name):
        nonlocal active
        if stack[-3:]==[NS+'}sheetData',NS+'}row',NS+'}c']:
            coord,pos,empty=active
            result[coord]=(pos,empty or xml.index(b'>',parser.CurrentByteIndex)+1)
            active=None
        stack.pop()
    parser.StartElementHandler=start; parser.EndElementHandler=end
    parser.Parse(xml,True)
    return result


def _replace_sheet(old_xml,new_xml,old,new,options):
    from openpyxl.utils import get_column_letter
    from backend.research.indicator_research import FORMULA_HEADERS, _xlsx_header, _number_format
    # No structural edit: preserve row/column coordinates and user-added cells.
    n = new.max_column
    old_headers = [old.cell(1,j).value for j in range(1,n+1)]
    new_headers = [new.cell(1,j).value for j in range(1,n+1)]
    for j,key in enumerate((*FORMULA_HEADERS,'CommonValid')):
        k = j if j < 8 else n-1
        if old_headers[k] not in {_xlsx_header(key,l) for l in ('zh','en','both')}:
            raise ValueError('原工作表固定欄位不符')
    if old_headers[8:n-1] != new_headers[8:n-1]:
        raise ValueError('公式欄位名稱或順序不同；請建立新 XLSX')
    if old.max_row < new.max_row:
        raise ValueError('交易日期增加；此安全版本不移動或新增資料列')
    for r in range(2,new.max_row+1):
        if _day(old.cell(r,1).value) != _day(new.cell(r,1).value) or old.cell(r,2).value != new.cell(r,2).value:
            raise ValueError('股票或日期不一致；拒絕覆寫')
    if any(old.cell(r,1).value is not None or old.cell(r,2).value is not None for r in range(new.max_row+1,old.max_row+1)):
        raise ValueError('原始日期範圍較長；拒絕留下混合行情')
    # Preserve original worksheet XML outside the explicitly edited cells.
    # Expat byte offsets avoid round-tripping namespace declarations or drawings.
    spans = _cell_spans(old_xml)
    edits = []
    a,b = ET.fromstring(old_xml),ET.fromstring(new_xml)
    if any(a.find(Q(x)) is not None for x in ('mergeCells','sheetProtection','tableParts','extLst')):
        raise ValueError('指定工作表含合併、保護或表格物件，拒絕更新')
    ar,ac = _cells(a); br,bc = _cells(b)
    for r in range(1,new.max_row+1):
        for j in range(1,n+1):
            if (r==1 and old_headers[j-1]==new_headers[j-1]) or (r>1 and j in (1,2)):
                continue
            coord = f'{get_column_letter(j)}{r}'
            existing = ac.get(coord); incoming = bc.get(coord)
            if existing is not None:
                if set(existing.attrib) - {'r','s','t'}:
                    raise ValueError('儲存格含額外中繼資料，拒絕更新')
                f = existing.find(Q('f'))
                if r>1 and 3<=j<=8 and f is not None:
                    raise ValueError('行情欄位含使用者公式，拒絕覆寫')
                if f is not None and f.attrib:
                    raise ValueError('不支援共用或陣列公式')
                if r>1 and j>=9 and old.cell(r,j).value is not None and old.cell(r,j).data_type != 'f':
                    raise ValueError('公式欄位含手動數值，拒絕覆寫')
            if r>1 and incoming is not None and j in (*range(3,7),*range(9,n)):
                if old.cell(r,j).number_format != _number_format(options[1]):
                    raise ValueError('小數位格式不一致；請先使用相同顯示精度')
            if existing is None and incoming is None:
                continue
            if existing is None:
                raise ValueError('目標儲存格不存在；拒絕新增位置')
            # Keep original style and attributes, replace only cell payload.
            if any(x.tag not in (Q('v'),Q('f'),Q('is')) for x in existing):
                raise ValueError('儲存格含不支援的物件')
            for x in list(existing):
                existing.remove(x)
            existing.attrib.pop('t',None)
            if incoming is not None:
                if incoming.get('t'):
                    existing.set('t',incoming.get('t'))
                for x in incoming:
                    existing.append(deepcopy(x))
            start,end = spans[coord]
            edits.append((start,end,ET.tostring(existing,encoding='utf-8')))
    chunks=[]
    cursor=0
    for start,end,payload in sorted(edits):
        if start < cursor:
            raise ValueError('儲存格位置重疊')
        chunks.extend((old_xml[cursor:start],payload))
        cursor=end
    chunks.append(old_xml[cursor:])
    result=b''.join(chunks)
    ET.fromstring(result)
    return result


def update_existing(filename, generated, sheets, manifest):
    from openpyxl import load_workbook
    from backend.research.indicator_research import _excel_options
    filename = Path(filename).resolve(); generated = Path(generated).resolve()
    if filename.suffix.lower() != '.xlsx' or filename == generated or not sheets or len(set(sheets)) != len(sheets):
        raise ValueError('無效的更新目標或工作表白名單')
    if manifest['failed_symbols']:
        raise ValueError('研究含失敗股票，拒絕更新既有檔案')
    original = _digest(filename)
    old = load_workbook(filename, read_only=False, data_only=False)
    new = load_workbook(generated, read_only=False, data_only=False)
    fd,tmp = tempfile.mkstemp(suffix='.xlsx',dir=filename.parent); os.close(fd)
    tmp=Path(tmp)
    try:
        from backend.research.indicator_research import _aliases
        infos=[old[n] for n in old.sheetnames if n in _aliases('Info')]
        if len(infos)!=1:
            raise ValueError('找不到唯一研究資料資訊工作表')
        bases=[r[1] for r in infos[0].iter_rows(min_row=2,max_col=2,values_only=True) if r[0] in _aliases('price_basis')]
        if len(bases)!=1 or bases[0] not in _aliases(manifest['price_basis']):
            raise ValueError('價格基礎不同或無法確認；拒絕混用')
        mapping = {a['symbol']:a['sheet'] for a in manifest['audits'] if 'sheet' in a}
        with zipfile.ZipFile(filename) as src, zipfile.ZipFile(generated) as fresh:
            op,np = _parts(src),_parts(fresh)
            replacements={}
            for name in sheets:
                if name not in op or not re.fullmatch(r'\d+_\d{4,6}\.TW',name):
                    raise ValueError('僅允許指定既有股票研究工作表')
                symbol=old[name].cell(2,2).value
                if symbol != name.split('_',1)[1] or symbol not in mapping:
                    raise ValueError('股票不符或未成功取得行情')
                target=mapping[symbol]
                replacements[op[name]] = _replace_sheet(src.read(op[name]),fresh.read(np[target]),old[name],new[target],_excel_options(manifest))
            with zipfile.ZipFile(tmp,'w') as out:
                for member in src.infolist():
                    out.writestr(copy(member),replacements.get(member.filename,src.read(member.filename)))
                out.comment=src.comment
            with zipfile.ZipFile(tmp) as out:
                if out.testzip() or out.namelist()!=src.namelist() or any(out.read(n)!=src.read(n) for n in src.namelist() if n not in replacements):
                    raise RuntimeError('未授權封裝內容變動')
        check=load_workbook(tmp,read_only=True,data_only=False); check.close()
        if _digest(filename)!=original:
            raise RuntimeError('原檔在更新期間已改變')
        backup=filename.with_name(filename.stem+'.backup_'+uuid.uuid4().hex[:10]+'.xlsx')
        with filename.open('rb') as inp,backup.open('xb') as out:
            shutil.copyfileobj(inp,out)
        if _digest(backup)!=original or _digest(filename)!=original:
            raise RuntimeError('備份校驗失敗或原檔已變更')
        os.replace(tmp,filename)
        return {'updated_xlsx':str(filename),'backup_xlsx':str(backup),'updated_sheets':list(sheets)}
    finally:
        old.close();new.close();tmp.unlink(missing_ok=True)
