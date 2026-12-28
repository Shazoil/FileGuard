"""FileGuard desktop client. The existing Python monitor owns all scans and logs."""
import os
import sys
import queue
import threading
from pathlib import Path
from datetime import datetime, timezone
from PySide6.QtCore import Qt, QTimer, QRectF, QPointF
from PySide6.QtGui import QColor, QFont, QPainter, QPen, QIcon, QPixmap, QPainterPath
from PySide6.QtWidgets import (QApplication, QWidget, QLabel, QFrame, QHBoxLayout, QVBoxLayout,
    QPushButton, QLineEdit, QComboBox, QTableWidget, QTableWidgetItem, QHeaderView,
    QAbstractItemView, QFileDialog, QMessageBox, QDialog, QTextEdit, QSizePolicy)
from native import dark_title
from fileguard import run
from monitor import monitor, export
from history import collect

COLORS = {"High":"#fa5c70","Medium":"#ecb64c","Low":"#598cf9"}
INK = {"High":"#ff8592","Medium":"#ffce79","Low":"#99bafa"}
CENTER=Qt.AlignmentFlag.AlignCenter
STYLE="""
QWidget {background:#16151e;color:#f1f1fa;font:13px 'Segoe UI'}
QFrame#card > QFrame {background:transparent}
QFrame#card {background:#1e1d28;border:1px solid #333240;border-radius:7px}
QFrame#rail,QFrame#top {background:#111019}
QLabel {background:transparent;border:0}
QPushButton,QComboBox,QLineEdit {background:#272633;border:1px solid #393846;border-radius:5px;padding:6px 11px}
QPushButton {font-weight:600}
QPushButton:hover,QComboBox:hover {background:#343346;border-color:#53536b}
QPushButton:disabled {color:#8b8a9c;background:#201f2a;border-color:#2b2a37}
QPushButton#primary:enabled {background:#386be0;border-color:#467aff;color:white}
QPushButton#primary:hover {background:#4e80f0}
QPushButton#icon {border:0;background:transparent;color:#c0bfd2;font:18px 'Segoe MDL2 Assets';padding:11px}
QPushButton#icon:hover,QPushButton#icon:checked {background:#242d48;color:#8fbaff}
QLineEdit:focus {border-color:#6f96f6}
QComboBox QAbstractItemView {background:#252431;selection-background-color:#344368}
QTableWidget {background:#1e1d28;alternate-background-color:#22212e;border:0;outline:0;selection-background-color:#344165}
QHeaderView::section {background:#2a2937;color:#bdbccf;border:0;padding:6px;font-size:12px;font-weight:600}
QTableWidget::item {padding:3px}
QScrollBar:vertical {width:9px;background:#1b1a24}
QScrollBar::handle:vertical {background:#535268;border-radius:4px;min-height:25px}
QScrollBar::add-line:vertical,QScrollBar::sub-line:vertical {height:0}
QToolTip {background:#302f40;color:white;border:1px solid #434257;padding:4px}
"""

def layout(widget,vertical=False,margin=0,gap=8):
    box=(QVBoxLayout if vertical else QHBoxLayout)(widget)
    box.setContentsMargins(margin,margin,margin,margin)
    box.setSpacing(gap)
    return box

def group(parent,vertical=False,name="",margin=0,gap=8,stretch=0):
    frame=QFrame()
    frame.setObjectName(name)
    parent.addWidget(frame,stretch)
    return layout(frame,vertical,margin,gap)

def text(parent,content,size=13,color="#f1f1fa",weight=400,stretch=0):
    w=QLabel()
    w.setTextFormat(Qt.TextFormat.PlainText)
    w.setText(content)
    w.setStyleSheet(f"font-size:{size}px;color:{color};font-weight:{weight}")
    parent.addWidget(w,stretch)
    return w

def button(parent,caption,callback,name=""):
    b=QPushButton(caption)
    b.setObjectName(name)
    b.setCursor(Qt.CursorShape.PointingHandCursor)
    b.clicked.connect(lambda checked=False:callback())
    parent.addWidget(b)
    return b

def grid(parent,columns):
    w=QTableWidget(0,len(columns))
    w.setHorizontalHeaderLabels(columns)
    w.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
    w.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
    w.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
    w.setAlternatingRowColors(True)
    w.setShowGrid(False)
    w.verticalHeader().hide()
    w.verticalHeader().setDefaultSectionSize(30)
    w.horizontalHeader().setDefaultAlignment(Qt.AlignmentFlag.AlignLeft|Qt.AlignmentFlag.AlignVCenter)
    w.horizontalHeader().setSectionResizeMode(1,QHeaderView.ResizeMode.Stretch)
    w.setMinimumSize(0,0)
    parent.addWidget(w,1)
    return w

def font(size,bold=False):
    f=QFont("Segoe UI")
    f.setPixelSize(size)
    f.setWeight(QFont.Weight.DemiBold if bold else QFont.Weight.Normal)
    return f

def shield():
    bitmap=QPixmap(128,128)
    bitmap.fill(Qt.GlobalColor.transparent)
    p=QPainter(bitmap)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    path=QPainterPath(QPointF(64,5))
    path.lineTo(114,24)
    path.cubicTo(114,73,101,98,64,124)
    path.cubicTo(27,98,14,73,14,24)
    path.closeSubpath()
    p.fillPath(path,QColor("#5285fa"))
    p.setPen(QPen(QColor("white"),9))
    p.drawLine(40,60,58,79)
    p.drawLine(58,79,91,43)
    p.end()
    return QIcon(bitmap)

class Plot(QWidget):
    def __init__(self,ring=False):
        super().__init__()
        self.ring=ring
        self.counts=dict.fromkeys(COLORS,0)
        self.minutes={}
        self.setMinimumHeight(110 if ring else 80)
        self.setSizePolicy(QSizePolicy.Policy.Expanding,QSizePolicy.Policy.Expanding)

    def paintEvent(self,event):
        p=QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        try:
            w,h=self.width(),self.height()
            if self.ring:
                total=sum(self.counts.values())
                r=min(w-12,h-12)*.40
                box=QRectF(w/2-r,h/2-r,2*r,2*r)
                pen=QPen(QColor("#333242"),r*.29)
                pen.setCapStyle(Qt.PenCapStyle.FlatCap)
                p.setPen(pen)
                p.drawEllipse(box)
                angle=90*16
                for level,count in self.counts.items():
                    if not count:continue
                    span=round(5760*count/total)
                    pen.setColor(QColor(COLORS[level]))
                    p.setPen(pen)
                    p.drawArc(box,angle,-max(1,span-(28 if count<total else 0)))
                    angle-=span
                p.setFont(font(max(14,min(34,int(r*.4))),True))
                p.setPen(QColor("#f3f3fa"))
                p.drawText(box.adjusted(0,-7,0,-7),CENTER,f"{total:,}")
                if r>43:
                    p.setFont(font(12))
                    p.setPen(QColor("#b7b6c9"))
                    p.drawText(box.translated(0,17),CENTER,"events")
                return
            end=int(datetime.now(timezone.utc).timestamp()//60)
            data=[self.minutes.get(end-59+i,0) for i in range(60)]
            peak=max(3,((max(data)+2)//3)*3)
            dx=(w-66)/60
            p.setFont(font(11))
            for i in range(4):
                y=10+i*(h-35)/3
                p.setPen(QColor("#363544"))
                p.drawLine(QPointF(38,y),QPointF(w-22,y))
                p.setPen(QColor("#b6b4c9"))
                p.drawText(QRectF(0,y-10,32,20),Qt.AlignmentFlag.AlignRight|Qt.AlignmentFlag.AlignVCenter,str(peak*(3-i)//3))
            for i,n in enumerate(data):
                x=38+(i+.5)*dx
                if i%10==0 or i==59:
                    p.setPen(QColor("#302f3d"))
                    p.drawLine(QPointF(x,10),QPointF(x,h-25))
                    p.setPen(QColor("#b6b4c9"))
                    p.drawText(QRectF(x-23,h-21,46,20),CENTER,datetime.fromtimestamp((end-59+i)*60,timezone.utc).strftime("%H:%M"))
                if n:
                    height=(h-35)*n/peak
                    p.fillRect(QRectF(x-dx*.32,h-25-height,dx*.64,height),QColor("#598cf9"))
            if not any(data):
                p.setPen(QColor("#c5c4d7"))
                p.setFont(font(13))
                p.drawText(self.rect().adjusted(0,0,0,-14),CENTER,"No changes in the last hour")
        finally:
            p.end()


class Dashboard(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("FileGuard   /   CipherVale Systems")
        self.setWindowIcon(shield())
        self.resize(1280,780)
        self.setMinimumSize(1010,645)
        self.folder=Path(__file__).resolve().parent/"demo"
        self.log=None
        self.session=[]
        self.messages=queue.Queue()
        self.stop=threading.Event()
        self.busy=self.closing=False
        shell=layout(self,gap=0)
        rail=group(shell,True,"rail",6,6)
        rail.parentWidget().setFixedWidth(56)
        logo=text(rail,"")
        logo.setPixmap(self.windowIcon().pixmap(34,34))
        logo.setAlignment(CENTER)
        logo.setFixedHeight(48)
        for code,tip,fn in [(0xe80f,"Overview / reset filters",self.clear_filters),(0xe721,"Search events",lambda:self.search.setFocus()),(0xe81c,"History",self.history),(0xe946,"About",self.about)]:
            b=button(rail,chr(code),fn,"icon")
            b.setToolTip(tip)
            if code==0xe80f:
                b.setCheckable(True)
                b.setChecked(True)
        rail.addStretch()
        main=group(shell,True,gap=0,stretch=1)
        top=group(main,name="top",margin=12)
        text(top,"  FileGuard",16,weight=600)
        text(top,"    /    Dashboards    /    File integrity",13,"#bbb9cf",stretch=1)
        text(top,"CIPHERVALE    /    SHA-256   ",11,"#b4b1c8",600)
        body=group(main,True,margin=17,gap=10,stretch=1)
        row=group(body)
        self.actions=[button(row,"Browse",self.browse)]
        self.path=text(row,str(self.folder),13,"#c1bfd3",stretch=1)
        self.path.setSizePolicy(QSizePolicy.Policy.Ignored,QSizePolicy.Policy.Preferred)
        self.path.setToolTip(str(self.folder))
        for name,act in [("Create baseline","create"),("Verify once","verify"),("Start monitoring","watch")]:
            self.actions.append(button(row,name,lambda a=act:self.start(a),"primary" if act=="watch" else ""))
        self.halt=button(row,"Stop",self.stop.set)
        self.halt.setEnabled(False)
        row=group(body)
        text(row,"File integrity findings",25,weight=600,stretch=1)
        text(row,"Files present",12,"#bcbad0")
        self.present=text(row,"—",16,weight=600)
        text(row,"    Baseline differences",12,"#bcbad0")
        self.diff=text(row,"—",16,weight=600)
        self.status=text(body,"Ready   /   Create a trusted baseline or open one to verify.",13,"#bdbbd0")
        self.status.setSizePolicy(QSizePolicy.Policy.Ignored,QSizePolicy.Policy.Preferred)
        row=group(body,stretch=2)
        card=group(row,True,"card",13,2)
        card.parentWidget().setFixedWidth(188)
        text(card,"Total session events",13,weight=600)
        self.total=text(card,"0",46,weight=600,stretch=1)
        self.total.setAlignment(CENTER)
        text(card,"All recorded changes",12,"#bab8cc").setAlignment(CENTER)
        chart=group(row,True,"card",12,5,1)
        header=group(chart)
        text(header,"File changes over time",14,weight=600,stretch=1)
        text(header,"Events per minute   /   UTC",12,"#bcbad0")
        self.chart=Plot()
        chart.addWidget(self.chart,1)
        row=group(body)
        text(row,"Findings by severity",20,weight=600,stretch=1)
        self.level=QComboBox()
        self.level.addItems(["All severities",*COLORS])
        self.change=QComboBox()
        self.change.addItems(["All changes","Added","Modified","Deleted"])
        row.addWidget(self.level)
        row.addWidget(self.change)
        self.search=QLineEdit()
        self.search.setPlaceholderText("Search file changes")
        self.search.setClearButtonEnabled(True)
        self.search.setFixedWidth(210)
        row.addWidget(self.search)
        bottom=group(body,stretch=4)
        stack=group(bottom,True)
        stack.parentWidget().setFixedWidth(121)
        self.cards={}
        for level,color in COLORS.items():
            box=group(stack,True,"card",9,0,1)
            text(box,level,13,weight=600)
            count=button(box,"0",lambda l=level:self.filter_level(l))
            count.setStyleSheet(f"QPushButton{{color:{color};font:600 28px 'Segoe UI';border:0;background:transparent;padding:0}} QPushButton:hover{{background:#2b2a39}}")
            count.setSizePolicy(QSizePolicy.Policy.Expanding,QSizePolicy.Policy.Expanding)
            self.cards[level]=count
        box=group(bottom,True,"card",11)
        box.parentWidget().setFixedWidth(248)
        text(box,"Severity distribution",14,weight=600)
        self.ring=Plot(True)
        self.ring.mousePressEvent=lambda event:self.level.setCurrentIndex(0)
        self.ring.setCursor(Qt.CursorShape.PointingHandCursor)
        box.addWidget(self.ring,1)
        legend=group(box,gap=4)
        self.legend={k:text(legend,k,11,INK[k],600,1) for k in COLORS}
        box=group(bottom,True,"card",9,8,1)
        row=group(box)
        text(row,"Recent file changes",14,weight=600,stretch=1)
        self.matches=text(row,"",12,"#bcbad0")
        self.table=grid(box,["Severity","Relative path","Change","UTC","Source"])
        for i,width in enumerate([79,125,80,76,75]):self.table.setColumnWidth(i,width)
        self.table.cellDoubleClicked.connect(self.details)
        self.empty=QLabel("No file changes recorded",self.table.viewport())
        self.empty.setStyleSheet("color:#c5c3d4")
        self.empty.setAlignment(CENTER)
        self.empty.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.table.viewport().installEventFilter(self)
        row=group(body)
        self.report=button(row,"Export HTML",self.save)
        self.logs=button(row,"Open log folder",lambda:os.startfile(str(self.log.parent)))
        button(row,"Search history",self.history)
        row.addStretch()
        text(row,"Double-click a finding for details",12,"#bdbbd0")
        self.level.currentIndexChanged.connect(self.refresh)
        self.change.currentIndexChanged.connect(self.refresh)
        self.search.textChanged.connect(self.refresh)
        self.reset()
        self.timer=QTimer(self)
        self.timer.timeout.connect(self.pump)
        self.timer.start(120)
        self.clock=QTimer(self)
        self.clock.timeout.connect(self.chart.update)
        self.clock.start(15000)
        dark_title(int(self.winId()))

    def eventFilter(self,obj,event):
        from PySide6.QtCore import QEvent
        if event.type()==QEvent.Type.Resize:
            self.empty.setGeometry(obj.rect())
        return False

    def about(self):
        QMessageBox.information(self,"CipherVale FileGuard","Windows file integrity monitoring\nSHA-256 snapshots and authenticated session history.\n\nSeverity indicates priority for review. It cannot establish malware or intent.")

    def filter_level(self,level):
        self.level.setCurrentIndex(0 if self.level.currentText()==level else self.level.findText(level))

    def clear_filters(self):
        self.search.clear()
        self.change.setCurrentIndex(0)
        self.level.setCurrentIndex(0)

    def reset(self):
        self.log=None
        self.session.clear()
        self.chart.minutes.clear()
        self.chart.update()
        self.report.setEnabled(False)
        self.logs.setEnabled(False)
        self.total.setText("0")
        self.diff.setText("—")
        self.present.setText("—")
        self.clear_filters()
        self.refresh()

    def refresh(self,*args):
        counts=dict.fromkeys(COLORS,0)
        terms=self.search.text().casefold().split()
        choice=self.change.currentText()
        level=self.level.currentText()
        self.visible=[]
        matches=0
        for e in reversed(self.session):
            if self.change.currentIndex() and e["change"]!=choice:continue
            fields=(e["severity"],e["path"],e["change"],e["utc"][11:19],e["phase"])
            haystack=" ".join((*fields,e["review"])).casefold()
            if not all(t in haystack for t in terms):continue
            counts[e["severity"]]+=1
            if self.level.currentIndex() and e["severity"]!=level:continue
            matches+=1
            if matches<=1000:self.visible.append((fields,e))
        self.table.setUpdatesEnabled(False)
        self.table.setRowCount(len(self.visible))
        for row,(fields,e) in enumerate(self.visible):
            for i,value in enumerate(fields):
                item=QTableWidgetItem(value)
                item.setForeground(QColor(INK[e["severity"]] if i==0 else "#dcdbea"))
                self.table.setItem(row,i,item)
        self.table.setUpdatesEnabled(True)
        self.empty.setText("No matching events" if self.session else "No file changes recorded")
        self.empty.setVisible(not self.visible)
        self.matches.setText(f"{len(self.visible):,} of {matches:,} matches")
        self.ring.counts=counts
        self.ring.update()
        for key,n in counts.items():
            self.cards[key].setText(f"{n:,}")
            self.legend[key].setText(f"{key} {n/max(1,sum(counts.values())):.0%}")

    def browse(self):
        folder=QFileDialog.getExistingDirectory(self,"Choose a folder",str(self.folder))
        if folder:
            self.reset()
            self.folder=Path(folder)
            self.path.setText(folder)
            self.path.setToolTip(folder)
            self.status.setText("Ready   /   Choose a baseline action.")

    def start(self,action,filename=None):
        if not filename:
            dialog=QFileDialog.getSaveFileName if action=="create" else QFileDialog.getOpenFileName
            filename=dialog(self,"Choose a baseline outside the monitored folder",str(self.folder.parent),"Baseline (*.json)")[0]
        if not filename:return
        self.reset()
        self.busy=True
        self.stop.clear()
        for b in self.actions:b.setEnabled(False)
        self.halt.setEnabled(action=="watch")
        self.status.setText("Scanning   /   "+Path(filename).name)
        def work():
            if action!="create":
                monitor(self.folder,filename,action=="watch",self.stop,self.messages)
                return
            try:self.messages.put(("status",run(self.folder,filename,True)[0]))
            except Exception as exc:self.messages.put(("error",str(exc)))
            finally:self.messages.put(("done",None))
        threading.Thread(target=work).start()

    def pump(self):
        while not self.messages.empty():
            key,data=self.messages.get()
            if key=="log":
                self.log=data
                self.logs.setEnabled(True)
            elif key=="scan":
                mode,count,diff,events=data
                if events:
                    self.session.extend(events)
                    for e in events:
                        m=int(datetime.fromisoformat(e["utc"]).timestamp()//60)
                        self.chart.minutes[m]=self.chart.minutes.get(m,0)+1
                    self.chart.update()
                    self.refresh()
                self.present.setText(f"{count:,}")
                self.diff.setText(f"{diff:,}")
                self.total.setText(f"{len(self.session):,}")
                self.status.setText(mode+"   /   "+self.log.name)
            elif key=="done":
                self.busy=False
                if self.closing:
                    self.close()
                    return
                for b in self.actions:b.setEnabled(True)
                self.halt.setEnabled(False)
                self.report.setEnabled(self.log is not None)
                if self.stop.is_set():self.status.setText("Stopped   /   Session available for export")
            else:
                self.status.setText(data)
                if key=="error" and not self.closing:QMessageBox.warning(self,"FileGuard",data)

    def details(self,row,column):
        e=self.visible[row][1]
        self.show_text("Event details","\n\n".join(f"{k.upper()}    {v}" for k,v in e.items() if v))

    def show_text(self,title,content):
        win=QDialog(self)
        win.setWindowTitle(title)
        win.resize(640,390)
        editor=QTextEdit()
        editor.setReadOnly(True)
        editor.setPlainText(content)
        layout(win,margin=14).addWidget(editor)
        dark_title(int(win.winId()))
        win.exec()

    def save(self,path=None):
        source=path or self.log
        name=QFileDialog.getSaveFileName(self,"Export to a new file",str(source.with_suffix(".html")),"HTML (*.html)")[0]
        if not name:return
        try:
            if Path(name).resolve().is_relative_to(self.folder.resolve()):raise ValueError("Export outside the monitored folder.")
            export(source,name)
            QMessageBox.information(self,"Export complete",name)
        except Exception as exc:QMessageBox.warning(self,"Export failed",str(exc))

    def history(self):
        folder=QFileDialog.getExistingDirectory(self,"Select log folder",str(self.log.parent if self.log else self.folder.parent))
        if not folder:return
        win=QDialog(self)
        win.resize(1080,565)
        win.setWindowTitle("Authenticated history")
        box=layout(win,True,14)
        search=QLineEdit()
        search.setPlaceholderText("Search sessions, paths, dates or events")
        box.addWidget(search)
        table=grid(box,["UTC","Path","Event","Review","Folder","Session"])
        for i,width in enumerate((196,180,118,159,124,165)):table.setColumnWidth(i,width)
        foot=group(box)
        status=text(foot,"Authenticating sessions…",stretch=1)
        results=queue.Queue()
        rows,errors,visible=[],[],[]
        def load():
            try:results.put(collect(Path(folder)))
            except Exception as exc:results.put(([],[str(exc)]))
        def refresh():
            visible.clear()
            terms=search.text().casefold().split()
            for path,fields in rows:
                if all(t in " ".join(fields).casefold() for t in terms):
                    visible.append((path,fields))
                    if len(visible)==1000:break
            table.setRowCount(len(visible))
            for i,(_,fields) in enumerate(visible):
                for j,k in enumerate((0,2,1,3,4,5)):table.setItem(i,j,QTableWidgetItem(fields[k]))
            status.setText(f"{len(visible)} shown (limit 1,000)   /   {len(errors)} excluded")
        def finish():
            if results.empty():return
            timer.stop()
            items,failures=results.get()
            rows.extend(items)
            errors.extend(failures)
            refresh()
        timer=QTimer(win)
        timer.timeout.connect(finish)
        timer.start(100)
        threading.Thread(target=load,daemon=True).start()
        search.textChanged.connect(refresh)
        button(foot,"Excluded sessions",lambda:self.show_text("Excluded sessions","\n".join(errors) or "None"))
        button(foot,"Export session",lambda:self.save(visible[table.currentRow()][0]) if table.currentRow()>=0 else QMessageBox.information(win,"History","Select a row first."))
        dark_title(int(win.winId()))
        win.exec()
        timer.stop()
        win.deleteLater()

    def closeEvent(self,event):
        if self.busy:
            self.closing=True
            self.stop.set()
            event.ignore()
        else:event.accept()


def application():
    app=QApplication(sys.argv)
    app.setStyle("Fusion")
    app.setStyleSheet(STYLE)
    return app


def gui():
    app=application()
    window=Dashboard()
    window.showMaximized()
    dark_title(int(window.winId()))
    app.exec()


if __name__=="__main__":gui()
