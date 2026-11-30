from pathlib import Path
import base64
import os
import shutil
import subprocess
import tempfile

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
    $excel.CalculateFullRebuild()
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


def convert_xlsx_values(source, destination):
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
        from openpyxl import load_workbook
        wb = load_workbook(temp, read_only=True, data_only=False)
        try:
            if any(c.data_type == 'f' for ws in wb.worksheets for row in ws.iter_rows() for c in row):
                raise RuntimeError('驗證失敗：仍存在儲存格公式')
        finally:
            wb.close()
        temp.rename(destination)
    return destination
