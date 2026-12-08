# -*- mode: python ; coding: utf-8 -*-
from PyInstaller.utils.hooks import (collect_data_files,
                                     collect_delvewheel_libs_directory)

# pyDEA: logging_config.ini and logo files; licenses/: the licence texts of the
# bundled third-party packages. PuLP no longer ships solver binaries: the solver
# is HiGHS, in the highspy extension module.
datas = collect_data_files('pyDEA') + [('licenses', 'licenses'),
                                       ('License.txt', '.')]

# On Windows highspy loads its C++ runtime from highspy.libs. NumPy ships a DLL
# with the same name in numpy.libs, and PyInstaller's dependency search may
# collect only one of the two copies, so collect highspy.libs explicitly.
datas, binaries = collect_delvewheel_libs_directory('highspy', datas=datas,
                                                    binaries=[])

a = Analysis(
    ['run_pyDEA.py'],
    pathex=[],
    binaries=binaries,
    datas=datas,
    hiddenimports=['logging.handlers', 'highspy'],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=['pytest', 'xlrd'],
    noarchive=False,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='pyDEA',
    debug=False,
    strip=False,
    upx=False,
    console=False,
    icon='pyDEA/pyDEAlogo.ico',
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    name='pyDEA',
)
