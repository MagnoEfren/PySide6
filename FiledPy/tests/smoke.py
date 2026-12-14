"""Arranque offscreen con datos de prueba y capturas de cada vista."""
from __future__ import annotations
import os, sys, tempfile
from pathlib import Path
os.environ.setdefault("FILEDPY_HOME", tempfile.mkdtemp())
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
errors = []
def hook(t, v, tb):
    import traceback; errors.append("".join(traceback.format_exception(t, v, tb))); sys.__excepthook__(t, v, tb)
sys.excepthook = hook
from PySide6.QtWidgets import QApplication
import theme
app = QApplication([])
theme.load_fonts(); theme.set_scale(1.0); theme.apply(app)
from tests.fixtures import populate
populate()
import main as M
from models.app_state import AppState
from services import settings_service
st = AppState.get(); st.current_user = settings_service.default_user()
win = M.MainWindow(); win.setMinimumSize(1000, 720)
out = Path(os.environ.get("SHOTS", "/tmp/shots")); out.mkdir(exist_ok=True)
sizes = [(1000, 720), (1280, 720), (1920, 1040)]
report = []
for (w, h) in sizes:
    win.resize(w, h); win.show(); app.processEvents(); win._check_scale(); app.processEvents()
    for route, _, _ in M.NAV_ITEMS + [("settings", "", "")]:
        win.go_to(route, animate=False); app.processEvents()
        v = win.views[route]
        v.content.adjustSize(); app.processEvents()
        need = v.content.minimumSizeHint(); vp = v.viewport().size()
        ok = need.height() <= vp.height() and need.width() <= vp.width() and not v.verticalScrollBar().isVisible()
        report.append(f"{w}x{h} {route:12s} need={need.width()}x{need.height()} vp={vp.width()}x{vp.height()} {'OK' if ok else 'FAIL'}")
        win.grab().save(str(out / f"{route}_{w}x{h}.png"))
print("\n".join(report))
print("errores:", len(errors))
for e in errors[:5]: print(e)
