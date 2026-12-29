"""
Дзюкард — общая логика: хранилище, операции, кешбек, семья, защита.
"""
import json
import os
from datetime import datetime, date

DATA_DIR = "data"
CARDS_FILE = os.path.join(DATA_DIR, "cards.json")
HISTORY_FILE = os.path.join(DATA_DIR, "history.json")
CHAT_IDS_FILE = os.path.join(DATA_DIR, "chat_ids.json")
ALLOWED_FILE = os.path.join(DATA_DIR, "allowed_users.json")

BANKS = ["Сбер", "Т-Банк", "Альфа", "Райффайзен", "ВТБ", "Другой"]


def _ensure_dir():
    os.makedirs(DATA_DIR, exist_ok=True)


def _load_json(path, default):
    if not os.path.exists(path):
        return default
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except (json.JSONDecodeError, OSError):
        return default


def _save_json(path, data):
    _ensure_dir()
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def load_cards():
    return migrate(_load_json(CARDS_FILE, []))


def save_cards(cards):
    _save_json(CARDS_FILE, cards)


def load_history():
    return _load_json(HISTORY_FILE, [])


def save_history(history):
    _save_json(HISTORY_FILE, history)


def load_chat_ids():
    return set(_load_json(CHAT_IDS_FILE, []))


def save_chat_ids(ids):
    _save_json(CHAT_IDS_FILE, list(ids))


def migrate(cards):
    for c in cards:
        c.setdefault("owner", "Я")
        c.setdefault("cashback", {})
        c.setdefault("spent", {})
        c.setdefault("paid", False)
        c.setdefault("min_payment", None)
        c.setdefault("bank", "Другой")
    return cards


def load_allowed_users():
    return set(_load_json(ALLOWED_FILE, []))


def save_allowed_users(ids):
    _save_json(ALLOWED_FILE, list(ids))


def is_allowed(chat_id):
    allowed = load_allowed_users()
    if not allowed:
        return True
    return chat_id in allowed


def add_allowed(chat_id):
    allowed = load_allowed_users()
    allowed.add(chat_id)
    save_allowed_users(allowed)
    return allowed


def remove_allowed(chat_id):
    allowed = load_allowed_users()
    allowed.discard(chat_id)
    save_allowed_users(allowed)
    return allowed


def list_allowed():
    return sorted(load_allowed_users())


def days_until(date_str):
    return (datetime.strptime(date_str, "%Y-%m-%d").date() - date.today()).days


def next_month_date(date_str):
    d = datetime.strptime(date_str, "%Y-%m-%d").date()
    year = d.year + (1 if d.month == 12 else 0)
    month = 1 if d.month == 12 else d.month + 1
    for day in range(d.day, 27, -1):
        try:
            return date(year, month, day).strftime("%Y-%m-%d")
        except ValueError:
            continue
    return date(year, month, 28).strftime("%Y-%m-%d")


def fmt_money(x):
    return f"{x:,.2f} ₽".replace(",", " ")


def status_text(card):
    if card["paid"]:
        return "✅ Оплачено"
    d = days_until(card["due"])
    if d < 0:
        return f"🔥 Просрочено на {-d} дн."
    if d == 0:
        return "⏰ Сегодня!"
    if d <= 3:
        return f"⚠️ Через {d} дн."
    if d <= 7:
        return f"⏳ Через {d} дн."
    return f"🟢 Через {d} дн."


def add_card(cards, name, bank, owner, amount, due, min_payment=None):
    cards.append({
        "name": name, "bank": bank, "owner": owner,
        "amount": float(amount), "min_payment": min_payment,
        "due": due, "paid": False, "cashback": {}, "spent": {}
    })
    save_cards(cards)
    return cards


def mark_paid(cards, history, card):
    if card["paid"]:
        return cards, history
    card["paid"] = True
    history.append({
        "card": card["name"], "bank": card["bank"],
        "owner": card.get("owner", "Я"),
        "amount": card["amount"], "due": card["due"],
        "paid_at": date.today().strftime("%Y-%m-%d")
    })
    save_cards(cards)
    save_history(history)
    return cards, history


def remove_card(cards, card):
    cards.remove(card)
    save_cards(cards)
    return cards


def close_period(cards):
    moved = 0
    for c in cards:
        if c["paid"]:
            c["due"] = next_month_date(c["due"])
            c["paid"] = False
            moved += 1
        if c.get("spent"):
            c["spent"] = {}
    save_cards(cards)
    return moved


def set_cashback(card, cashback_dict):
    card["cashback"] = cashback_dict
    card.setdefault("spent", {})
    cards = load_cards()
    for c in cards:
        if c["name"] == card["name"] and c.get("owner") == card.get("owner"):
            c["cashback"] = cashback_dict
            c.setdefault("spent", {})
    save_cards(cards)


def log_purchase(card, category, amount):
    card.setdefault("spent", {})
    card["spent"][category] = card["spent"].get(category, 0.0) + amount
    cards = load_cards()
    for c in cards:
        if c["name"] == card["name"] and c.get("owner") == card.get("owner"):
            c.setdefault("spent", {})
            c["spent"][category] = c["spent"].get(category, 0.0) + amount
    save_cards(cards)
    rate = card.get("cashback", {}).get(category, {}).get("rate", 0)
    return amount * rate / 100


def best_card_for(cards, category):
    results = []
    for c in cards:
        cb = c.get("cashback", {}).get(category)
        if not cb:
            continue
        spent = c.get("spent", {}).get(category, 0.0)
        earned = spent * cb["rate"] / 100
        limit = cb.get("limit", 0.0)
        if limit and earned >= limit:
            continue
        results.append((cb["rate"], c))
    if not results:
        return None, 0
    results.sort(key=lambda x: x[0], reverse=True)
    return results[0][1], results[0][0]


def by_owner(cards):
    result = {}
    for c in cards:
        result.setdefault(c.get("owner", "Я"), []).append(c)
    return result


def owner_summary(cards):
    summary = {}
    for c in cards:
        ow = c.get("owner", "Я")
        s = summary.setdefault(ow, {"total": 0, "paid": 0, "unpaid": 0, "overdue": 0})
        s["total"] += c["amount"]
        if c["paid"]:
            s["paid"] += c["amount"]
        else:
            s["unpaid"] += c["amount"]
            if days_until(c["due"]) < 0:
                s["overdue"] += c["amount"]
    return summary


def urgent_cards(cards, days=3):
    result = [(days_until(c["due"]), c) for c in cards
              if not c["paid"] and days_until(c["due"]) <= days]
    result.sort(key=lambda x: x[0])
    return result


def export_all():
    return {
        "cards": load_cards(),
        "history": load_history(),
        "chat_ids": list(load_chat_ids()),
        "allowed_users": list_allowed(),
        "exported_at": date.today().strftime("%Y-%m-%d")
    }