from pathlib import Path
import tempfile
import unittest
from fileguard import run


class IntegrityTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name) / "demo"
        self.folder.mkdir()
        self.base = self.folder.parent / "base.json"
        (self.folder / "a").write_bytes(b"abc")
        (self.folder / "b").touch()
        run(self.folder, self.base, True)

    def test_clean(self):
        self.assertEqual(run(self.folder, self.base)[1], [])

    def test_changes(self):
        (self.folder / "a").write_bytes(b"abd")
        (self.folder / "b").unlink()
        (self.folder / "sub").mkdir()
        (self.folder / "sub/c").touch()
        rows = run(self.folder, self.base)[1]
        self.assertEqual([r[:2] for r in rows],
                         [("Modified","a"), ("Deleted","b"), ("Added","sub/c")])

    def test_overwrite(self):
        self.assertRaises(FileExistsError, run, self.folder, self.base, True)

    def test_internal_baseline(self):
        self.assertRaises(ValueError, run, self.folder, self.folder / "base.json", True)

    def test_invalid(self):
        self.base.write_text("{}")
        self.assertRaises(ValueError, run, self.folder, self.base)
import queue
import threading
import monitor


class WatchTests(unittest.TestCase):
    def test_flags(self):
        self.assertTrue(monitor.assess({}, {"sample.PS1":"a"}, "Live")[0]["review"])
        self.assertTrue(all(e["review"] for e in monitor.assess({str(i):"a" for i in range(10)}, {}, "Live")))

    def test_live(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)/"data"
            root.mkdir()
            base = Path(tmp)/"base.json"
            run(root,base,True)
            stop = threading.Event()
            q = queue.Queue()
            alerts = []
            worker = threading.Thread(target=monitor.monitor,args=(root,base,True,stop,q,lambda *a:alerts.append(a)))
            worker.start()
            try:
                def receive(key):
                    kind, value = q.get(timeout=7)
                    self.assertEqual(kind,key,str(value))
                    return value
                log = receive("log")
                self.assertEqual(receive("scan")[2],0)
                path = root/"a&b.cmd"
                path.write_text("demo")
                self.assertEqual(receive("scan")[2],1)
                path.unlink()
                self.assertEqual(receive("scan")[2],0)
            finally:
                stop.set()
                worker.join(5)
            self.assertFalse(worker.is_alive())
            self.assertEqual(alerts,[(1,1),(1,0)])
            report = Path(tmp)/"report.html"
            monitor.export(log,report)
            html = report.read_text(encoding="utf8")
            self.assertIn("a&amp;b.cmd",html)
            self.assertIn("Deleted",html)
            self.assertRaises(FileExistsError,monitor.export,log,report)
import json
import os
from unittest.mock import patch
import integrity
import history


def setUpModule():
    tmp = tempfile.TemporaryDirectory()
    unittest.addModuleCleanup(tmp.cleanup)
    env = patch.dict(os.environ, {"LOCALAPPDATA": tmp.name})
    env.start()
    unittest.addModuleCleanup(env.stop)


class AuthenticationTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.parent = Path(tmp.name)
        self.folder = self.parent / "watched"
        self.folder.mkdir()
        self.base = self.parent / "trusted.json"
        run(self.folder, self.base, True)
        (self.folder / "note.txt").write_text("demo")
        q = queue.Queue()
        monitor.monitor(self.folder,self.base,False,threading.Event(),q)
        self.log = next(self.parent.glob("*.jsonl"))
        self.lines = self.log.read_text().splitlines(True)
        self.assertEqual(len(self.lines),3)

    def test_baseline_edit(self):
        obj = json.loads(self.base.read_text())
        obj["files"]["note.txt"] = "0"*64
        self.base.write_text(json.dumps(obj))
        with self.assertRaisesRegex(ValueError,"Authentication failed"):
            run(self.folder,self.base)

    def test_unsigned(self):
        obj = json.loads(self.base.read_text())
        del obj["mac"]
        self.base.write_text(json.dumps(obj))
        with self.assertRaisesRegex(ValueError,"Unsigned"):
            run(self.folder,self.base)

    def test_history_exclusion(self):
        rows, errors = history.collect(self.parent)
        self.assertEqual(rows[0][1][2],"note.txt")
        self.assertFalse(errors)
        self.log.write_text(self.log.read_text().replace("note.txt","other.txt"))
        rows, errors = history.collect(self.parent)
        self.assertFalse(rows)
        self.assertEqual(len(errors),1)
        self.assertRaises(ValueError,monitor.export,self.log,self.parent/"out.html")
        self.assertFalse((self.parent/"out.html").exists())

    def test_chain(self):
        a,b,c = self.lines
        for lines in ([a,b],[a,c],[b,a,c],[a,b,b,c],[a,b,c,c]):
            with self.subTest(lines=len(lines)):
                self.log.write_text("".join(lines))
                self.assertRaises(ValueError, integrity.read_session, self.log)

    def test_wrong_key(self):
        self.assertRaises(ValueError,integrity.read_session,self.log,bytes(32))

class SeverityTests(unittest.TestCase):
    def test_levels(self):
        rows = monitor.assess({"removed":"a"},{"demo.locked":"b","normal.txt":"c","script.ps1":"d"},"Live")
        self.assertEqual({e["path"]:e["severity"] for e in rows},
                         {"removed":"Medium","demo.locked":"High","normal.txt":"Low","script.ps1":"Medium"})

    def test_bulk_threshold(self):
        for count, expected in [(9,"Medium"),(10,"High")]:
            events = monitor.assess({str(i):"a" for i in range(count)},{},"Live")
            self.assertEqual({item["severity"] for item in events},{expected})
