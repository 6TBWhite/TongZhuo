"""Windows x64：在安装了 PyInstaller 6.22.3 的构建环境中运行。无需打包整个工程目录。"""
from importlib.metadata import distribution
from pathlib import Path
import os
import subprocess
import sys
import tempfile
from zipfile import ZipFile, ZIP_DEFLATED

SOURCE = Path(__file__).resolve().parent
TITLE = "同桌·通用版"


def build(out):
    if sys.platform != "win32" or sys.maxsize <= 2**32:
        raise SystemExit("请使用 Windows 64 位 Python 构建。")
    out = out.resolve()
    exe = out / (TITLE + ".exe")
    bundle=out/(TITLE+".zip")
    if exe.exists() or bundle.exists():
        raise SystemExit(f"EXE 或 ZIP 已存在，请先另存旧版或指定新的输出目录：{out}")
    sys.path.insert(0, str(SOURCE))
    from room import FILES

    with tempfile.TemporaryDirectory(prefix="tongzhuo-release-") as tmp:
        work = Path(tmp)
        assets = []
        # Do not bundle settings, logs or files dropped into the app directory.
        for _, path in FILES.values():
            if path.parent != SOURCE/"web" or not path.is_file():
                raise FileNotFoundError(path)
            assets.extend(["--add-data", str(path) + os.pathsep + "web"])
        installer = distribution("pyinstaller")
        copying = next(installer.locate_file(x) for x in installer.files if x.name=="COPYING.txt")
        notice = work/"licenses.txt"
        notice.write_text(
            "CPython " + sys.version.split()[0] + "\n\n" +
            (Path(sys.base_prefix)/"LICENSE.txt").read_text("utf-8") +
            "\n\nPyInstaller " + installer.version + "\n\n" + copying.read_text("utf-8"), encoding="utf-8")
        version = work/"version.txt"
        version.write_text("""VSVersionInfo(
  ffi=FixedFileInfo(filevers=(1,2,0,0), prodvers=(1,2,0,0), mask=63, flags=0,
                    OS=0x40004, fileType=1, subtype=0, date=(0,0)),
  kids=[StringFileInfo([StringTable('080404B0',[
    StringStruct('ProductName', '同桌 · 双人德州练习'),
    StringStruct('FileDescription', '同桌 · 通用版'),
    StringStruct('OriginalFilename', '同桌·通用版.exe'),
    StringStruct('InternalName', 'TongZhuo'),
    StringStruct('ProductVersion', '1.2.0'),
    StringStruct('FileVersion', '1.2.0.0')])]),
    VarFileInfo([VarStruct('Translation', [2052,1200])])])""",encoding="utf-8")
        subprocess.run([
            sys.executable, "-I", "-B", "-m", "PyInstaller", "--onefile", "--windowed",
            "--noupx", "--name", TITLE, "--icon", str(SOURCE/"web"/"favicon.ico"),
            "--version-file", str(version), "--distpath", str(out), "--workpath", str(work/"build"),
            "--specpath", str(work), "--log-level", "WARN", "--exclude-module", "tkinter",
            *assets, "--add-data", str(notice) + os.pathsep + ".", str(SOURCE/"同桌.pyw")
        ], cwd=work, env={**os.environ, "PYINSTALLER_CONFIG_DIR":tmp}, check=True)
    # Runnable source only. Never walk a working directory for release files.
    runtime=("同桌.pyw","room.py","model_api.py","poker.py","lesson.py",
             "lookback.py","tablefeel.py","company.py","先读我.md","CHANGELOG.md")
    paths=[SOURCE/name for name in runtime]+[path for _,path in FILES.values()]
    with ZipFile(bundle,"x",compression=ZIP_DEFLATED) as archive:
        for path in paths:
            archive.writestr("同桌/"+path.relative_to(SOURCE).as_posix(),path.read_bytes())
    for path in (exe,bundle):
        print(path.name,path.stat().st_size)


if __name__ == "__main__":
    build(Path(sys.argv[1]) if len(sys.argv)>1 else SOURCE/"dist")
