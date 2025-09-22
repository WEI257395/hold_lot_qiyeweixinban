# -*- mode: python ; coding: utf-8 -*-

# 这是 Fab Hold Lot 警报工具 v2.0 的【毕业版】打包配置文件
# 它基于一个绝对干净的环境，并包含了所有已知的、必须手动指定的隐藏依赖

a = Analysis(
    ['main_app.py'],
    pathex=[],
    binaries=[],
    datas=[], # 声音已内置

    # 这是我们所有血泪经验的最终结晶！
    hiddenimports=[
        # 基础标准库
        'getpass',
        'secrets',
        'asyncio',
        'uuid',
        'tkinter',

        # 第三方库的特定子模块
        'playsound.playsound_win',

        # --- cryptography 的完整“全家桶”，包含了您的研究成果和我们的发现 ---
        'cryptography',
        'cryptography.x509',
        'cryptography.hazmat',
        'cryptography.hazmat.backends',
        'cryptography.hazmat.backends.openssl',
        'cryptography.hazmat.primitives',
        'cryptography.hazmat.primitives.asymmetric',
        'cryptography.hazmat.primitives.ciphers',
        'cryptography.hazmat.primitives.hashes',
        'cryptography.hazmat.primitives.kdf',
        'cryptography.hazmat.primitives.kdf.pbkdf2hmac', # 我们之前遇到的
        'cryptography.hazmat.primitives.kdf.pbkdf2'      # 您找到的解决方案
    ],

    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='Fab_Hold_Lot_Monitor_v2.0',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=False,
    icon=None
)

coll = COLLECT(
    exe,
    a.binaries,
    a.zipfiles,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name='Fab_Hold_Lot_Monitor_v2.0'
)