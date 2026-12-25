# Backtest_V4

股票策略回測與績效分析工具

## 功能

- 歷史行情資料與策略回測
- 策略參數設定
- 回測績效分析
- 回測結果比較

## Windows 執行版本

從 GitHub Releases 下載 Windows ZIP。

解壓縮完整資料夾後執行：

    Backtest_V4.exe

請保留 _internal 資料夾及其他執行資源。
不需要另外安裝 Python。

## 原始碼執行

建議使用 Python 3.13。

建立虛擬環境：

    py -3.13 -m venv .venv

安裝依賴：

    .venv\Scripts\python.exe -m pip install -r requirements.txt

啟動程式：

    .venv\Scripts\python.exe "frontend\app.py"

## 依賴文件

- requirements.txt：直接依賴及版本
- requirements-build.txt：建置依賴
- DEPENDENCIES.md：依賴辨識結果

## 資料

大型金融資料、原始下載資料、資料庫及執行快取
不隨原始碼或 Windows Release 一併發布。

## 建置方式

Windows / Python 3.13 / PyInstaller onedir

本專案供金融資料研究及策略分析使用。

<!-- WINDOWS-RELEASE-START -->

## Windows portable release

Extract the complete ZIP archive.
Run `Backtest_V4.exe`.
Keep the executable and dependency folders together.
Python installation is not required for the EXE.

## Run from source

```powershell
python -m pip install -r requirements.txt
python launchers/start_gui.py
```

## Build from source

```powershell
python -m pip install -r requirements-build.txt
python -m PyInstaller Backtest_V4.spec
```

## External requirements

XLSX full recalculation and value conversion requires Microsoft Excel desktop and Windows PowerShell.

Runtime datasets are not included in the release.

<!-- WINDOWS-RELEASE-END -->
