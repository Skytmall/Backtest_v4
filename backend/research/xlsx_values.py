"""Excel full recalculation and VBA-equivalent bulk Value2 conversion."""
from pathlib import Path
import base64
import json
import os
import shutil
import subprocess
import tempfile
from time import perf_counter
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
    Write-Output 'BV4_CALC'
    $excel.CalculateFullRebuild()
    while ($excel.CalculationState -ne 0) { Start-Sleep -Milliseconds 250 }
    $columns = ConvertFrom-Json $env:BV4_COMMON_COLUMNS
    $total = $wb.Worksheets.Count
    Write-Output "BV4_SHEETS $total"
    $i = 0
    foreach ($ws in $wb.Worksheets) {
        $range = $ws.UsedRange
        if ($false -ne $range.HasFormula) {
            $range.Value2 = $range.Value2
            if ($false -ne $range.HasFormula) { throw 'Formula remains after Value2 conversion' }
        }
        $property = $columns.PSObject.Properties[$ws.Name]
        if ($null -ne $property) {
            $col = [string]$property.Value
            $last = $range.Row + $range.Rows.Count - 1
            $count = 0
            if ($last -ge 2) {
                $count = [int]$excel.WorksheetFunction.CountIf($ws.Range("${col}2:${col}${last}"), $true)
            }
            $name = [Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes($ws.Name))
            Write-Output "BV4_COUNT $name $count"
        }
        $i++
        $name = [Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes($ws.Name))
        Write-Output "BV4_SHEET $i $total $name"
    }
    Write-Output 'BV4_SAVE'
    $excel.Calculation = -4105
    $wb.Save()
    foreach ($ws in $wb.Worksheets) {
        if ($false -ne $ws.UsedRange.HasFormula) { throw 'Formula remains after saving' }
    }
    $wb.Close($false)
    $wb = $null
    Write-Output 'BV4_DONE'
} finally {
    if ($null -ne $wb) { try { $wb.Close($false) } catch {} }
    if ($null -ne $blank) { try { $blank.Close($false) } catch {} }
    if ($null -ne $excel) {
        try { $excel.Quit() } catch {}
        [void][Runtime.InteropServices.Marshal]::ReleaseComObject($excel)
    }
}
"""


def _excel_values(path, phase, common_columns, common_counts):
    if os.name != 'nt':
        raise RuntimeError('純數值模式需要 Windows 桌面版 Excel')
    env = dict(os.environ, BV4_XLSX_TEMP=str(path),
               BV4_COMMON_COLUMNS=json.dumps(common_columns or {}, ensure_ascii=True))
    encoded = base64.b64encode(_PS.encode('utf-16-le')).decode('ascii')
    started = perf_counter()
    sheet_start = None
    done = False
    errors = []
    with subprocess.Popen(['powershell.exe','-NoProfile','-NonInteractive','-EncodedCommand',encoded],
                          env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                          creationflags=subprocess.CREATE_NO_WINDOW) as proc:
        for raw in proc.stdout:
            line = raw.decode('utf-8',errors='replace').strip()
            if line == 'BV4_CALC':
                if phase: phase('Excel 強制完整重算……（剩餘時間暫無法估算）')
            elif line.startswith('BV4_SHEETS '):
                sheet_start = perf_counter()
                if phase: phase(f'Excel 轉數值：0/{int(line.split()[1])} 張工作表；估算中')
            elif line.startswith('BV4_SHEET '):
                _, n, total, name = line.split()
                n, total = int(n), int(total)
                name = base64.b64decode(name).decode('utf-8')
                elapsed = perf_counter()-sheet_start
                remaining = elapsed/n*(total-n)
                if phase: phase(f'Excel 轉數值：{n}/{total} 張工作表；{name}；預計剩餘 {remaining:.1f} 秒（不含儲存）')
            elif line.startswith('BV4_COUNT '):
                _, name, count = line.split()
                if common_counts is not None:
                    common_counts[base64.b64decode(name).decode('utf-8')] = int(count)
            elif line == 'BV4_SAVE':
                if phase: phase('Excel 儲存純數值 XLSX……（剩餘時間暫無法估算）')
            elif line == 'BV4_DONE':
                done = True
            elif line:
                errors.append(line)
        code = proc.wait()
    if code or not done:
        raise RuntimeError(f'Excel 重算或轉換失敗（{code}）：'+'\n'.join(errors)[-2000:])
    if phase: phase(f'Excel 重算及數值轉換完成（{perf_counter()-started:.2f} 秒）')


def convert_xlsx_values(source, destination, *, phase=None, common_columns=None, common_counts=None):
    """Recalculate and convert a private copy, publishing only on success."""
    source, destination = Path(source).resolve(), Path(destination).resolve()
    if source.suffix.lower() != '.xlsx' or destination.suffix.lower() != '.xlsx':
        raise ValueError('僅支援 XLSX')
    if not source.is_file() or source == destination or destination.exists():
        raise ValueError('來源不存在或輸出已存在；禁止覆寫原檔')
    with zipfile.ZipFile(source) as archive:
        if any(any(x in name.lower() for x in ('signature','vbaproject','externallinks/','connections.xml','querytables/')) for name in archive.namelist()):
            raise ValueError('不支援簽章、巨集、外部連線或外部連結')
    with tempfile.TemporaryDirectory(prefix='.values-',dir=destination.parent) as folder:
        copy = Path(folder)/source.name
        shutil.copyfile(source,copy)
        if phase: phase('Excel 正在開啟暫存活頁簿……')
        _excel_values(copy,phase,common_columns,common_counts)
        if common_columns is not None and (common_counts is None or set(common_counts) != set(common_columns)):
            raise RuntimeError('純數值結果工作表不完整')
        if destination.exists(): raise FileExistsError(destination)
        copy.rename(destination)
    return destination
