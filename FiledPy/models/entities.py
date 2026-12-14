"""Entidades y catálogos de valores del dominio (sin Qt)."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import List, Optional

PRIORITIES = {
    "baja": ("Baja", "#8B8A9C"),
    "normal": ("Normal", "#3B82F6"),
    "alta": ("Alta", "#F2711C"),
    "urgente": ("Urgente", "#E5484D"),
}

# Transiciones válidas del flujo de una orden
ORDER_FLOW = {
    "pendiente": ["programado", "en_ejecucion", "en_espera", "cancelado"],
    "programado": ["en_ejecucion", "en_espera", "pendiente", "cancelado"],
    "en_ejecucion": ["en_espera", "completado", "cancelado"],
    "en_espera": ["programado", "en_ejecucion", "cancelado"],
    "completado": ["en_ejecucion"],
    "cancelado": ["pendiente"],
}
ACTIVE_ORDER_STATUSES = ("programado", "en_ejecucion", "en_espera")
OPEN_ORDER_STATUSES = ("pendiente", "programado", "en_ejecucion", "en_espera")

VISIT_STATUSES = {
    "programada": ("Programada", "#3B82F6"),
    "realizada": ("Realizada", "#22A55B"),
    "reprogramada": ("Reprogramada", "#F2711C"),
    "no_atendida": ("No atendida", "#E5484D"),
}

QUOTE_STATUSES = {
    "borrador": ("Borrador", "#8B8A9C"),
    "enviada": ("Enviada", "#3B82F6"),
    "aprobada": ("Aprobada", "#22A55B"),
    "rechazada": ("Rechazada", "#E5484D"),
    "vencida": ("Vencida", "#E8930C"),
}

REPORT_STATUSES = {
    "borrador": ("Borrador", "#E8930C"),
    "finalizado": ("Finalizado", "#22A55B"),
}

TECH_STATUSES = {
    "disponible": ("Disponible", "#22A55B"),
    "asignado": ("Asignado", "#5B4CE6"),
    "inactivo": ("Inactivo", "#8B8A9C"),
}

ROLES = ["Administrador", "Supervisor", "Técnico"]

# Permisos básicos por rol
PERMISSIONS = {
    "Administrador": {"delete", "settings", "approve", "users", "backup"},
    "Supervisor": {"delete", "approve"},
    "Técnico": set(),
}

ATTACHMENT_KINDS = {
    "antes": "Antes",
    "despues": "Después",
    "evidencia": "Evidencia",
    "documento": "Documento",
}

CATALOG_KINDS = ["Material", "Repuesto", "Mano de obra", "Servicio", "Otro"]
UNITS = ["und", "m", "m2", "kg", "l", "h", "glb", "jgo", "rollo", "caja"]


@dataclass
class ListRow:
    """Fila genérica para las listas del panel oscuro."""
    id: int
    title: str
    subtitle: str = ""
    badge: str = ""
    badge_color: str = "#8B8A9C"
    value: str = ""
    initials: str = ""
    avatar_color: str = "#7C6CF2"


@dataclass
class Filters:
    text: str = ""
    status: str = ""
    client_id: Optional[int] = None
    technician_id: Optional[int] = None
    date_from: str = ""
    date_to: str = ""
    tab: str = "all"

    def active_count(self) -> int:
        return sum(1 for v in (self.text, self.status, self.client_id, self.technician_id,
                               self.date_from or None) if v)


@dataclass
class LineItem:
    description: str
    quantity: float = 1.0
    unit_price: float = 0.0
    discount: float = 0.0
    unit: str = "und"
    kind: str = "Material"
    catalog_id: Optional[int] = None
    id: Optional[int] = None

    @property
    def subtotal(self) -> float:
        gross = self.quantity * self.unit_price
        return round(gross - gross * self.discount / 100.0, 2)


@dataclass
class Totals:
    subtotal: float = 0.0
    discount: float = 0.0
    tax: float = 0.0
    total: float = 0.0
    lines: List[LineItem] = field(default_factory=list)


def initials(name: str) -> str:
    parts = [p for p in (name or "").replace(".", " ").split() if p]
    if not parts:
        return "?"
    if len(parts) == 1:
        return parts[0][:2].upper()
    return (parts[0][0] + parts[1][0]).upper()


AVATAR_COLORS = ["#7C6CF2", "#F2994A", "#2BB673", "#3B82F6", "#E5484D", "#C058D8", "#14A3B8"]


def avatar_color(seed: str) -> str:
    return AVATAR_COLORS[sum(ord(c) for c in (seed or "x")) % len(AVATAR_COLORS)]
