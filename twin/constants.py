"""Names shared by every part of the twin."""

ELEMENTS = ("P2O5", "CaO", "MgO", "SO4", "SiO2", "CO2", "Cd")
FAMILIES = ("THT", "HTN-HTM", "MT", "BTR", "BT", "TBT")
MINES = ("SC", "BA", "MEA", "DA")  # Sidi Chennane, Beni Amir, MEA, Daoui
PLANTS = ("Daoui", "BeniAmir", "MEA")
ARCS = (("SC", "Daoui"), ("SC", "BeniAmir"), ("BA", "BeniAmir"), ("MEA", "MEA"), ("DA", "Daoui"))
ROUTES = ("bypass", "LS", "LF")
CLIENTS = ("A", "B", "EXPORT")  # A = client under negotiation, B = all others
CORRIDORS = ("pipeline", "rail")
# Cs margin of the Coordinator with margin: it plans this far below each ceiling. With a plan every
# 2 days 0.010 is enough; 0.015 left tonnes missing at the tight ceiling of `tighter`.
CS_MARGIN = 0.010
SITE_NAMES = {
    "SC": "Sidi Chennane",
    "BA": "Beni Amir",
    "MEA": "MEA",
    "DA": "Daoui",
    "Daoui": "Daoui",
    "BeniAmir": "Beni Amir",
    "A": "Client A",
    "B": "Other clients",
    "EXPORT": "Export",
}
# A product class is ("Daoui", "BT", "LS") or ("direct", "SC", "BT").
