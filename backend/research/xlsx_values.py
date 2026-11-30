"""Freeze a freshly recalculated Excel workbook without copying cells through COM."""
from pathlib import Path
import base64
import os
import posixpath
import re
import shutil
import subprocess
import tempfile
from time import perf_counter
import xml.etree.ElementTree as ET
from xml.parsers import expat
from xml.sax.saxutils import escape
import zipfile

_PS = r"""
$ErrorActionPreference = 'Stop'
$excel = $null
$blank = $null
$wb = $null
try {
    $excel = New-Object -ComObject Excel.Application
    $excel.Visible = $false
    $excel.DisplayAlerts = $false
    $excel.EnableEvents = $false
    $excel.ScreenUpdating = $false
    $excel.AutomationSecurity = 3
    # Establish manual mode before opening the source, so opening does not
    # normally cause an additional automatic calculation.
    $blank = $excel.Workbooks.Add()
    $excel.Calculation = -4135
    $excel.CalculateBeforeSave = $false
    $wb = $excel.Workbooks.Open($env:BV4_XLSX_TEMP, 0, $false)
    if ($wb.ReadOnly) { throw 'Workbook opened read-only' }
    if ($wb.Connections.Count -gt 0 -or $null -ne $wb.LinkSources(1) -or $null -ne $wb.LinkSources(2)) {
        throw 'External connections or links are not supported'
    }
    $blank.Close($false)
    $blank = $null
    $excel.Calculation = -4135
    $excel.CalculateBeforeSave = $false
    $excel.CalculateFullRebuild()
    while ($excel.CalculationState -ne 0) { Start-Sleep -Milliseconds 250 }
    $wb.Save()
    if ($excel.CalculationState -ne 0) { throw 'Calculation not complete after saving' }
    $wb.Close($false)
    $wb = $null
    Write-Output 'BV4_EXCEL_CALC_SAVED'
} finally {
    if ($null -ne $wb) { try { $wb.Close($false) } catch {} }
    if ($null -ne $blank) { try { $blank.Close($false) } catch {} }
    if ($null -ne $excel) {
        try { $excel.Quit() } catch {}
        [void][Runtime.InteropServices.Marshal]::ReleaseComObject($excel)
    }
}
"""

NS = 'http://schemas.openxmlformats.org/spreadsheetml/2006/main'
REL = 'http://schemas.openxmlformats.org/officeDocument/2006/relationships'
Q = lambda n: '{'+NS+'}'+n


class CachedValuesUnavailable(ValueError):
    """Excel did not save a usable result, or the formula structure is unsupported."""


def _recalculate_with_excel(path):
    if os.name != 'nt':
        raise RuntimeError('純數值模式需要 Windows 桌面版 Excel')
    env = dict(os.environ, BV4_XLSX_TEMP=str(path))
    encoded = base64.b64encode(_PS.encode('utf-16-le')).decode('ascii')
    result = subprocess.run(['powershell.exe', '-NoProfile', '-NonInteractive', '-EncodedCommand', encoded],
                            env=env, capture_output=True, creationflags=subprocess.CREATE_NO_WINDOW)
    if result.returncode or b'BV4_EXCEL_CALC_SAVED' not in result.stdout:
        detail = (result.stderr or result.stdout).decode('utf-8', errors='replace')[-2000:]
        raise RuntimeError(f'Excel 完整重算或儲存失敗（{result.returncode}）：{detail}')


def _package(z):
    names = z.namelist()
    if len(names) != len(set(names)) or any(n.startswith('/') or '..' in n.split('/') for n in names):
        raise ValueError('不安全的 XLSX 封裝')
    if any(any(x in n.lower() for x in ('signature','vbaproject','externallinks/','connections.xml','querytables/')) for n in names):
        raise ValueError('不支援簽章、巨集、外部連線或外部連結')
    workbook = ET.fromstring(z.read('xl/workbook.xml'))
    if workbook.tag != Q('workbook'):
        raise ValueError('不支援此 XLSX XML 格式')
    rels = ET.fromstring(z.read('xl/_rels/workbook.xml.rels'))
    paths = {}; chains = []
    for rel in rels:
        typ = rel.get('Type','')
        if typ.endswith('/worksheet') or typ.endswith('/calcChain'):
            target = rel.get('Target','')
            path = target.lstrip('/') if target.startswith('/') else posixpath.normpath('xl/'+target)
            if rel.get('TargetMode') == 'External' or path not in names:
                raise ValueError('不安全的工作表或計算鏈關聯')
            if typ.endswith('/worksheet'): paths[rel.get('Id')] = path
            else: chains.append((rel,path))
    sheets = workbook.find(Q('sheets'))
    if sheets is None: raise ValueError('找不到工作表')
    selected = [(paths[s.get('{'+REL+'}id')],s.get('name')) for s in sheets if s.get('{'+REL+'}id') in paths]
    if len(selected) != len(dict(selected)) or set(dict(selected)) != set(paths.values()):
        raise ValueError('不安全的工作表對應')
    return dict(selected), workbook, rels, chains


def _validate_tables(z):
    # Table formula templates may regenerate formulas after opening the output.
    for name in z.namelist():
        if name.startswith('xl/tables/') and name.endswith('.xml'):
            root = ET.fromstring(z.read(name))
            if any(e.tag in (Q('calculatedColumnFormula'), Q('totalsRowFormula')) for e in root.iter()):
                raise CachedValuesUnavailable('含 Excel 表格計算欄或合計公式，無法安全轉換')


def _parser():
    parser = expat.ParserCreate(namespace_separator='}')
    def fail(*_): raise ValueError('不支援含 DTD 或外部實體的 XLSX')
    parser.StartDoctypeDeclHandler = fail
    parser.ExternalEntityRefHandler = fail
    return parser


def _tag_end(xml, pos):
    quote = None
    for i in range(pos, len(xml)):
        b = xml[i]
        if quote is not None:
            if b == quote: quote = None
        elif b in (34,39): quote = b
        elif b == 62: return i+1
    raise ValueError('無效的 XML 標籤')


def _apply_edits(xml, edits):
    if not edits: return xml
    chunks = []; cursor = 0
    for start, end, replacement in sorted(edits):
        if start < cursor or end < start:
            raise ValueError('XML 修改範圍重疊')
        chunks.extend((xml[cursor:start], replacement)); cursor = end
    chunks.append(xml[cursor:])
    return b''.join(chunks)


def _strip_cached(xml, *, common_column=None, counts=None):
    """Scan worksheet XML once; remove formulas and preserve their saved values."""
    parser = _parser(); stack = []; edits = []; cell = None; active = None; value_active = False
    prefix = NS+'}'
    cell_path = [prefix+'sheetData', prefix+'row', prefix+'c']
    common_true = 0
    def start(name, attrs):
        nonlocal cell, active, value_active
        stack.append(name)
        if stack[-3:] == cell_path:
            pos = parser.CurrentByteIndex
            cell = {'coord':attrs.get('r'), 'type':attrs.get('t','n'), 'pos':pos,
                    'formulas':[], 'value_span':None, 'text':[], 'metadata': 'cm' in attrs or 'vm' in attrs}
        elif cell is not None and len(stack) >= 2 and stack[-2] == prefix+'c':
            if name == prefix+'f':
                if attrs.get('t','normal') not in ('normal','shared') or cell['metadata']:
                    raise CachedValuesUnavailable(f"不支援特殊、陣列或動態公式：{cell['coord']}")
                pos = parser.CurrentByteIndex; end = _tag_end(xml,pos)
                active = (pos, end if xml[end-2:end] == b'/>' else None)
            elif name == prefix+'v' and cell['formulas']:
                pos = parser.CurrentByteIndex; end = _tag_end(xml,pos)
                cell['value_span'] = (pos, end if xml[end-2:end] == b'/>' else None)
                value_active = True
    def text(data):
        if value_active: cell['text'].append(data)
    def end(name):
        nonlocal cell, active, value_active, common_true
        if cell is not None and len(stack) >= 2 and stack[-2] == prefix+'c':
            if name == prefix+'f':
                pos, empty = active
                cell['formulas'].append((pos, empty or _tag_end(xml,parser.CurrentByteIndex), b''))
                active = None
            elif name == prefix+'v' and value_active:
                pos, empty = cell['value_span']
                cell['value_span'] = (pos, empty or _tag_end(xml,parser.CurrentByteIndex))
                value_active = False
        if stack[-3:] == cell_path:
            if cell['formulas']:
                typ = cell['type']; value = ''.join(cell['text'])
                if cell['value_span'] is None or (typ != 'str' and not value.strip()) or typ not in ('n','b','e','str','s','d'):
                    raise CachedValuesUnavailable(f"Excel 未保存有效的公式結果：{cell['coord']}")
                if typ == 'b' and value.strip() not in ('0','1'):
                    raise CachedValuesUnavailable(f"無效布林快取：{cell['coord']}")
                if common_column and re.fullmatch(common_column+r'[0-9]+',cell['coord'] or '') and typ == 'b' and value.strip() == '1':
                    common_true += 1
                edits.extend(cell['formulas'])
                if typ == 'str':
                    # 'str' is a formula-string cache; turn it into a normal inline
                    # string, including an intentional empty string or whitespace.
                    pos = cell['pos']; tag_end = _tag_end(xml,pos); tag = xml[pos:tag_end]
                    updated, n = re.subn(rb'\bt\s*=\s*([\"\'])str\1', b't="inlineStr"', tag, count=1)
                    if n != 1: raise CachedValuesUnavailable(f"無法轉換文字快取：{cell['coord']}")
                    a,b = cell['value_span']
                    match = re.match(rb'<((?:[A-Za-z_][\w.\-]*:)?)v(?:\s|/|>)',xml[a:b])
                    if not match: raise CachedValuesUnavailable('無法辨識文字快取 XML')
                    p = match[1]
                    content = escape(value).replace('\r','&#13;').encode('utf-8')
                    inline = b'<'+p+b'is><'+p+b't xml:space="preserve">'+content+b'</'+p+b't></'+p+b'is>'
                    edits.extend(((pos,tag_end,updated),(a,b,inline)))
            cell = None
        stack.pop()
    parser.StartElementHandler = start; parser.EndElementHandler = end; parser.CharacterDataHandler = text
    parser.Parse(xml,True)
    if counts is not None: counts.append(common_true)
    return _apply_edits(xml,edits)


def _reset_calculation(xml):
    """Restore auto mode in the output, without asking Excel to recalculate again."""
    parser = _parser(); edits = []
    def start(name, attrs):
        if name != NS+'}calcPr': return
        if attrs.get('calcCompleted') in ('0','false'):
            raise CachedValuesUnavailable('Excel 儲存時仍標示計算未完成')
        pos = parser.CurrentByteIndex; end = _tag_end(xml,pos); tag = xml[pos:end]
        match = re.match(rb'<((?:[A-Za-z_][\w.\-]*:)?)calcPr(?:\s|/|>)',tag)
        if not match or not tag.endswith(b'/>'):
            raise ValueError('不支援的計算設定 XML')
        calc_id = attrs.get('calcId','')
        calc_id = b' calcId="'+calc_id.encode('ascii')+b'"' if calc_id.isascii() and calc_id.isdigit() else b''
        edits.append((pos,end,b'<'+match[1]+b'calcPr'+calc_id+b' calcMode="auto" fullCalcOnLoad="0" forceFullCalc="0" calcCompleted="1"/>'))
    parser.StartElementHandler = start
    parser.Parse(xml,True)
    return _apply_edits(xml,edits)


def _cached_conversion(source, temp, phase, common_columns=None, common_counts=None):
    """Only call after a successful full Excel rebuild and save of this copy."""
    with zipfile.ZipFile(source) as old, zipfile.ZipFile(temp,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=3) as new:
        paths, book, rels, chains = _package(old)
        _validate_tables(old)
        # The manual calculation mode was intentionally used by this run. Do not
        # reject it as stale; explicit calcCompleted=false is still rejected.
        replacements = {'xl/workbook.xml':_reset_calculation(old.read('xl/workbook.xml'))}
        chain_paths = {path for _,path in chains}
        if chains:
            for rel,_ in chains: rels.remove(rel)
            replacements['xl/_rels/workbook.xml.rels'] = ET.tostring(rels,encoding='utf-8',xml_declaration=True)
            types = ET.fromstring(old.read('[Content_Types].xml'))
            for item in list(types):
                if item.get('PartName','').lstrip('/') in chain_paths: types.remove(item)
            replacements['[Content_Types].xml'] = ET.tostring(types,encoding='utf-8',xml_declaration=True)
        count = 0
        for info in old.infolist():
            name = info.filename
            if name in chain_paths: continue
            data = old.read(name)
            if name in paths:
                count += 1
                if phase: phase(f'快取轉數值：{count}/{len(paths)} 張工作表')
                title = paths[name]; column = (common_columns or {}).get(title)
                counts = [] if column else None
                try: data = _strip_cached(data,common_column=column,counts=counts)
                except CachedValuesUnavailable as exc: raise CachedValuesUnavailable(f'{title}：{exc}') from exc
                if counts is not None and common_counts is not None: common_counts[title] = counts[0]
            elif name in replacements: data = replacements[name]
            new.writestr(info,data,compress_type=zipfile.ZIP_DEFLATED,compresslevel=3)


def convert_xlsx_values(source, destination, *, phase=None, common_columns=None, common_counts=None):
    """Always recalculate a private copy, then freeze its freshly saved caches."""
    source,destination = Path(source).resolve(),Path(destination).resolve()
    if source.suffix.lower() != '.xlsx' or destination.suffix.lower() != '.xlsx':
        raise ValueError('僅支援 XLSX')
    if not source.is_file() or source == destination or destination.exists():
        raise ValueError('來源不存在或輸出已存在；禁止覆寫原檔')
    with zipfile.ZipFile(source) as original:
        _package(original)
        _validate_tables(original)
    started = perf_counter()
    with tempfile.TemporaryDirectory(prefix='.values-',dir=destination.parent) as folder:
        # Keep separate input and output names even when the source is values.xlsx.
        copy_dir = Path(folder)/'excel'; copy_dir.mkdir()
        copy = copy_dir/source.name; temp = Path(folder)/'frozen.xlsx'
        shutil.copyfile(source,copy)
        if phase: phase('Excel 強制完整重算並儲存……')
        _recalculate_with_excel(copy)
        if phase: phase(f'Excel 計算及儲存完成（{perf_counter()-started:.2f} 秒），提取快取數值……')
        _cached_conversion(copy,temp,phase,common_columns,common_counts)
        if destination.exists(): raise FileExistsError(destination)
        # On Windows, rename refuses to overwrite an existing destination.
        temp.rename(destination)
    if phase: phase(f'純數值轉換完成（{perf_counter()-started:.2f} 秒）')
    return destination
