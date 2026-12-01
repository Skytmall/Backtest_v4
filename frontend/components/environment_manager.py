"""Manage saved ENV templates separately from immutable queued snapshots."""
import json
from pathlib import Path
from copy import deepcopy
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QDialog,QVBoxLayout,QHBoxLayout,QLabel,QLineEdit,QPushButton,QListWidget,QListWidgetItem,QAbstractItemView,QInputDialog,QMessageBox,QFileDialog,QDialogButtonBox,QCheckBox,QPlainTextEdit,QScrollArea,QWidget)
from backend.backtest.backtest_environment import load_environment,save_environment
from backend.backtest.environment_operations import FIELDS,merge_environment,difference_rows
from backend.research.result_labels import display_name


class EnvironmentManager(QDialog):
    def __init__(self,page,parent=None):
        super().__init__(parent or page); self.page=page; self.root=page.settings.output_directory('environments').resolve(); self.root.mkdir(parents=True,exist_ok=True)
        self.setWindowTitle('回測環境管理器'); self.resize(850,570)
        layout=QVBoxLayout(self); layout.addWidget(QLabel('ENV 為研究範本；加入序列後使用獨立快照。修改範本不影響已加入的任務。'))
        self.search=QLineEdit(); self.search.setPlaceholderText('搜尋環境、群組、標籤、股票、策略'); layout.addWidget(self.search)
        self.items=QListWidget(); self.items.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection); layout.addWidget(self.items,1)
        self.notice=QLabel(); self.notice.setWordWrap(True); layout.addWidget(self.notice)
        for actions in ((('儲存目前設定',self.save_current),('載入並編輯',self.load_current),('多選加入任務',self.enqueue),('批次修改',self.batch_edit),('比較差異',self.compare)),(('複製',self.copy),('重新命名／分組',self.rename),('設定標籤',self.tag),('刪除',self.remove),('匯入 ENV',self.import_files),('匯出 ENV',self.export_files),('重新整理',self.refresh))):
            row=QHBoxLayout(); layout.addLayout(row)
            for label,callback in actions:
                b=QPushButton(label); b.clicked.connect(lambda _=False,fn=callback:self.run(fn)); row.addWidget(b)
        layout.addWidget(QLabel('分組方式：儲存或重新命名時輸入「群組/名稱」。運算 Workers、執行模式及結果模式仍由全域設定決定。'))
        buttons=QDialogButtonBox(QDialogButtonBox.StandardButton.Close); buttons.rejected.connect(self.reject); layout.addWidget(buttons)
        self.search.textChanged.connect(self.filter); self.items.itemDoubleClicked.connect(lambda _:self.run(self.load_current)); self.refresh()

    def run(self,fn):
        try:
            if self.page._worker is not None or self.page.task_queue.active: raise ValueError('回測執行中，不能修改環境。')
            fn()
        except Exception as exc: QMessageBox.warning(self,'環境管理',str(exc))

    def _tags(self):
        p=self.root/'.env_tags.json'
        return json.loads(p.read_text(encoding='utf-8')) if p.exists() else {}

    def _write_tags(self,tags):
        p=self.root/'.env_tags.json'; tmp=p.with_suffix('.tmp'); tmp.write_text(json.dumps(tags,ensure_ascii=False,indent=2),encoding='utf-8'); tmp.replace(p)

    def refresh(self):
        self.items.clear(); tags=self._tags(); errors=0
        for path in sorted(self.root.rglob('*.json'))+sorted(self.root.rglob('*.env')):
            if path.name.startswith('.') or not path.is_file() or path.is_symlink() or not path.resolve().is_relative_to(self.root): continue
            try: env=load_environment(path)
            except Exception: errors+=1; continue
            key=path.relative_to(self.root).as_posix(); syms=env.get('instruments') or [env['instrument']]; strategies=env.get('strategies') or [env]; names=', '.join(str(e['strategy_key']) for e in strategies); count=len(syms)*sum(len(e['parameter_sets']) for e in strategies)
            item=QListWidgetItem(f"{key} | {len(syms)} 檔 | {names} | {env.get('start_date','')} ~ {env.get('end_date','')} | {count:,} 組 | {tags.get(key,'')}")
            item.setData(Qt.ItemDataRole.UserRole,str(path)); item.setToolTip(' '.join(syms)); self.items.addItem(item)
        self.notice.setText(f'共 {self.items.count()} 個 ENV；略過 {errors} 個非回測或無效檔案。'); self.filter(self.search.text())

    def filter(self,text):
        for i in range(self.items.count()):
            item=self.items.item(i); item.setHidden(text.casefold() not in (item.text()+' '+item.toolTip()).casefold())

    def paths(self,one=False):
        paths=[self.protected(Path(i.data(Qt.ItemDataRole.UserRole))) for i in self.items.selectedItems() if not i.isHidden()]
        if not paths or (one and len(paths)!=1): raise ValueError('請選取一個 ENV。' if one else '請選取 ENV。')
        return paths

    def protected(self,path):
        protected={self.page.settings.global_path.resolve()}
        global_env=self.page.settings.load_global().get('environment_file')
        if global_env: protected.add(self.page.settings.resolve_path(global_env).resolve())
        if path.resolve() in protected: raise ValueError('不得修改應用程式設定。')
        return path

    def destination(self,title,default='研究環境'):
        name,ok=QInputDialog.getText(self,title,'名稱（可用 群組/名稱）',text=default)
        if not ok:return None
        rel=Path(name.strip().replace('\\','/'))
        if not name.strip() or rel.is_absolute() or any(p in ('..','.') or p.startswith('.') for p in rel.parts): raise ValueError('環境名稱不合法。')
        p=(self.root/rel).with_suffix('.json').resolve()
        if not p.is_relative_to(self.root) or p.name=='.env_tags.json': raise ValueError('環境位置不合法。')
        return self.protected(p)

    def confirm(self,message):
        return QMessageBox.question(self,'確認',message,QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No,QMessageBox.StandardButton.No)==QMessageBox.StandardButton.Yes

    def save_current(self):
        env=self.page._collect_environment_v2(); p=self.destination('儲存目前設定')
        if p and (not p.exists() or self.confirm('覆寫 '+str(p)+'？')): save_environment(p,env); self.refresh()

    def load_current(self):
        self.page._load_environment_parameters(load_environment(self.paths(True)[0])); self.accept()

    def enqueue(self):
        self.page.task_queue.add_paths(self.paths()); self.notice.setText('已將所選 ENV 加入序列任務；原檔不受影響。')

    def copy(self):
        path=self.paths(True)[0]; dest=self.destination('複製 ENV',path.relative_to(self.root).with_suffix('').as_posix()+'_副本')
        if dest:
            if dest.exists(): raise ValueError('目的環境已存在。')
            save_environment(dest,load_environment(path)); self.refresh()

    def rename(self):
        path=self.paths(True)[0]; dest=self.destination('重新命名／分組',path.relative_to(self.root).with_suffix('').as_posix())
        if dest and dest!=path:
            if dest.exists(): raise ValueError('目的環境已存在。')
            tags=self._tags(); key=path.relative_to(self.root).as_posix(); dest.parent.mkdir(parents=True,exist_ok=True); path.rename(dest)
            if key in tags: tags[dest.relative_to(self.root).as_posix()]=tags.pop(key); self._write_tags(tags)
            self.refresh()

    def tag(self):
        paths=self.paths(); text,ok=QInputDialog.getText(self,'設定標籤','輸入標籤（留空清除）')
        if ok:
            tags=self._tags()
            for p in paths: tags[p.relative_to(self.root).as_posix()]=text.strip()
            self._write_tags(tags); self.refresh()

    def remove(self):
        paths=self.paths()
        if self.confirm(f'刪除 {len(paths)} 個 ENV？不影響已加入序列的快照。'):
            tags=self._tags()
            for p in paths: p.unlink(); tags.pop(p.relative_to(self.root).as_posix(),None)
            self._write_tags(tags); self.refresh()

    def import_files(self):
        files,_=QFileDialog.getOpenFileNames(self,'匯入 ENV',str(self.root),'ENV (*.json *.env)')
        for name in files:
            src=Path(name); env=load_environment(src); dest=self.protected(self.root/(src.stem+'.json'))
            if not dest.resolve().is_relative_to(self.root): raise ValueError('環境位置不合法。')
            if src.resolve()==dest.resolve(): continue
            if dest.exists() and not self.confirm('覆寫 '+dest.name+'？'): continue
            save_environment(dest,env)
        self.refresh()

    def export_files(self):
        paths=self.paths(); directory=QFileDialog.getExistingDirectory(self,'匯出 ENV 至資料夾',str(self.root))
        if directory:
            for src in paths:
                dest=self.protected(Path(directory)/src.relative_to(self.root).with_suffix('.json'))
                if src.resolve()==dest.resolve(): continue
                if dest.exists() and not self.confirm('覆寫 '+str(dest)+'？'): continue
                save_environment(dest,load_environment(src))

    def compare(self):
        paths=self.paths()
        if len(paths)<2: raise ValueError('至少選取兩個 ENV。')
        differences=difference_rows([load_environment(p) for p in paths]); dialog=QDialog(self); dialog.setWindowTitle('ENV 設定差異'); dialog.resize(800,560); layout=QVBoxLayout(dialog); view=QPlainTextEdit(); view.setReadOnly(True); layout.addWidget(view)
        view.setPlainText('\n\n'.join(display_name(k)+':\n'+'\n'.join(f'{p.name}: {json.dumps(v,ensure_ascii=False,default=str)}' for p,v in zip(paths,values)) for k,values in differences) or '所選環境設定相同。'); dialog.exec()

    def batch_edit(self):
        paths=self.paths(); source=self.page._collect_environment_v2(); dialog=QDialog(self); dialog.setWindowTitle('以目前回測設定批次修改'); layout=QVBoxLayout(dialog); layout.addWidget(QLabel('僅覆寫勾選的欄位。策略與參數一起更新；未勾選的期間及其他設定保留。')); checks={}
        for key,(name,_) in FIELDS.items():
            cb=QCheckBox(name); layout.addWidget(cb); checks[key]=cb
        buttons=QDialogButtonBox(QDialogButtonBox.StandardButton.Ok|QDialogButtonBox.StandardButton.Cancel); buttons.accepted.connect(dialog.accept); buttons.rejected.connect(dialog.reject); layout.addWidget(buttons)
        if dialog.exec()!=QDialog.DialogCode.Accepted:return
        selected=[k for k,w in checks.items() if w.isChecked()]
        if not selected:return
        # Validate every target before touching any file; preserve original snapshots.
        updates=[(p,merge_environment(load_environment(p),source,selected)) for p in paths]
        if self.confirm(f'將目前設定的指定欄位寫入 {len(paths)} 個 ENV？'):
            for p,env in updates:
                if p.suffix.lower()!='.json': raise ValueError('舊版 .env 請先另存為 .json 後再修改。')
            for p,env in updates: save_environment(p,env)
            self.refresh()
