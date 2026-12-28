"""Test real Qt widgets and the Windows monitor against temporary files only."""
import os
import sys
import time
import tempfile
import ctypes as c
from pathlib import Path
from unittest.mock import patch
import dashboard
import monitor
from history import collect

def check():
    app=dashboard.application()
    if Path("runtime").exists():
        assert Path(sys.prefix).resolve()==Path("runtime").resolve()
        assert Path(sys.modules["PySide6"].__file__).resolve().is_relative_to(Path.cwd())
    with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ,{"LOCALAPPDATA":tmp}), patch.object(monitor.subprocess,"Popen",return_value=None):
        root=Path(tmp)/"test"
        root.mkdir()
        base=Path(tmp)/"trusted.json"
        win=dashboard.Dashboard()
        win.folder=root
        win.showMaximized()
        app.processEvents()
        hwnd=int(win.winId())
        mode=c.c_uint32()
        assert c.windll.dwmapi.DwmGetWindowAttribute(hwnd,20,c.byref(mode),4)==0 and mode.value
        assert abs(win.devicePixelRatioF()*96-c.windll.user32.GetDpiForWindow(hwnd))<1
        def wait(test):
            end=time.monotonic()+8
            while not test():
                app.processEvents()
                time.sleep(.02)
                assert time.monotonic()<end,"GUI timeout"
        try:
            win.start("create",base)
            wait(lambda:not win.busy)
            assert base.exists()
            win.start("watch",base)
            wait(lambda:win.present.text()=="0")
            sample=root/"sample.locked"
            sample.write_text("training")
            wait(lambda:win.total.text()=="1")
            sample.unlink()
            wait(lambda:win.total.text()=="2")
            assert win.diff.text()=="0"
            win.halt.click()
            wait(lambda:not win.busy)
            assert win.report.isEnabled()
            win.cards["High"].click()
            assert win.table.rowCount()==1 and win.ring.counts["Medium"]==1
            win.search.setText("absent")
            assert not win.table.rowCount()
            win.clear_filters()
            win.change.setCurrentText("Deleted")
            assert win.table.rowCount()==1 and sum(win.ring.counts.values())==1
            assert sum(win.chart.minutes.values())==2
            monitor.export(win.log,Path(tmp)/"report.html")
            assert not collect(Path(tmp))[1]
            win.start("verify",base)
            wait(lambda:not win.busy)
            assert win.total.text()=="0"
        finally:
            win.stop.set()
            win.close()
            app.processEvents()

if __name__=="__main__":check()
