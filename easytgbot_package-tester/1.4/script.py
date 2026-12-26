import time

print("=== КРОК 1: print, LiveMessage, edit_message ===")
msg = print("Повідомлення 1: базовий print", sep=" ", end="\n")
time.sleep(0.5)
print("Повідомлення 2: оновлено через print(..., new=False)", new=False)
time.sleep(0.5)
msg.edit("Повідомлення 3: оновлено через LiveMessage.edit()")
time.sleep(0.5)
edit_message(msg, "Повідомлення 4: оновлено через edit_message(msg, ...)")
input("Крок 1 завершено. Натисни кнопку для переходу до КРОКУ 2:", b=["Далі -> Крок 2"], columns=1)

print("=== КРОК 2: input (текст, кнопки, columns, new=False, timeout) ===", new=False)
user_name = input("Введи текст або ім'я:")
choice_btn = input(
    f"Вітаю, {user_name}! Обери кнопку:",
    b=["Опція 1", "Опція 2", "Опція 3", "Опція 4"],
    columns=2,
)
choice_inline = input(
    f"Обрано: {choice_btn}. Перевірка input(..., new=False):",
    b=["Підтвердити", "Ок"],
    row_width=2,
    new=False,
)

print("Перевірка timeout (2 сек) — нічого не вводь:", new=False)
try:
    input("Чекаю 2 секунди...", timeout=2)
    print("Відповідь отримано до таймауту.", new=False)
except TimeoutError as exc:
    print(f"Таймаут спрацював коректно: {exc}", new=False)
input("Крок 2 завершено. Натисни кнопку для переходу до КРОКУ 3:", b=["Далі -> Крок 3"], columns=1)

print("=== КРОК 3: save_state, load_state, resolve_save_path ===", new=False)
state_file = "v14_check_state.json"
note_file = "v14_check_note.txt"
save_state(state_file, {"user": user_name, "btn": choice_btn, "inline": choice_inline, "version": "1.4.0"})
save_state(note_file, "Тестовий файл для перевірки send_document у версії 1.4.0.")

loaded_state = load_state(state_file, default={})
loaded_note = load_state(note_file, default="", as_json=False)
fallback_val = load_state("missing_v14_state.json", default="FALLBACK_OK")
resolved_state_path = resolve_save_path(state_file, for_write=False)

print(
    f"State: {loaded_state}\n"
    f"Note: {loaded_note}\n"
    f"Fallback: {fallback_val}\n"
    f"Path: {resolved_state_path}",
    new=False,
)
input("Крок 3 завершено. Натисни кнопку для переходу до КРОКУ 4:", b=["Далі -> Крок 4"], columns=1)

print("=== КРОК 4: ui_card, LiveCard, кольорові bars, row_items, title_color, bar_bg_color ===", new=False)
cups = ["Чашка 1: ?", "Чашка 2: ?", "Чашка 3: ?"]
card = ui_card(
    title="КАРТКА 1.3 / 1.4",
    items={"Гравець": user_name, "Вибір": choice_btn, "Підтвердження": choice_inline},
    row_items=cups,
    bars={
        "Здоров'я": (90, "#E74C3C"),
        "Мана": (55, "#3498DB"),
        "Енергія": {"value": 75, "color": "#2ECC71"},
        "Базова": 50,
    },
    notes=["Картка створена через ui_card().", "Далі оновимо її через LiveCard.update()."],
    align="center",
    bg_color="#000000",
    fg_color="#FFFFFF",
    title_color="#F1C40F",
    border_color="#888888",
    bar_bg_color="#222222",
    width=640,
    min_height=220,
    caption="Стан картки 1/2",
    new=True,
    filename="v14_test_card.png",
)

cup_pick = input("Обери чашку (1-3) для оновлення картки:", b=["1", "2", "3"], columns=3)
cups[int(cup_pick) - 1] = f"Чашка {cup_pick}: 1"

card.update(
    title="ОНОВЛЕНА КАРТКА",
    items={"Гравець": user_name, "Чашка": cup_pick, "Метод": "LiveCard.update()"},
    row_items=cups,
    bars={
        "Здоров'я": (60, "#E67E22"),
        "Мана": (85, "#9B59B6"),
        "Енергія": {"value": 100, "color": "#2ECC71"},
    },
    notes=f"Оновлено після вибору чашки {cup_pick}.",
    align="right",
    bg_color="#111111",
    fg_color="#ECF0F1",
    title_color="#2ECC71",
    border_color="#2ECC71",
    bar_bg_color="#333333",
    width=640,
    caption="Стан картки 2/2",
)
input("Крок 4 завершено. Натисни кнопку для переходу до КРОКУ 5:", b=["Далі -> Крок 5"], columns=1)

print("=== КРОК 5: render_card, send_photo, send_document ===", new=False)
raw_path = resolve_save_path("v14_direct_card.png", for_write=True)
render_card(
    output_path=raw_path,
    title="RENDER_CARD НАПРЯМУ",
    items={"Користувач": user_name, "Результат": "OK"},
    bars={"Готовність": (100, "#2ECC71")},
    align="left",
    bg_color="#000000",
    fg_color="#FFFFFF",
    title_color="#F39C12",
    bar_bg_color="#222222",
)
send_photo(raw_path, caption="Перевірка send_photo()")
send_document(note_file, caption="Перевірка send_document()")
input("Крок 5 завершено. Натисни кнопку для переходу до КРОКУ 6 (continue_script):", b=["Далі -> Крок 6"], columns=1)

print("=== КРОК 6: continue_script('sub_test.py') та повернення ===", new=False)
continue_script("sub_test.py")
print(f"Повернулися у головний скрипт після sub_test.py! Гравець: {user_name}", new=False)
input("Фінальна перевірка без повідомлення 'Сценарій завершено'. Натисни кнопку:", b=["Завершити перевірку"], columns=1)