# -*- mode: python ; coding: utf-8 -*-

from pathlib import Path

root = Path(SPECPATH).resolve()

a = Analysis(
    [str(root / 'launchers/start_gui.py')],
    pathex=[str(root)],
    binaries=[],
    datas=[('C:\\Users\\Skytmall\\Desktop\\Backtest_v4\\backend\\computing\\backends\\numba.backend.json', 'backend/computing/backends'), ('C:\\Users\\Skytmall\\Desktop\\Backtest_v4\\backend\\computing\\backends\\numpy.backend.json', 'backend/computing/backends'), ('C:\\Users\\Skytmall\\Desktop\\Backtest_v4\\backend\\computing\\backends\\python.backend.json', 'backend/computing/backends'), ('C:\\Users\\Skytmall\\Desktop\\Backtest_v4\\backend\\factors\\registered\\ema.factor.json', 'backend/factors/registered'), ('C:\\Users\\Skytmall\\Desktop\\Backtest_v4\\backend\\factors\\registered\\regression_slope.factor.json', 'backend/factors/registered'), ('C:\\Users\\Skytmall\\Desktop\\Backtest_v4\\backend\\factors\\registered\\sma.factor.json', 'backend/factors/registered'), ('C:\\Users\\Skytmall\\Desktop\\Backtest_v4\\backend\\factors\\registered\\weekly_kd.factor.json', 'backend/factors/registered'), ('C:\\Users\\Skytmall\\Desktop\\Backtest_v4\\backend\\backtest\\numerical\\numerical_backtest.py', 'backend/backtest/numerical'), ('C:\\Users\\Skytmall\\Desktop\\Backtest_v4\\backend\\backtest\\numerical\\numerical_field_view.py', 'backend/backtest/numerical'), ('C:\\Users\\Skytmall\\Desktop\\Backtest_v4\\backend\\backtest\\numerical\\numerical_full_result.py', 'backend/backtest/numerical'), ('C:\\Users\\Skytmall\\Desktop\\Backtest_v4\\backend\\backtest\\numerical\\numerical_jit.py', 'backend/backtest/numerical'), ('C:\\Users\\Skytmall\\Desktop\\Backtest_v4\\backend\\backtest\\numerical\\numerical_market_data.py', 'backend/backtest/numerical'), ('C:\\Users\\Skytmall\\Desktop\\Backtest_v4\\backend\\backtest\\numerical\\numerical_performance.py', 'backend/backtest/numerical'), ('C:\\Users\\Skytmall\\Desktop\\Backtest_v4\\backend\\backtest\\numerical\\numerical_portfolio.py', 'backend/backtest/numerical'), ('C:\\Users\\Skytmall\\Desktop\\Backtest_v4\\backend\\backtest\\numerical\\numerical_precision.py', 'backend/backtest/numerical'), ('C:\\Users\\Skytmall\\Desktop\\Backtest_v4\\backend\\backtest\\numerical\\numerical_result_adapter.py', 'backend/backtest/numerical'), ('C:\\Users\\Skytmall\\Desktop\\Backtest_v4\\backend\\backtest\\numerical\\numerical_strategy.py', 'backend/backtest/numerical'), ('C:\\Users\\Skytmall\\Desktop\\Backtest_v4\\backend\\backtest\\numerical\\numerical_strategy_adapter.py', 'backend/backtest/numerical'), ('C:\\Users\\Skytmall\\Desktop\\Backtest_v4\\backend\\backtest\\numerical\\__init__.py', 'backend/backtest/numerical')],
    hiddenimports=['backend.computing.backends.numba_backend', 'backend.computing.backends.numpy_backend', 'backend.computing.backends.python_backend', 'backend.factors.registered.ema', 'backend.factors.registered.regression_slope', 'backend.factors.registered.sma', 'backend.factors.registered.weekly_kd', 'backend.market.providers.yfinance_provider'],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=['PyQt5', 'PyQt6', 'PySide2'],
    noarchive=False,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='Backtest_V4',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    name='Backtest_V4',
)
