from PyInstaller.building.api import PYZ, EXE
from PyInstaller.building.build_main import Analysis

block_cipher = None

a = Analysis(
    ['Main/KickStart.py'],  # 主入口文件
    pathex=['Main', 'GUI'],  # 添加模块搜索路径
    binaries=[],
    datas=[
        ('Data/logo1.ico', 'Data'),  # 图标文件
        ('GUI/*.ui', 'GUI'),  # 包含所有 UI 文件
        ('GUI/*.py', 'GUI'),  # 包含所有 GUI Python 文件
        ('Main/*.py', 'Main'),  # 包含所有 Main Python 文件
    ],
    hiddenimports=[
        'pyvisa',
        'pyvisa_py',
        'numpy',
        'matplotlib',
        'pyqtgraph',
        'PyQt5.QtCore',
        'PyQt5.QtGui',
        'PyQt5.QtWidgets',
        'PyQt5.sip',
        'PyQt5.uic',
        'GUI.KickStartGUI',
        'GUI.connect_dev',
        'GUI.Ui2500',
        'GUI.Widget2500',
        'Main.DataHandler',
        'Main.VirtualTableModel',
        'Main.HistoryManager',
        'Main.Device2400',
        'Main.Device2500',
        'Main.DeviceFactory',
        'Main.DeviceBase',
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        'tkinter',  # 排除不需要的模块
        'PIL',
        'pandas',
    ],
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)

pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.zipfiles,
    a.datas,
    [],
    name='KickStart',  # 生成的 exe 文件名
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,  # 使用 UPX 压缩（可选，减小文件大小）
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,  # 不显示控制台窗口（GUI 程序）
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon='Data/logo1.ico',  # 程序图标（更新为 logo1.ico）
    version_file='version_info.txt',  # 版本信息（可选）
)
