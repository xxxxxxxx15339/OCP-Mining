"""Names shared by every part of the twin."""

ELEMENTS = ("P2O5", "CaO", "MgO", "SO4", "SiO2", "CO2", "Cd")
FAMILIES = ("THT", "HTN-HTM", "MT", "BTR", "BT", "TBT")
MINES = ("SC", "BA", "MEA")  # Sidi Chennane, Beni Amir, MEA
PLANTS = ("Daoui", "BeniAmir", "MEA")
ARCS = (("SC", "Daoui"), ("SC", "BeniAmir"), ("BA", "BeniAmir"), ("MEA", "MEA"))
ROUTES = ("bypass", "LS", "LF")
CLIENTS = ("A", "B", "EXPORT")  # A = client under negotiation, B = all others
CORRIDORS = ("pipeline", "rail")
SITE_NAMES = {
    "SC": "Sidi Chennane",
    "BA": "Beni Amir",
    "MEA": "MEA",
    "Daoui": "Daoui",
    "BeniAmir": "Beni Amir",
    "A": "Client A",
    "B": "Other clients",
    "EXPORT": "Export",
}
# A product class is ("Daoui", "BT", "LS") or ("direct", "SC", "BT").
