"""Estado global de la app: usuario actual, selección y señales de sincronización."""
from __future__ import annotations

from typing import Dict, Optional

from PySide6.QtCore import QObject, Signal

from models.entities import PERMISSIONS


class AppState(QObject):
    data_changed = Signal(str)          # entidad modificada ("orders", "clients", "all"...)
    user_changed = Signal()
    navigate_requested = Signal(str, int)
    toast_requested = Signal(str, str)  # mensaje, tipo (ok/error/info)

    _instance: Optional["AppState"] = None

    def __init__(self):
        super().__init__()
        self.current_user: Dict = {}
        self.route = "dashboard"
        self.selection: Dict[str, int] = {}   # id seleccionado por módulo
        self.view_state: Dict[str, dict] = {}  # filtros/pestañas por módulo

    @classmethod
    def get(cls) -> "AppState":
        if cls._instance is None:
            cls._instance = AppState()
        return cls._instance

    # --- Usuario y permisos ---
    def set_user(self, user: Dict):
        if user == self.current_user:
            return
        self.current_user = dict(user)
        self.user_changed.emit()

    @property
    def user_name(self) -> str:
        return self.current_user.get("name", "Sistema")

    def can(self, perm: str) -> bool:
        return perm in PERMISSIONS.get(self.current_user.get("role", "Técnico"), set())

    # --- Notificaciones ---
    def notify(self, entity: str):
        self.data_changed.emit(entity)

    def toast(self, message: str, kind: str = "ok"):
        self.toast_requested.emit(message, kind)

    def navigate(self, route: str, record_id: int = 0):
        if record_id:
            self.selection[route] = record_id
        self.navigate_requested.emit(route, record_id)

    def select(self, route: str, record_id: Optional[int]):
        if record_id:
            self.selection[route] = record_id
        else:
            self.selection.pop(route, None)
