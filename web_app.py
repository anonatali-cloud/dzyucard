"""
Дзюкард — веб-версия с паролем.
Запуск: streamlit run web_app.py
Пароль: переменная окружения WEB_PASSWORD (по умолчанию "дзюкард2025")
"""
import os
import tempfile
from datetime import date

import streamlit as st

from core import (
    BANKS, load_cards, save_cards, load_history, add_card, mark_paid,
    remove_card, close_period, set_cashback, log_purchase,
    fmt_money, status_text, days_until, by_owner, owner_summary,
    urgent_cards, best_card_for
)
from parsers import recognize_text, parse_by_bank

st.set_page_config(page_title="Дзюкард", page_icon="💳", layout="wide")

# ---------- ПАРОЛЬ ----------

PASSWORD = os.getenv("WEB_PASSWORD", "дзюкард2025")

if "auth" not in st.session_state:
    st.session_state.auth = False

if not st.session_state.auth:
    st.title("🔒 Дзюкард")
    st.caption("Введи пароль для доступа")
    pwd = st.text_input("Пароль", type="password")
    if st.button("Войти", type="primary"):
        if pwd == PASSWORD:
            st.session_state.auth = True
            st.rerun()
        else:
            st.error("❌ Неверный пароль")
    st.stop()

# ---------- ДАЛЬШЕ — ОСНОВНОЙ КОД ----------

cards = load_cards()
history = load_history()

st.sidebar.title("💳 Дзюкард")
if st.sidebar.button("🚪 Выйти"):
    st.session_state.auth = False
    st.rerun()

page = st.sidebar.radio("Раздел", [
    "📊 Обзор", "💳 Карты", "➕ Добавить", "🎯 Чем платить",
    "💰 Кешбек", "📸 Скрин", "👨‍👩‍👧 Семья", "📜 История", "⚙️ Период"
])

urgent = urgent_cards(cards, days=7)
if urgent:
    st.sidebar.markdown("---")
    st.sidebar.markdown("### 🔔 Скоро платить")
    for d, c in urgent[:5]:
        tag = (f"🔥 просрочено на {-d} дн." if d < 0
               else "⏰ сегодня!" if d == 0
               else f"⏳ через {d} дн.")
        st.sidebar.markdown(
            f"**[{c.get('owner', 'Я')}]** {c['name']}  \n"
            f"{fmt_money(c['amount'])} — {tag}"
        )

# ---------- ОБЗОР ----------

if page == "📊 Обзор":
    st.title("📊 Обзор")
    if not cards:
        st.info("Карт нет. Начни с **➕ Добавить**.")
        st.stop()

    unpaid = [c for c in cards if not c["paid"]]
    total_unpaid = sum(c["amount"] for c in unpaid)
    overdue = [c for c in unpaid if days_until(c["due"]) < 0]
    soon = [c for c in unpaid if 0 <= days_until(c["due"]) <= 7]

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Карт", len(cards))
    c2.metric("К оплате", len(unpaid), f"{fmt_money(total_unpaid)}")
    c3.metric("🔥 Просрочено", len(overdue))
    c4.metric("⏳ Скоро", len(soon))

    st.markdown("---")
    if urgent:
        st.subheader("🔔 Ближайшие платежи")
        for d, c in urgent:
            emoji = "🔥" if d < 0 else ("⏰" if d == 0 else ("⚠️" if d <= 3 else "⏳"))
            with st.container(border=True):
                cols = st.columns([3, 2, 2, 1])
                cols[0].markdown(f"**{c['name']}** ({c['bank']}) — _{c.get('owner', 'Я')}_")
                cols[1].markdown(fmt_money(c["amount"]))
                cols[2].markdown(f"{emoji} {status_text(c)}")
                if cols[3].button("✅", key=f"paid_ov_{c['name']}_{c.get('owner')}"):
                    mark_paid(cards, history, c)
                    st.rerun()

# ---------- КАРТЫ ----------

elif page == "💳 Карты":
    st.title("💳 Мои карты")
    if not cards:
        st.info("Карт нет.")
        st.stop()

    for owner, owner_cards in by_owner(cards).items():
        st.subheader(f"👤 {owner}")
        for c in owner_cards:
            with st.container(border=True):
                cols = st.columns([3, 2, 2, 1, 1])
                cols[0].markdown(f"**{c['name']}**\n_{c['bank']}_")
                cols[1].markdown(f"{fmt_money(c['amount'])}\n\nдо {c['due']}")
                cols[2].markdown(status_text(c))
                if not c["paid"]:
                    if cols[3].button("✅", key=f"paid_{c['name']}_{owner}"):
                        mark_paid(cards, history, c)
                        st.rerun()
                if cols[4].button("🗑️", key=f"del_{c['name']}_{owner}"):
                    remove_card(cards, c)
                    st.rerun()
                cb = c.get("cashback", {})
                if cb:
                    cb_text = " | ".join(
                        f"{cat}: {info['rate']}%"
                        + (f" (лимит {fmt_money(info['limit'])})" if info.get("limit") else "")
                        for cat, info in cb.items()
                    )
                    st.caption(f"💰 {cb_text}")

# ---------- ДОБАВИТЬ ----------

elif page == "➕ Добавить":
    st.title("➕ Добавить карту")
    with st.form("add_card"):
        c1, c2 = st.columns(2)
        owner = c1.text_input("Владелец", value="Я")
        bank = c2.selectbox("Банк", BANKS)
        name = st.text_input("Название карты", placeholder="Tinkoff Platinum")
        c3, c4 = st.columns(2)
        amount = c3.number_input("Сумма к оплате, ₽", min_value=0.0, step=100.0)
        due = c4.date_input("Дата платежа", value=date.today())
        min_pay = st.number_input("Мин. платёж, ₽ (0 = нет)", min_value=0.0, step=50.0)
        if st.form_submit_button("Добавить", type="primary"):
            if not name.strip():
                st.error("Введи название")
            else:
                add_card(cards, name.strip(), bank, owner.strip(),
                         amount, due.strftime("%Y-%m-%d"),
                         min_pay if min_pay > 0 else None)
                st.success(f"✅ '{name}' добавлена")
                st.rerun()

# ---------- ЧЕМ ПЛАТИТЬ ----------

elif page == "🎯 Чем платить":
    st.title("🎯 Чем платить")
    if not cards:
        st.info("Сначала добавь карты.")
        st.stop()
    all_cats = sorted(set(cat for c in cards for cat in c.get("cashback", {}).keys()))
    if not all_cats:
        st.warning("Кешбек не настроен. Зайди в **💰 Кешбек**.")
        st.stop()

    category = st.selectbox("Категория", all_cats)
    results = []
    for c in cards:
        cb = c.get("cashback", {}).get(category)
        if cb:
            spent = c.get("spent", {}).get(category, 0.0)
            earned = spent * cb["rate"] / 100
            limit = cb.get("limit", 0.0)
            rem = (limit - earned) if limit else float("inf")
            results.append((cb["rate"], c, earned, limit, rem))
    results.sort(key=lambda x: (-x[0] if x[4] != 0 else 0))

    st.markdown(f"### {category}")
    for rate, c, earned, limit, rem in results:
        with st.container(border=True):
            cols = st.columns([3, 2, 2, 2])
            cols[0].markdown(f"**[{c.get('owner', 'Я')}] {c['name']}**\n_{c['bank']}_")
            cols[1].markdown(f"### {rate}%")
            if limit:
                cols[2].markdown(f"Кешбек: {fmt_money(earned)}\n\nлимит: {fmt_money(limit)}")
                if rem == 0:
                    cols[2].markdown("🔥 **лимит исчерпан**")
            else:
                cols[2].markdown("без лимита")

    best, best_rate = best_card_for(cards, category)
    if best:
        st.success(f"✅ **{best['name']}** ({best['bank']}) — {best_rate}%")
        st.markdown("---")
        st.subheader("🧮 Калькулятор")
        sum_input = st.number_input("Сумма, ₽", min_value=0.0, step=100.0)
        if sum_input > 0:
            st.metric("Кешбек", fmt_money(sum_input * best_rate / 100))

# ---------- КЕШБЕК ----------

elif page == "💰 Кешбек":
    st.title("💰 Управление кешбеком")
    if not cards:
        st.info("Сначала добавь карты.")
        st.stop()

    labels = [f"{c.get('owner', 'Я')} — {c['name']} ({c['bank']})" for c in cards]
    idx = st.selectbox("Карта", range(len(cards)), format_func=lambda i: labels[i])
    card = cards[idx]
    st.subheader(f"Кешбек: {card['name']}")

    current = card.get("cashback", {})
    if current:
        for cat, info in current.items():
            spent = card.get("spent", {}).get(cat, 0.0)
            earned = spent * info["rate"] / 100
            limit = info.get("limit", 0.0)
            col1, col2, col3 = st.columns([3, 3, 2])
            col1.markdown(f"**{cat}** — {info['rate']}%")
            col2.markdown(f"потрачено: {fmt_money(spent)} → {fmt_money(earned)}")
            if limit:
                if earned >= limit:
                    col3.markdown("🔥 лимит")
                else:
                    col3.markdown(f"лимит: {fmt_money(limit)}")
    else:
        st.info("Кешбек не настроен.")

    st.markdown("---")
    st.subheader("➕ Добавить/обновить категорию")
    with st.form("add_cb"):
        c1, c2, c3 = st.columns(3)
        cat = c1.text_input("Категория", placeholder="супермаркеты")
        rate = c2.number_input("Процент", min_value=0.0, max_value=50.0, step=0.5)
        limit = c3.number_input("Лимит, ₽ (0 = без)", min_value=0.0, step=100.0)
        if st.form_submit_button("Сохранить"):
            if cat.strip():
                new_cb = dict(card.get("cashback", {}))
                new_cb[cat.strip().lower()] = {
                    "rate": rate,
                    "limit": limit if limit > 0 else 0.0
                }
                set_cashback(card, new_cb)
                st.success(f"✅ {cat}: {rate}%")
                st.rerun()

    if current:
        st.markdown("---")
        st.subheader("🧾 Записать покупку")
        with st.form("log_purchase"):
            c1, c2 = st.columns(2)
            cat = c1.selectbox("Категория", list(current.keys()))
            amount = c2.number_input("Сумма, ₽", min_value=0.0, step=100.0)
            if st.form_submit_button("Записать"):
                cb_val = log_purchase(card, cat, amount)
                st.success(f"✅ Кешбек: ~{fmt_money(cb_val)}")
                st.rerun()

        if st.button("🗑️ Очистить кешбек"):
            set_cashback(card, {})
            st.rerun()

# ---------- СКРИН ----------

elif page == "📸 Скрин":
    st.title("📸 Загрузить скрин кешбека")
    if not cards:
        st.info("Сначала добавь карты.")
        st.stop()

    uploaded = st.file_uploader("Скрин из банка", type=["png", "jpg", "jpeg"])
    if uploaded:
        tmp = os.path.join(tempfile.gettempdir(), f"upload_{uploaded.name}")
        with open(tmp, "wb") as f:
            f.write(uploaded.getvalue())
        with st.spinner("Распознаю..."):
            try:
                text = recognize_text(tmp)
            except Exception as e:
                st.error(f"Ошибка OCR: {e}")
                st.stop()

        st.subheader("📄 Текст")
        st.code(text[:1500])

        labels = [f"{c.get('owner', 'Я')} — {c['name']} ({c['bank']})" for c in cards]
        idx = st.selectbox("К какой карте?", range(len(cards)),
                           format_func=lambda i: labels[i])
        card = cards[idx]
        parsed = parse_by_bank(card["bank"], text)

        st.subheader(f"🔍 Распознано ({card['bank']})")
        if parsed["cashback"]:
            for cat, rate in parsed["cashback"].items():
                st.write(f"• {cat}: **{rate}%**")
        else:
            st.warning("Кешбек не распознан")
        if parsed["limit"]:
            st.write(f"Лимит: **{fmt_money(parsed['limit'])}**")
        if parsed["due"]:
            st.write(f"Дата: **{parsed['due']}**")

        if parsed["cashback"] or parsed["due"]:
            if st.button("✅ Применить", type="primary"):
                if parsed["cashback"]:
                    final = {cat: {"rate": rate, "limit": parsed["limit"] or 0.0}
                             for cat, rate in parsed["cashback"].items()}
                    set_cashback(card, final)
                if parsed["due"]:
                    card["due"] = parsed["due"]
                    card["paid"] = False
                    save_cards(cards)
                st.success("✅ Применено")
                if os.path.exists(tmp):
                    os.remove(tmp)
                st.rerun()

# ---------- СЕМЬЯ ----------

elif page == "👨‍👩‍👧 Семья":
    st.title("👨‍👩‍👧 Сводка по владельцам")
    if not cards:
        st.info("Карт нет.")
        st.stop()
    for owner, s in owner_summary(cards).items():
        with st.container(border=True):
            st.subheader(f"👤 {owner}")
            c1, c2, c3, c4 = st.columns(4)
            c1.metric("Всего", fmt_money(s["total"]))
            c2.metric("✅ Оплачено", fmt_money(s["paid"]))
            c3.metric("⚠️ Осталось", fmt_money(s["unpaid"]))
            c4.metric("🔥 Просрочено", fmt_money(s["overdue"]))

# ---------- ИСТОРИЯ ----------

elif page == "📜 История":
    st.title("📜 История платежей")
    if not history:
        st.info("Пусто.")
        st.stop()
    total = sum(h["amount"] for h in history)
    st.metric("Всего платежей", len(history), fmt_money(total))
    for h in reversed(history[-50:]):
        with st.container(border=True):
            c1, c2, c3, c4 = st.columns([2, 3, 2, 2])
            c1.markdown(f"**{h['paid_at']}**")
            c2.markdown(f"[{h.get('owner', '—')}] {h['card']} ({h['bank']})")
            c3.markdown(fmt_money(h["amount"]))
            c4.markdown(f"до {h['due']}")

# ---------- ПЕРИОД ----------

elif page == "⚙️ Период":
    st.title("⚙️ Управление периодом")
    st.markdown(
        "**Закрыть период** — оплаченные карты сдвигаются на месяц вперёд, "
        "статус сбрасывается, счётчики кешбека обнуляются.\n\n"
        "Делай это в начале нового расчётного месяца."
    )
    paid_count = sum(1 for c in cards if c["paid"])
    st.info(f"Оплачено карт: {paid_count} из {len(cards)}")
    if st.button("🔄 Закрыть период", type="primary"):
        moved = close_period(cards)
        st.success(f"✅ Сдвинуто карт: {moved}")
        st.rerun()