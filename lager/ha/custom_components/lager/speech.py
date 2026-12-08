"""Antworttexte für Assist („Wo ist …?“)."""
from __future__ import annotations


def _where(item: dict) -> str:
    name = item["name"]
    amount = ""
    if item.get("quantity") is not None:
        amount = f" ({item['quantity']} {item.get('unit') or 'Stück'})"
    if item.get("lent_to"):
        return f"{name}{amount} ist an {item['lent_to']} verliehen"
    if not item.get("location"):
        return f"{name}{amount} hat keinen Lagerort"
    return f"{name}{amount} ist in {item['location'].replace(' › ', ', ')}"


def answer(query: str, total: int, items: list[dict], max_items: int = 3) -> str:
    if not items:
        return f"Zu {query} habe ich im Lager nichts gefunden."
    if total == 1:
        return _where(items[0]) + "."
    shown = "; ".join(_where(i) for i in items[:max_items])
    more = " und weitere – schau in der Lager-App nach." if total > max_items else "."
    return f"Ich habe {total} Treffer: {shown}{more}"
