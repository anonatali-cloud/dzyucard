"""
Дзюкард — консольный режим. Запуск: python console.py
"""
import os
from datetime import datetime

from core import (
    BANKS, load_cards, save_cards, load_history, add_card, mark_paid,
    remove_card, close_period, set_cashback, log_purchase,
    fmt_money, days_until, by_owner, owner_summary, urgent_cards
)
from parsers import recognize_text, parse_by_bank

RED = "\033[91m"; YELLOW = "\033[93m"; GREEN = "\033[92m"
CYAN = "\033[96m"; GRAY = "\033[90m"; BOLD = "\033[1m"; RESET = "\033[0m"


def status_console(card):
    d = days_until(card["due"])
    if card["paid"]:
        return f"{GREEN}✅ ОПЛАЧЕНО{RESET}"
    if d < 0:
        return f"{RED}🔥 ПРОСРОЧЕНО на {-d} дн.{RESET}"
    if d == 0:
        return f"{RED}⏰ СЕГОДНЯ{RESET}"
    if d <= 3:
        return f"{YELLOW}⚠️  Осталось {d} дн.{RESET}"
    if d <= 7:
        return f"{CYAN}⏳ Осталось {d} дн.{RESET}"
    return f"{GRAY}Осталось {d} дн.{RESET}"


def _ordered(cards):
    ordered = []
    grouped = by_owner(cards)
    for owner in sorted(grouped.keys()):
        ordered.extend(grouped[owner])
    return ordered


def _pick(cards, prompt="Номер: "):
    try:
        return _ordered(cards)[int(input(prompt)) - 1]
    except (ValueError, IndexError):
        print("❌ Неверный номер.\n")
        return None


def list_cards(cards, owner_filter=None):
    if not cards:
        print("Список пуст.\n")
        return
    filtered = [c for c in cards if not owner_filter or c.get("owner") == owner_filter]
    if not filtered:
        print(f"У '{owner_filter}' нет карт.\n")
        return
    idx = 0
    for owner, owner_cards in by_owner(filtered).items():
        print(f"\n{BOLD}{CYAN}👤 {owner}{RESET}")
        print("=" * 62)
        for c in owner_cards:
            idx += 1
            print(f"{BOLD}{idx}. {c['name']}{RESET} ({c['bank']})")
            extra = f" | Мин. платёж: {fmt_money(c['min_payment'])}" if c.get("min_payment") else ""
            print(f"   Сумма: {fmt_money(c['amount'])}{extra} | До: {c['due']}")
            print(f"   Статус: {status_console(c)}")
            cb = c.get("cashback", {})
            if cb:
                cb_str = ", ".join(f"{cat}:{info['rate']}%" for cat, info in cb.items())
                print(f"   Кешбек: {CYAN}{cb_str}{RESET}")
            print("-" * 62)
    print("=" * 62 + "\n")


def reminders(cards):
    urgent = urgent_cards(cards, days=7)
    if not urgent:
        return
    print(f"\n{BOLD}{RED}🔔 НАПОМИНАНИЯ{RESET}")
    for d, c in urgent:
        tag = (f"{RED}ПРОСРОЧЕНО на {-d} дн.{RESET}" if d < 0
               else f"{RED}СЕГОДНЯ!{RESET}" if d == 0
               else f"{YELLOW}через {d} дн.{RESET}")
        print(f"  • [{c.get('owner', 'Я')}] {c['name']} — {fmt_money(c['amount'])} — {tag}")
    print()


def cmd_add(cards):
    owners = sorted(set(c.get("owner", "Я") for c in cards) | {"Я", "Мама", "Папа"})
    print("\nВладелец:")
    for i, o in enumerate(owners, 1):
        print(f"  {i}. {o}")
    print("  0. Своё имя")
    ow = input("Выбор (Enter = Я): ").strip()
    if ow in ("", "1"):
        owner = "Я"
    elif ow == "0":
        owner = input("Имя: ").strip() or "Я"
    else:
        try:
            owner = owners[int(ow) - 1]
        except (ValueError, IndexError):
            owner = "Я"

    name = input("Название карты: ").strip() or "Карта"
    print(f"{GRAY}Банки: {', '.join(BANKS)}{RESET}")
    bank = input("Банк: ").strip() or "Другой"

    while True:
        try:
            amount = float(input("Сумма (руб): ").strip().replace(",", "."))
            break
        except ValueError:
            print("  ❌ Введите число.")

    while True:
        due = input("Дата (ГГГГ-ММ-ДД): ").strip()
        try:
            datetime.strptime(due, "%Y-%m-%d")
            break
        except ValueError:
            print("  ❌ Формат ГГГГ-ММ-ДД.")

    min_pay_raw = input("Мин. платёж (Enter — пропустить): ").strip()
    try:
        min_pay = float(min_pay_raw.replace(",", ".")) if min_pay_raw else None
    except ValueError:
        min_pay = None

    add_card(cards, name, bank, owner, amount, due, min_pay)
    print(f"{GREEN}✅ '{name}' ({owner}) добавлена.{RESET}\n")


def cmd_mark_paid(cards, history):
    list_cards(cards)
    if not cards:
        return
    c = _pick(cards, "Номер для оплаты: ")
    if not c:
        return
    if c["paid"]:
        print("Уже оплачено.\n")
        return
    mark_paid(cards, history, c)
    print(f"{GREEN}✅ Оплачено.{RESET}\n")


def cmd_remove(cards):
    list_cards(cards)
    if not cards:
        return
    c = _pick(cards, "Номер для удаления: ")
    if not c:
        return
    remove_card(cards, c)
    print(f"🗑️  Удалено: {c['name']}\n")


def cmd_close(cards):
    moved = close_period(cards)
    print(f"{GREEN}🔄 Период закрыт. Сдвинуто карт: {moved}.{RESET}\n")


def cmd_set_cashback(cards):
    list_cards(cards)
    if not cards:
        return
    card = _pick(cards, "Номер карты: ")
    if not card:
        return
    print(f"\nКешбек для {card['name']}")
    print("Формат: супермаркеты:5, АЗС:3, кафе и рестораны:7")
    print(f"  {GRAY}0 — очистить{RESET}")
    raw = input("Кешбек: ").strip()

    if raw == "0":
        set_cashback(card, {})
        print("🗑️  Очищено.\n")
        return

    cb = {}
    for part in raw.split(","):
        if ":" not in part:
            continue
        cat, rate = part.split(":", 1)
        cat = cat.strip().lower()
        if not cat:
            continue
        try:
            cb[cat] = {"rate": float(rate.strip().replace(",", ".")), "limit": 0.0}
        except ValueError:
            print(f"  ⚠️  Пропущено: {part}")

    if not cb:
        print("❌ Ничего не распознано.\n")
        return

    print("\nЛимиты (Enter — без лимита):")
    for cat in list(cb.keys()):
        lim = input(f"  '{cat}' (руб): ").strip()
        if lim:
            try:
                cb[cat]["limit"] = float(lim.replace(",", "."))
            except ValueError:
                pass

    set_cashback(card, cb)
    print(f"{GREEN}✅ Кешбек сохранён ({len(cb)} категорий).{RESET}\n")


def cmd_log_purchase(cards):
    if not cards:
        print("Нет карт.\n")
        return
    list_cards(cards)
    card = _pick(cards, "Номер карты: ")
    if not card:
        return
    if not card.get("cashback"):
        print(f"{YELLOW}У карты не настроен кешбек.{RESET}\n")
        return

    cats = list(card["cashback"].keys())
    print("\nКатегории:")
    for i, cat in enumerate(cats, 1):
        print(f"  {i}. {cat} ({card['cashback'][cat]['rate']}%)")
    try:
        cat = cats[int(input("Номер категории: ")) - 1]
    except (ValueError, IndexError):
        print("❌ Неверный выбор.\n")
        return
    try:
        amount = float(input("Сумма покупки (руб): ").replace(",", "."))
    except ValueError:
        print("❌ Не число.\n")
        return

    cb_val = log_purchase(card, cat, amount)
    rate = card["cashback"][cat]["rate"]
    print(f"{GREEN}✅ Записано. Кешбек: ~{fmt_money(cb_val)} ({rate}%){RESET}\n")


def cmd_hint(cards):
    if not cards:
        print("Нет карт.\n")
        return
    all_cats = sorted(set(cat for c in cards for cat in c.get("cashback", {}).keys()))
    if not all_cats:
        print(f"{YELLOW}Кешбек нигде не настроен.{RESET}\n")
        return

    print(f"\n{BOLD}🎯 ЧЕМ ПЛАТИТЬ{RESET}")
    for i, cat in enumerate(all_cats, 1):
        print(f"  {i}. {cat}")
    try:
        category = all_cats[int(input("Категория: ")) - 1]
    except (ValueError, IndexError):
        print("❌ Неверный выбор.\n")
        return

    results = []
    for c in cards:
        cb = c.get("cashback", {}).get(category)
        if cb:
            spent = c.get("spent", {}).get(category, 0.0)
            earned = spent * cb["rate"] / 100
            limit = cb.get("limit", 0.0)
            rem = (limit - earned) if limit else float("inf")
            results.append((cb["rate"], c, rem, limit, earned))

    if not results:
        print(f"{YELLOW}Нет кешбека в '{category}'.{RESET}\n")
        return

    results.sort(key=lambda x: (-x[0] if x[2] != 0 else 0))
    print(f"\n{BOLD}Категория: {category}{RESET}")
    for rate, c, rem, limit, earned in results:
        extra = ""
        if limit:
            extra = f" | лимит {fmt_money(earned)}/{fmt_money(limit)}"
            if rem == 0:
                extra += f" {RED}(ИСЧЕРПАН){RESET}"
        print(f"  • [{c.get('owner', 'Я')}] {c['name']}: {GREEN}{rate}%{RESET}{extra}")

    best = next((r for r in results if r[2] != 0), None)
    if best:
        print(f"\n{GREEN}✅ Рекомендуем: [{best[1].get('owner', 'Я')}] {best[1]['name']} ({best[0]}%){RESET}\n")
    else:
        print(f"\n{YELLOW}Все лимиты исчерпаны.{RESET}\n")


def cmd_cashback_summary(cards):
    if not cards:
        print("Нет карт.\n")
        return
    print(f"\n{BOLD}💵 КЕШБЕК ЗА ПЕРИОД{RESET}")
    total = 0.0
    for c in cards:
        cb = c.get("cashback", {})
        if not cb:
            continue
        print(f"\n{BOLD}[{c.get('owner', 'Я')}] {c['name']}{RESET}")
        card_total = 0.0
        for cat, info in cb.items():
            spent = c.get("spent", {}).get(cat, 0.0)
            earned = spent * info["rate"] / 100
            limit = info.get("limit", 0.0)
            limit_str = ""
            if limit:
                if earned >= limit:
                    limit_str = f" {RED}(лимит){RESET}"
                    earned = limit
                else:
                    limit_str = f" / лимит {fmt_money(limit)}"
            print(f"  {cat}: {fmt_money(spent)} → {GREEN}{fmt_money(earned)}{RESET}{limit_str}")
            card_total += earned
        print(f"  {BOLD}Итого: {fmt_money(card_total)}{RESET}")
        total += card_total
    print(f"\n{BOLD}{GREEN}Всего: {fmt_money(total)}{RESET}\n")


def cmd_import_screen(cards):
    if not cards:
        print("Сначала добавь карту.\n")
        return
    path = input("Путь к скриншоту: ").strip()
    path = os.path.expanduser(path)
    try:
        text = recognize_text(path)
    except (FileNotFoundError, RuntimeError) as e:
        print(f"❌ {e}\n")
        return

    print(f"\n{BOLD}📄 РАСПОЗНАННЫЙ ТЕКСТ{RESET}")
    print("-" * 50)
    print(text[:1200])
    print("-" * 50)

    list_cards(cards)
    card = _pick(cards, "К какой карте применить? ")
    if not card:
        return

    parsed = parse_by_bank(card["bank"], text)
    cats = parsed["cashback"]
    limit = parsed["limit"]
    due = parsed["due"]

    print(f"\n{BOLD}🔍 РАСПОЗНАНО{RESET}")
    if cats:
        for cat, rate in cats.items():
            print(f"    • {cat}: {rate}%")
    else:
        print("  Кешбек: не распознан")
    print(f"  Лимит: {fmt_money(limit) if limit else '—'}")
    print(f"  Дата: {due or '—'}")

    if not cats and not due:
        print(f"\n{YELLOW}Ничего не распознано. Попробуй скрин чётче.{RESET}\n")
        return

    if cats:
        print("\nКатегории (Enter=ок, число=изменить, n=пропустить):")
        final = {}
        for cat, rate in cats.items():
            ans = input(f"  {cat}: {rate}% — ").strip()
            if ans.lower() == "n":
                continue
            if ans:
                try:
                    rate = float(ans.replace(",", "."))
                except ValueError:
                    pass
            final[cat] = {"rate": rate, "limit": limit or 0.0}
        if final:
            set_cashback(card, final)
            print(f"{GREEN}✅ Кешбек обновлён ({len(final)} категорий).{RESET}")

    if due:
        ans = input(f"  Дата платежа: {due} — ок? (Enter/n): ").strip()
        if ans.lower() != "n":
            card["due"] = due
            card["paid"] = False
            save_cards(cards)
            print(f"{GREEN}✅ Дата обновлена: {due}{RESET}")
    print()


def cmd_list_by_owner(cards):
    if not cards:
        print("Нет карт.\n")
        return
    owners = sorted(set(c.get("owner", "Я") for c in cards))
    print(f"\n{BOLD}Чьи карты показать?{RESET}")
    for i, o in enumerate(owners, 1):
        print(f"  {i}. {o}")
    print(f"  0. Все")
    choice = input("Выбор: ").strip()
    if choice == "0":
        list_cards(cards)
    else:
        try:
            list_cards(cards, owner_filter=owners[int(choice) - 1])
        except (ValueError, IndexError):
            print("❌ Неверный выбор.\n")


def cmd_stats_by_owner(cards):
    print(f"\n{BOLD}👨‍👩‍👧 СВОДКА ПО ВЛАДЕЛЬЦАМ{RESET}")
    print("=" * 62)
    for owner, s in owner_summary(cards).items():
        print(f"\n{BOLD}{CYAN}{owner}{RESET}")
        print(f"  Всего к оплате: {fmt_money(s['total'])}")
        print(f"  {GREEN}Оплачено: {fmt_money(s['paid'])}{RESET}")
        print(f"  {YELLOW}Осталось: {fmt_money(s['unpaid'])}{RESET}")
        if s["overdue"]:
            print(f"  {RED}Просрочено: {fmt_money(s['overdue'])}{RESET}")
    print("=" * 62 + "\n")


def cmd_history(history):
    if not history:
        print("История пуста.\n")
        return
    print(f"\n{BOLD}📜 ИСТОРИЯ ПЛАТЕЖЕЙ{RESET}")
    total = sum(h["amount"] for h in history)
    for h in history[-20:]:
        owner = h.get("owner", "—")
        print(f"  {h['paid_at']} — [{owner}] {h['card']} ({h['bank']}) — {fmt_money(h['amount'])}")
    print(f"\nВсего записей: {len(history)} | Сумма: {fmt_money(total)}\n")


def cmd_stats(cards, history):
    print(f"\n{BOLD}📊 СТАТИСТИКА{RESET}")
    unpaid = [c for c in cards if not c["paid"]]
    total = sum(c["amount"] for c in unpaid)
    overdue = [c for c in unpaid if days_until(c["due"]) < 0]
    soon = [c for c in unpaid if 0 <= days_until(c["due"]) <= 7]
    print(f"  Карт: {len(cards)} | К оплате: {len(unpaid)} ({fmt_money(total)})")
    print(f"  Просрочено: {RED if overdue else GRAY}{len(overdue)}{RESET}")
    print(f"  Скоро (≤7 дн.): {YELLOW if soon else GRAY}{len(soon)}{RESET}")
    if history:
        last = history[-1]
        print(f"  Последний платёж: {last['paid_at']} — {last['card']}")
    print()


def main():
    cards = load_cards()
    history = load_history()
    reminders(cards)

    menu = f"""
{BOLD}╔══════════════════════════════════════╗
║   МЕНЕДЖЕР КРЕДИТОК + КЕШБЕК         ║
╠══════════════════════════════════════╣
║ 1. Показать карты                    ║
║ 2. Добавить карту                    ║
║ 3. Отметить оплату                   ║
║ 4. Удалить карту                     ║
║ 5. Закрыть период (сдвиг дат)        ║
║ 6. История платежей                  ║
║ 7. Статистика                        ║
║ 8. Настроить кешбек                  ║
║ 9. 🎯 Чем платить                     ║
║ 10. Записать покупку                 ║
║ 11. Сводка по кешбеку                ║
║ 12. 📸 Загрузить скрин                ║
║ 13. 👤 Показать по владельцу          ║
║ 14. 👨‍👩‍👧 Сводка по владельцам           ║
║ 0. Выход                             ║
╚══════════════════════════════════════╝{RESET}"""

    while True:
        print(menu)
        ch = input("Выбор: ").strip()
        if ch == "1": list_cards(cards)
        elif ch == "2": cmd_add(cards)
        elif ch == "3": cmd_mark_paid(cards, history)
        elif ch == "4": cmd_remove(cards)
        elif ch == "5": cmd_close(cards)
        elif ch == "6": cmd_history(history)
        elif ch == "7": cmd_stats(cards, history)
        elif ch == "8": cmd_set_cashback(cards)
        elif ch == "9": cmd_hint(cards)
        elif ch == "10": cmd_log_purchase(cards)
        elif ch == "11": cmd_cashback_summary(cards)
        elif ch == "12": cmd_import_screen(cards)
        elif ch == "13": cmd_list_by_owner(cards)
        elif ch == "14": cmd_stats_by_owner(cards)
        elif ch == "0":
            print("Пока! 👋")
            break
        else:
            print("Неизвестный пункт.\n")


if __name__ == "__main__":
    main()