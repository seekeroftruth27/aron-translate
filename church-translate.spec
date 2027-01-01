# -*- mode: python ; coding: utf-8 -*-
"""
PyInstaller spec for Áron's standalone program: dist/aron-<version>.exe on Windows, dist/aron on Linux.

This build is intended to be self-contained for deployment:
  - bundles Python runtime + dependencies into the executable
  - includes app assets, scripts, and config files
  - produces a single-file .exe for end users

Build with:
    pyinstaller church-translate.spec --distpath dist --noconfirm
"""

import os
import sys

block_cipher = None

# On Windows the program is named for its version (version.txt), aron-3.2.0.exe, so a download list, a
# folder or a warning says which one it is. On Linux the archive it comes in says so (build-linux.yml).
# Nothing in Áron reads this name: a user may rename the file.
with open(os.path.join(SPECPATH, 'version.txt'), encoding='utf-8') as f:
    VERSION = f.read().strip()
NAME = f'aron-{VERSION}' if sys.platform == 'win32' else 'aron'

# NOTE: PyInstaller will bundle the Python runtime and all imported packages into
# the resulting executable, so the app can run on a target Windows machine
# without requiring a separate Python install.
a = Analysis(
    ['launcher.py'],
    pathex=[],
    binaries=[],
    datas=[
        ('app', 'app'),
        ('scripts', 'scripts'),
        ('aron', 'aron'),
        ('config', 'config'),
        ('.env.example', '.'),
        ('lite.env.example', '.'),
        ('version.txt', '.'),
        ('QUICKSTART.pdf', '.'),
    ],
    hiddenimports=[
        'flask',
        'flask_sock',
        'requests',
        'numpy',
        'numpy.fft',
        'numpy.lib.stride_tricks',
        'soundfile',
        'anthropic',
        'httpx',
        'websockets',
        'websockets.sync.client',
        'websockets.sync',
        'websockets.client',
        'ssl',
        'charset_normalizer',
        'idna',
        'certifi',
        # Imported only by files under scripts/ (shipped as data, never analysed):
        # witness_align.py lines an extra ear's text up with a caption.
        'difflib',
        'gzip',
        'heapq',
        'ipaddress',
        'secrets',
        'queue',
        'unicodedata',
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludedimports=[
        # Exclude test/dev dependencies to keep size down
        'pytest',
        'black',
        'isort',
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
    name=NAME,
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=True,
    disable_windowed_traceback=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=None,
)

# Uncomment to also create a windowed version (no console):
# exe_windowed = EXE(
#     pyz,
#     a.scripts,
#     a.binaries,
#     a.zipfiles,
#     a.datas,
#     [],
#     name=NAME + '-windowed',
#     debug=False,
#     console=False,
# )
