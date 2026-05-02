# -*- mode: python ; coding: utf-8 -*-
import sys
from PyInstaller.utils.hooks import collect_data_files, collect_submodules, collect_dynamic_libs

block_cipher = None

# 收集 PySide2 的所有子模块和数据文件
pyside2_datas = collect_data_files('PySide2', include_py_files=True)
pyside2_binaries = collect_dynamic_libs('PySide2')
pyside2_hiddenimports = collect_submodules('PySide2')

# 收集 pyqtgraph 的数据文件
pyqtgraph_datas = collect_data_files('pyqtgraph')

# 收集 pypylon 的数据文件
pypylon_datas = collect_data_files('pypylon')

a = Analysis(
    ['GUISolarFlux.py'],
    pathex=[],
    binaries=pyside2_binaries,
    datas=[
        ('SolarFluxGUI_z.ui', '.'),
        ('logo.ico', '.'),
        ('Solarflux', 'Solarflux'),
    ] + pyside2_datas + pyqtgraph_datas + pypylon_datas,
    hiddenimports=[
        'PySide2',
        'PySide2.QtCore',
        'PySide2.QtGui',
        'PySide2.QtWidgets',
        'PySide2.QtUiTools',
        'PySide2.QtXml',
        'shiboken2',
        # pypylon
        'pypylon',
        'pypylon.pylon',
        # pyqtgraph
        'pyqtgraph',
        'pyqtgraph.graphicsItems',
        'pyqtgraph.GraphicsScene',
        'pyqtgraph.exporters',
        # numpy 和科学计算
        'numpy',
        'numpy.core',
        'numpy.core._methods',
        'numpy.lib',
        'numpy.lib.format',
        'pandas',
        'pandas._libs',
        'pandas._libs.tslibs',
        # OpenCV
        'cv2',
        # 串口通信
        'serial',
        'serial.tools',
        'serial.tools.list_ports',
        'minimalmodbus',
        # matplotlib
        'matplotlib',
        'matplotlib.pyplot',
        'matplotlib.backends',
        'matplotlib.backends.backend_qt5agg',
        'mpl_toolkits',
        'mpl_toolkits.mplot3d',
        # scipy
        'scipy',
        'scipy.optimize',
        'scipy.special',
        'scipy.special._ufuncs_cxx',
        # sklearn
        'sklearn',
        'sklearn.metrics',
        'sklearn.utils',
        'sklearn.utils._cython_blas',
        # Excel 支持
        'openpyxl',
        'openpyxl.cell',
        'openpyxl.cell._writer',
        'et_xmlfile',
        # 其他
        'threading',
        'struct',
        'math',
        'time',
        'gc',
    ] + pyside2_hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        'tkinter',
        'PyQt5',
        'PyQt6',
    ],
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)

pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

# 单文件打包配置
exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.zipfiles,
    a.datas,
    [],
    name='SolarFluxGUI',
    debug=True,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon='logo.ico',
)
