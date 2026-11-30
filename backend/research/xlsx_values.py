from pathlib import Path
import base64
import os
import shutil
import subprocess
import tempfile
import zipfile
import posixpath
import xml.etree.ElementTree as ET
from xml.parsers import expat

_PS = r"""
$ErrorActionPreference = 'Stop'
$excel = $null
$wb = $null
try {
    $excel = New-Object -ComObject Excel.Application
    $excel.Visible = $false
    $excel.DisplayAlerts = $false
    $excel.EnableEvents = $false
    $excel.ScreenUpdating = $false
    $excel.AutomationSecurity = 3
    $wb = $excel.Workbooks.Open($env:BV4_XLSX_TEMP, 0, $false)
    if ($wb.ReadOnly) { throw 'Workbook opened read-only' }
    if ($wb.Connections.Count -gt 0 -or $null -ne $wb.LinkSources(1) -or $null -ne $wb.LinkSources(2)) {
        throw 'External connections or links are not supported'
    }
    $excel.CalculateFull()
    while ($excel.CalculationState -ne 0) { Start-Sleep -Milliseconds 500 }
    $excel.Calculation = -4135
    foreach ($ws in $wb.Worksheets) {
        $range = $ws.UsedRange
        if ($false -ne $range.HasFormula) {
            $range.Copy()
            $range.PasteSpecial(-4163)
            $excel.CutCopyMode = 0
        }
        if ($false -ne $ws.UsedRange.HasFormula) { throw 'Formula remains' }
    }
    $excel.Calculation = -4105
    $wb.Save()
    $wb.Close($false)
    $wb = $null
} finally {
    if ($null -ne $wb) { try { $wb.Close($false) } catch {} }
    if ($null -ne $excel) {
        try { $excel.Quit() } catch {}
        [void][Runtime.InteropServices.Marshal]::ReleaseComObject($excel)
    }
}
"""


def _convert_with_excel(source, destination, phase=None):
    source, destination = Path(source).resolve(), Path(destination).resolve()
    if os.name != 'nt':
        raise RuntimeError('純數值模式需要 Windows 桌面版 Excel')
    if source.suffix.lower() != '.xlsx' or destination.suffix.lower() != '.xlsx':
        raise ValueError('僅支援 XLSX')
    if not source.is_file() or source == destination or destination.exists():
        raise ValueError('來源不存在或輸出已存在；禁止覆寫原檔')
    with tempfile.TemporaryDirectory(prefix='.values-', dir=destination.parent) as folder:
        temp = Path(folder) / source.name
        shutil.copy2(source, temp)
        env = dict(os.environ, BV4_XLSX_TEMP=str(temp))
        encoded = base64.b64encode(_PS.encode('utf-16-le')).decode('ascii')
        subprocess.run(['powershell.exe','-NoProfile','-NonInteractive','-EncodedCommand',encoded],
                       env=env, check=True, creationflags=subprocess.CREATE_NO_WINDOW)
        with zipfile.ZipFile(temp) as z:
            paths, _, _, _ = _package(z)
            for name in paths:
                if _formula_edits(z.read(name), check_only=True):
                    raise RuntimeError('驗證失敗：仍存在儲存格公式')
        temp.rename(destination)
    return destination


NS='http://schemas.openxmlformats.org/spreadsheetml/2006/main'
REL='http://schemas.openxmlformats.org/officeDocument/2006/relationships'
Q=lambda n: '{'+NS+'}'+n

class CachedValuesUnavailable(ValueError):
    """No trustworthy complete cached result; a real recalculation is needed."""


def _package(z):
    names=z.namelist()
    if len(names)!=len(set(names)) or any(n.startswith('/') or '..' in n.split('/') for n in names):
        raise ValueError('不安全的 XLSX 封裝')
    if any(any(x in n.lower() for x in ('signature','vbaproject','externallinks/','connections.xml','querytables/')) for n in names):
        raise ValueError('不支援簽章、巨集、外部連線或外部連結')
    workbook=ET.fromstring(z.read('xl/workbook.xml'))
    rels=ET.fromstring(z.read('xl/_rels/workbook.xml.rels'))
    paths={}; chains=[]
    for rel in rels:
        typ=rel.get('Type','')
        if typ.endswith('/worksheet') or typ.endswith('/calcChain'):
            target=rel.get('Target','')
            path=target.lstrip('/') if target.startswith('/') else posixpath.normpath('xl/'+target)
            if rel.get('TargetMode')=='External' or path not in names:
                raise ValueError('不安全的工作表或計算鏈關聯')
            if typ.endswith('/worksheet'): paths[rel.get('Id')]=path
            else: chains.append((rel,path))
    sheets=workbook.find(Q('sheets'))
    if sheets is None: raise ValueError('找不到工作表')
    selected=[paths[s.get('{'+REL+'}id')] for s in sheets if s.get('{'+REL+'}id') in paths]
    if len(selected)!=len(set(selected)) or set(selected)!=set(paths.values()):
        raise ValueError('不安全的工作表對應')
    return selected, workbook, rels, chains


def _formula_edits(xml, check_only=False):
    """Locate only formula tags in worksheet cells; keep other bytes unchanged."""
    parser=expat.ParserCreate(namespace_separator='}')
    stack=[]; edits=[]; cell=None; active=None; value_active=False
    def fail(*_): raise ValueError('不支援含 DTD 或外部實體的 XLSX')
    parser.StartDoctypeDeclHandler=fail
    parser.ExternalEntityRefHandler=fail
    def tag_end(pos):
        # Excel serializes formula tags in UTF-8, with quoted attributes.
        quote=None
        for i in range(pos,len(xml)):
            b=xml[i]
            if quote is not None:
                if b==quote: quote=None
            elif b in (34,39): quote=b
            elif b==62: return i+1
        raise ValueError('無效的 XML 標籤')
    def start(name, attrs):
        nonlocal cell,active,value_active
        stack.append(name)
        if stack[-3:]==[NS+'}sheetData',NS+'}row',NS+'}c']:
            cell={'coord':attrs.get('r'),'type':attrs.get('t','n'),'formulas':[],'cached':False,'value':False}
        elif cell is not None and len(stack)>=2 and stack[-2]==NS+'}c':
            if name==NS+'}f':
                if not check_only and attrs.get('t','normal') not in ('normal','shared'):
                    raise CachedValuesUnavailable('陣列或特殊公式需由 Excel 轉換')
                pos=parser.CurrentByteIndex; end=tag_end(pos)
                active=(pos,end if xml[end-2:end]==b'/>' else None)
            elif name==NS+'}v':
                cell['cached']=True; value_active=True
    def text(data):
        if value_active and data.strip(): cell['value']=True
    def end(name):
        nonlocal cell,active,value_active
        if cell is not None and len(stack)>=2 and stack[-2]==NS+'}c':
            if name==NS+'}f':
                pos,empty=active; cell['formulas'].append((pos,empty or tag_end(parser.CurrentByteIndex))); active=None
            elif name==NS+'}v': value_active=False
        if stack[-3:]==[NS+'}sheetData',NS+'}row',NS+'}c']:
            if cell['formulas']:
                if not check_only and (not cell['cached'] or (not cell['value'] and cell['type']!='str') or cell['type'] not in ('n','b','e','str','s','d')):
                    raise CachedValuesUnavailable(f"公式尚無已儲存結果：{cell['coord']}")
                edits.extend(cell['formulas'])
            cell=None
        stack.pop()
    parser.StartElementHandler=start; parser.EndElementHandler=end; parser.CharacterDataHandler=text
    parser.Parse(xml,True)
    return edits


def _strip_cached(xml):
    edits=_formula_edits(xml)
    if not edits: return xml
    chunks=[]; last=0
    for start,end in edits:
        chunks.extend((xml[last:start],)); last=end
    chunks.append(xml[last:])
    return b''.join(chunks)


def _cached_conversion(source, temp, phase):
    with zipfile.ZipFile(source) as old, zipfile.ZipFile(temp,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=3) as new:
        paths, book, rels, chains=_package(old)
        calc=book.find(Q('calcPr'))
        # A workbook declaring stale/manual results cannot be trusted by default.
        if calc is not None and (any(calc.get(k) in ('1','true') for k in ('fullCalcOnLoad','forceFullCalc')) or calc.get('calcCompleted') in ('0','false') or calc.get('calcMode')=='manual'):
            raise CachedValuesUnavailable('活頁簿要求重新計算，不能直接使用快取')
        # Calculated table columns or extension metadata may recreate formulas.
        for name in old.namelist():
            if name.startswith('xl/tables/') and name.endswith('.xml'):
                root=ET.fromstring(old.read(name))
                if any(e.tag in (Q('calculatedColumnFormula'),Q('totalsRowFormula')) for e in root.iter()):
                    raise CachedValuesUnavailable('含表格公式，需由 Excel 處理')
        chain_paths={path for _,path in chains}
        replacements={}
        if chains:
            for rel,_ in chains: rels.remove(rel)
            replacements['xl/_rels/workbook.xml.rels']=ET.tostring(rels,encoding='utf-8',xml_declaration=True)
            types=ET.fromstring(old.read('[Content_Types].xml'))
            for item in list(types):
                if item.get('PartName','').lstrip('/') in chain_paths: types.remove(item)
            replacements['[Content_Types].xml']=ET.tostring(types,encoding='utf-8',xml_declaration=True)
        count=0; paths=set(paths)
        for info in old.infolist():
            name=info.filename
            if name in chain_paths: continue
            data=old.read(name)
            if name in paths:
                count+=1
                if phase: phase(f'快取轉數值：{count}/{len(paths)} 張工作表')
                data=_strip_cached(data)
            elif name in replacements: data=replacements[name]
            new.writestr(info,data)


def convert_xlsx_values(source, destination, *, phase=None, allow_excel=True, backend=None):
    source,destination=Path(source).resolve(),Path(destination).resolve()
    if source.suffix.lower()!='.xlsx' or destination.suffix.lower()!='.xlsx':
        raise ValueError('僅支援 XLSX')
    if not source.is_file() or source==destination or destination.exists():
        raise ValueError('來源不存在或輸出已存在；禁止覆寫原檔')
    # An existing calculation cache is a snapshot, not a new calculation.
    # The GUI explicitly asks the user to accept this before conversion.
    with tempfile.TemporaryDirectory(prefix='.values-',dir=destination.parent) as folder:
        temp=Path(folder)/'values.xlsx'
        try:
            _cached_conversion(source,temp,phase)
        except CachedValuesUnavailable as exc:
            if backend is not None:
                try:
                    _native_conversion(source,temp,backend,phase)
                except CachedValuesUnavailable as native_exc:
                    if not allow_excel: raise native_exc from exc
                    if phase: phase(f'{native_exc}；改用 Excel 計算並轉換……')
                    return _convert_with_excel(source,destination,phase)
            else:
                if not allow_excel: raise
                if phase: phase(f'{exc}；改用 Excel 計算並轉換……')
                return _convert_with_excel(source,destination,phase)
        # Avoid replacing an output created concurrently.
        if destination.exists(): raise FileExistsError(destination)
        temp.rename(destination)
    return destination


def _native_conversion(source, temp, backend, phase):
    """Recalculate unmodified Backtest_v4 research formula sheets without Excel.

    Refuse altered formula layouts, other formula sheets and unsupported syntax;
    never reinterpret arbitrary workbook formulas as our research templates.
    """
    import re
    import math
    import numpy as np
    from openpyxl import load_workbook
    from openpyxl.formula.translate import Translator
    from openpyxl.utils import get_column_letter
    from backend.research.indicator_research import (FORMULA_ANCHOR, FORMULA_HEADERS,
        _aliases, _header_matches, _xlsx_header, validate_formula_specs)
    from backend.research.formula_values import calculate_values, compile_formula
    from backend.research.xlsx_safe_update import _cell_spans
    from datetime import date, datetime

    def unsupported(message):
        return CachedValuesUnavailable(message)

    wb=load_workbook(source,read_only=True,data_only=False,keep_links=False)
    try:
        form_names=[n for n in wb.sheetnames if n in _aliases('Formulas')]
        if len(form_names)!=1: raise unsupported('非 Backtest_v4 原生公式研究檔')
        form_rows=iter(wb[form_names[0]].values)
        if not _header_matches(next(form_rows,()),('Name','Template','MinOffset','MaxOffset')):
            raise unsupported('原生公式清單格式不符')
        original=[row for row in form_rows if any(v is not None for v in row)]
        try:
            specs=validate_formula_specs([(row[0],row[1]) for row in original])
            if any(tuple(row)!=spec for row,spec in zip(original,specs)):
                raise ValueError('公式偏移不符')
            for _,f,_,_ in specs: compile_formula(f,FORMULA_ANCHOR)
        except (ValueError,TypeError,IndexError) as exc:
            raise unsupported(f'公式清單無法直接運算：{exc}') from exc
        with zipfile.ZipFile(source) as old, zipfile.ZipFile(temp,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=3) as new:
            paths,book,rels,chains=_package(old)
            # Formula dependencies outside the known layout require Excel.
            if chains: raise unsupported('非原生未計算封裝')
            if any(n.startswith('xl/tables/') for n in old.namelist()):
                raise unsupported('含 Excel 表格，需由 Excel 處理')
            # _package returns paths in workbook order, excluding chart sheets.
            path_names=dict(zip(paths,[ws.title for ws in wb.worksheets]))
            native_count=0
            for info in old.infolist():
                name=info.filename; xml=old.read(name)
                if name not in path_names:
                    new.writestr(info,xml); continue
                title=path_names[name]
                match=re.fullmatch(r'[0-9]{4,}_([0-9]{4,6}\.TW)',title)
                if not match:
                    if _formula_edits(xml,check_only=True):
                        raise unsupported(f'{title} 含其他公式，需由 Excel 計算')
                    new.writestr(info,xml); continue
                native_count+=1
                if phase: phase(f'直接計算既有研究工作表：{title}')
                sheet=wb[title]; rows=iter(sheet.values); head=next(rows,())
                expected_cols=len(FORMULA_HEADERS)+len(specs)+1
                if len(head)!=expected_cols or any(head[i] not in {_xlsx_header(k,l) for l in ('zh','en','both')} for i,k in enumerate(FORMULA_HEADERS)) or tuple(head[8:-1])!=tuple(x[0] for x in specs) or head[-1] not in {_xlsx_header('CommonValid',l) for l in ('zh','en','both')}:
                    raise unsupported(f'{title} 欄位已變更')
                data=[]; observed=[]; actual=[]; prev=None
                for row in rows:
                    day=row[0]
                    if isinstance(day,datetime): day=day.date()
                    if not isinstance(day,date) or (prev is not None and day<=prev) or row[1]!=match[1] or row[7] not in (0,1):
                        raise unsupported(f'{title} 日期或行情結構已變更')
                    prev=day; valid=bool(row[7]); raw=row[2:7]
                    if valid:
                        if any(type(v) not in (float,int) or not math.isfinite(v) for v in raw):
                            raise unsupported(f'{title} 行情並非數值')
                    elif any(v is not None for v in raw):
                        raise unsupported(f'{title} 缺漏行情結構不符')
                    data.append(raw if valid else [np.nan]*5); observed.append(valid); actual.append(row[8:])
                if not actual: raise unsupported(f'{title} 無行情')
                n=len(actual); end=n+1
                translators=[Translator(f,origin=f'{get_column_letter(j)}{FORMULA_ANCHOR}') for j,(_,f,_,_) in enumerate(specs,9)]
                common_col=get_column_letter(expected_cols)
                formula_coords={}
                for r,row in enumerate(actual,2):
                    for j,(_,_,lo,hi) in enumerate(specs,9):
                        col=get_column_letter(j); value=row[j-9]
                        if r+lo<2 or r+hi>end:
                            if value is not None: raise unsupported(f'{title} {col}{r} 邊界公式已變更')
                            continue
                        expr=translators[j-9].translate_formula(f'{col}{r}')[1:]
                        expected=f'=IF(COUNTIF($H{r+lo}:$H{r+hi},1)={hi-lo+1},{expr},"")'
                        if value!=expected: raise unsupported(f'{title} {col}{r} 公式已變更')
                        formula_coords[f'{col}{r}']=(r-2,j-9)
                    expected=(f'=AND(H{r}=1,COUNT(I{r}:{get_column_letter(expected_cols-1)}{r})={len(specs)})' if specs else f'=H{r}=1')
                    if row[-1]!=expected: raise unsupported(f'{title} 共同有效公式已變更')
                    formula_coords[f'{common_col}{r}']=(r-2,-1)
                try:
                    mask=np.asarray(observed,dtype=bool)
                    values=calculate_values(np.asarray(data,dtype=float),mask,specs,FORMULA_ANCHOR,backend)
                except ValueError as exc: raise unsupported(f'{title} 無法直接計算：{exc}') from exc
                common=mask.copy()
                for v in values: common &= np.isfinite(v)
                # Ensure there are no additional formula cells (including in raw columns).
                if len(_formula_edits(xml,check_only=True))!=len(formula_coords):
                    raise unsupported(f'{title} 含額外公式')
                spans=_cell_spans(xml); edits=[]
                for coord,(r,j) in formula_coords.items():
                    a,b=spans[coord]; cell=xml[a:b]
                    # This fast path handles the exact canonical unmodified cell encoding
                    # emitted by openpyxl. Unknown attributes or extra child nodes are unsafe.
                    m=re.fullmatch(rb'(<c r="[A-Z]+[0-9]+"(?: s="[0-9]+")?)(?: t="n")?><f>[^<]*</f><v(?:></v>|/>)</c>',cell)
                    if not m: raise unsupported(f'{title} {coord} 不是原生未計算公式儲存格')
                    if j<0: value=b' t="b"><v>'+ (b'1' if common[r] else b'0')+b'</v></c>'
                    elif np.isfinite(values[j][r]): value=b' t="n"><v>'+format(float(values[j][r]),'.16g').encode('ascii')+b'</v></c>'
                    else: value=b' t="n"></c>'
                    edits.append((a,b,m[1]+value))
                chunks=[]; cursor=0
                for a,b,replacement in sorted(edits):
                    chunks.extend((xml[cursor:a],replacement)); cursor=b
                chunks.append(xml[cursor:])
                new.writestr(info,b''.join(chunks))
            if native_count==0: raise unsupported('未找到原生研究工作表')
    finally:
        wb.close()
