from pathlib import Path
import sys, shutil, subprocess
osroot = Path(sys.base_prefix)
out = Path("dist/FileGuard")
rt = out/"runtime"
rt.mkdir(parents=True,exist_ok=True)
for name in ("pythonw.exe","python315.dll","python3.dll","vcruntime140.dll","vcruntime140_1.dll","LICENSE.txt"):
    shutil.copy2(osroot/name,rt)
for name in ("Lib","DLLs","tcl"):
    shutil.copytree(osroot/name,rt/name,dirs_exist_ok=True,ignore=shutil.ignore_patterns(
        "__pycache__","site-packages","test","tests","_test*","idlelib","ensurepip","venv","turtledemo","*.lib","*.pdb"))
for name in ("native","dashboard","fileguard","integrity","monitor","history","smoke"):
    shutil.copy2(name+".py",out)
shutil.copy2("README.md",out)
shutil.copy2("FileGuard-Qt.png",out)
(out/"demo").mkdir(exist_ok=True)
for name in ("notes.txt","settings.txt"):
    shutil.copy2(Path("demo")/name,out/"demo"/name)
packages=Path(".qt-env/Lib/site-packages")
for name in ("shiboken6", "PySide6/support"):
    shutil.copytree(packages/name,out/name,dirs_exist_ok=True,ignore=shutil.ignore_patterns("__pycache__"))
for info in packages.glob("*6*-*.dist-info"):
    if info.name.startswith(("shiboken","pyside")):
        shutil.copytree(info,out/info.name,dirs_exist_ok=True)
qt=packages/"PySide6"
for pattern in ("*.py","QtCore.pyd","QtGui.pyd","QtWidgets.pyd","Qt6Core.dll","Qt6Gui.dll","Qt6Widgets.dll",
                "pyside6.abi3.dll","msvcp*.dll","concrt*.dll","plugins/platforms/qwindows.dll","plugins/styles/*.dll"):
    for path in qt.glob(pattern):
        dest=out/path.relative_to(packages)
        dest.parent.mkdir(parents=True,exist_ok=True)
        shutil.copy2(path,dest)
subprocess.run(["gcc","-municode","-mwindows","-O2","-s","launcher.c","-o",str(out/"FileGuard.exe")],check=True)
subprocess.run([str(out/"FileGuard.exe"),"--self-test"],check=True,timeout=25)
