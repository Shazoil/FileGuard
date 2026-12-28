"""Windows change signals trigger fresh content checks. No third-party packages."""
import integrity
import ctypes
import json
import os
import subprocess
import time
from datetime import datetime, timezone
from html import escape
from pathlib import Path
from fileguard import scan, compare, load_baseline


def stamp():
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


class Signals:
    def __init__(self, root):
        self.handle = None
        if os.name == "nt":
            dll = ctypes.WinDLL("kernel32", use_last_error=True)
            first = dll.FindFirstChangeNotificationW
            first.argtypes = [ctypes.c_wchar_p, ctypes.c_int, ctypes.c_ulong]
            first.restype = ctypes.c_void_p
            handle = first(str(root), True, 1 | 2 | 8 | 16 | 64)
            if handle and handle != ctypes.c_void_p(-1).value:
                self.handle = ctypes.c_void_p(handle)
                self.dll = dll

    def close(self):
        if self.handle:
            self.dll.FindCloseChangeNotification(self.handle)
            self.handle = None

    def ready(self, stop):
        if not self.handle:
            return not stop.wait(3)
        result = self.dll.WaitForSingleObject(self.handle, 250)
        if result == 258:
            return False
        if result or not self.dll.FindNextChangeNotification(self.handle):
            self.close()
        return not stop.wait(.35)


def notify(count, flags):
    # Only numeric counts go into the fixed PowerShell script.
    script = r"""
    Add-Type -AssemblyName System.Windows.Forms
    Add-Type -AssemblyName System.Drawing
    $icon = New-Object System.Windows.Forms.NotifyIcon
    $icon.Icon = [System.Drawing.SystemIcons]::Warning
    $icon.Visible = $true
    $icon.ShowBalloonTip(5000,'CipherVale FileGuard','%d changes detected. %d flagged for review.',[System.Windows.Forms.ToolTipIcon]::Warning)
    Start-Sleep -Seconds 6
    $icon.Dispose()
    """ % (count, flags)
    exe = Path(os.environ["SystemRoot"]) / "System32/WindowsPowerShell/v1.0/powershell.exe"
    return subprocess.Popen([str(exe), "-NoProfile", "-NonInteractive", "-Command", script],
                            creationflags=subprocess.CREATE_NO_WINDOW)


def assess(old, new, phase):
    rows = compare(old, new)
    events = []
    when = stamp()
    for kind, name, before, after in rows:
        reasons = []
        if len(rows) >= 10:
            reasons.append("10+ changes in one comparison")
        if after and Path(name).suffix.lower() in {".exe",".dll",".bat",".cmd",".ps1",".vbs",".scr",".js",".msi"}:
            reasons.append("Executable or script")
        if after and name.lower().endswith((".locked", ".encrypted")):
            reasons.append("Unusual extension")
        severity = "High" if ("Unusual extension" in reasons or
                              (len(rows) >= 10 and (kind == "Deleted" or "Executable or script" in reasons))) else (
            "Medium" if reasons or kind == "Deleted" else "Low")
        events.append(dict(severity=severity, utc=when, phase=phase, change=kind, path=name,
                           before=before, after=after, review=", ".join(reasons)))
    return events


def monitor(folder, baseline, live, stop, queue, alert=notify):
    signals = None
    popup = None
    try:
        root = Path(folder).resolve(strict=True)
        target = Path(baseline).resolve(strict=True)
        if target.is_relative_to(root):
            raise ValueError("Baseline must be outside the monitored folder.")
        original = previous = load_baseline(root, target)
        if live:
            signals = Signals(root)
        log = target.with_name("FileGuard-" + datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S-%f") + ".jsonl")
        with log.open("x", encoding="utf8") as out:
            key = integrity.get_key()
            previous_tag = "session-v3"
            def record(item):
                nonlocal previous_tag
                previous_tag = integrity.tag(key, previous_tag, item)
                item = dict(item, mac=previous_tag)
                out.write(json.dumps(item) + "\n")
                out.flush()
            record(dict(utc=stamp(), root=str(root), baseline=str(target), live=live))
            queue.put(("log", log))
            phase = "Baseline"
            last = 0
            while not stop.is_set():
                if phase == "Live" and time.monotonic()-last < 30 and not signals.ready(stop):
                    continue
                try:
                    current = scan(root)
                except (ValueError, OSError) as exc:
                    record(dict(utc=stamp(), error=str(exc)))
                    if not live:
                        raise
                    queue.put(("status", f"Incomplete scan. Retrying in 3s | {exc}"))
                    last = 0
                    stop.wait(3)
                    continue
                if stop.is_set():
                    break
                events = assess(previous, current, phase)
                for event in events:
                    record(event)
                mode = "Verified" if not live else ("Watching" if signals.handle else "Polling every 3s")
                queue.put(("scan", (mode, len(current), len(compare(original, current)), events)))
                if live and events and (popup is None or popup.poll() is not None):
                    try:
                        popup = alert(len(events), sum(bool(e["review"]) for e in events))
                    except OSError as exc:
                        record(dict(utc=stamp(), error=str(exc)))
                        queue.put(("status", "Windows notifications unavailable"))
                if not live:
                    break
                previous, phase, last = current, "Live", time.monotonic()
            record(dict(utc=stamp(), finished=True))
    except Exception as exc:
        queue.put(("error", str(exc)))
    finally:
        if signals:
            signals.close()
        queue.put(("done", None))


def export(log, destination):
    items = integrity.read_session(log)
    header = items.pop(0)
    columns = ("utc","phase","change","severity","path","review","before","after")
    with Path(destination).open("x", encoding="utf8") as out:
        out.write('<!doctype html><meta charset=utf-8><title>FileGuard incident report</title>'
                  '<style>body{font:15px Segoe UI,sans-serif;margin:4%;color:#183048}td,th{padding:9px;border-bottom:1px solid #ccc;text-align:left;overflow-wrap:anywhere}th{background:#163448;color:white}table{width:100%;border-collapse:collapse}td:nth-last-child(-n+2){font:12px monospace;width:17%}</style>'
                  '<h1>CipherVale / FileGuard</h1><h2>Integrity events / Session authenticated at export</h2>')
        for key, value in header.items():
            out.write(f"<p><b>{key.upper()}</b> &nbsp; {escape(str(value))}</p>")
        out.write("<p>Exported " + stamp() + " · SHA-256 · Review flags require investigation.</p>")
        out.write("<table><tr>" + "".join(f"<th>{c.upper()}</th>" for c in columns) + "</tr>")
        for item in items:
            if "error" in item:
                out.write('<tr><td colspan="8">Incomplete / ' + escape(item["utc"]+" "+item["error"]) + "</td></tr>")
            elif "change" in item:
                out.write("<tr>" + "".join(f"<td>{escape(item.get(c, "Unrated"))}</td>" for c in columns) + "</tr>")
        out.write("</table>")
