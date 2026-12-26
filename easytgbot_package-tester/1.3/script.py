import time
from pathlib import Path

print("=== ТЕСТ 1: print, LiveMessage, edit_message ===")
msg = print("Крок 1: звичайний print", sep=" ", end="\n")
time.sleep(0.8)
print("Крок 2: оновлення через new=False", new=False)
time.sleep(0.8)
msg.edit("Крок 3: оновлення через LiveMessage.edit()")
time.sleep(0.8)
edit_message(msg, "Крок 4: оновлення через edit_message(msg, ...)")
time.sleep(0.8)

print("=== ТЕСТ 2: input (текст, кнопки, columns, new=False, timeout) ===", new=False)
user_name = input("Введи будь-який текст (або ім'я):")
choice_btn = input(
    f"Привіт, {user_name}! Обери кнопку:",
    b=["Варіант A", "Варіант B", "Варіант C", "Варіант D"],
    columns=2,
)
choice_inline = input(
    f"Ти обрав: {choice_btn}. Тепер перевірка input(..., new=False):",
    b=["Ок", "Супер"],
    row_width=2,
    new=False,
)

print(f"Тест timeout (3 сек) — нічого не вводь:", new=False)
try:
    input("Чекаю 3 секунди...", timeout=3)
    print("Ти встиг відповісти до таймауту!", new=False)
except TimeoutError as exc:
    print(f"Таймаут спрацював коректно: {exc}", new=False)
time.sleep(1.2)

print("=== ТЕСТ 3: save_state, load_state, resolve_save_path ===", new=False)
save_file = "full_test_state.json"
text_file = "full_test_note.txt"
save_state(save_file, {"name": user_name, "btn": choice_btn, "inline": choice_inline, "ok": True})
save_state(text_file, "Це тестовий текстовий документ для send_document.")

loaded_json = load_state(save_file, default={})
loaded_txt = load_state(text_file, default="", as_json=False)
missing_val = load_state("not_exists.json", default="DEFAULT_OK")
resolved_p = resolve_save_path(save_file, for_write=False)

print(
    f"JSON: {loaded_json}\n"
    f"TXT: {loaded_txt}\n"
    f"DEFAULT: {missing_val}\n"
    f"PATH: {resolved_p}",
    new=False,
)
time.sleep(1.5)

print("=== ТЕСТ 4: ui_card (align, кольори, row_items, bars, notes, LiveCard) ===")
row_items = ["Чашка 1: ?", "Чашка 2: ?", "Чашка 3: ?"]
card = ui_card(
    title="ЦЕНТР + КОЛЬОРИ 1.3.0",
    items={"Гравець": user_name, "Вибір": choice_btn, "Кнопка": choice_inline},
    row_items=row_items,
    bars={
        "Здоров'я": (85, "#E74C3C"),
        "Мана": (45, "#3498DB"),
        "Витримка": {"value": 70, "color": "#2ECC71"},
        "Стандарт": 55,
    },
    notes=["Перший рядок примітки.", "Другий рядок для перевірки автоперенесення тексту."],
    align="center",
    bg_color="#000000",
    fg_color="#FFFFFF",
    title_color="#F1C40F",
    border_color="#888888",
    bar_bg_color="#222222",
    width=640,
    min_height=220,
    caption="Картка 1/3 (align='center')",
    new=True,
    filename="test_card.png",
)
time.sleep(1.5)

row_items[1] = "Чашка 2: 1"
card.update(
    title="ОНОВЛЕНА КАРТКА (right)",
    items={"Гравець": user_name, "Статус": "LiveCard.update()"},
    row_items=row_items,
    bars={
        "Здоров'я": (40, "#E67E22"),
        "Мана": (95, "#9B59B6"),
        "Витримка": {"value": 100, "color": "#2ECC71"},
    },
    notes="Оновлено через edit_message_media без спаму новим фото.",
    align="right",
    bg_color="#111111",
    fg_color="#ECF0F1",
    title_color="#2ECC71",
    border_color="#2ECC71",
    bar_bg_color="#333333",
    width=640,
    caption="Картка 2/3 (align='right')",
)
time.sleep(1.5)

btn_from_card = ui_card(
    title="КАРТКА З КНОПКАМИ (bottom)",
    items={"Режим": "buttons у ui_card"},
    row_items={"A": 1, "B": 5, "C": 1},
    bars={"Прогрес": (100, "#00D2D3")},
    notes="Перевірка align='bottom' та кнопок під карткою.",
    buttons=["Готово", "Супер"],
    button_prompt="Підтверди тест картки з кнопками:",
    columns=2,
    align="bottom",
    bg_color="#000000",
    fg_color="#FFFFFF",
    title_color="#00D2D3",
    border_color="#00D2D3",
    bar_bg_color="#1E1E1E",
    width=640,
    min_height=420,
    caption="Картка 3/3 (align='bottom')",
    new=False,
    filename="test_card.png",
)

print("=== ТЕСТ 5: render_card + send_photo + send_document ===")
raw_card_path = resolve_save_path("raw_rendered_card.png", for_write=True)
render_card(
    output_path=raw_card_path,
    title="RENDER_CARD НАПРЯМУ",
    items={"Тест": "render_card", "Відповідь": btn_from_card},
    bars={"Фінал": (100, "#2ECC71")},
    align="left",
    bg_color="#000000",
    fg_color="#FFFFFF",
    title_color="#F39C12",
    bar_bg_color="#222222",
)
send_photo(raw_card_path, caption="Надіслано через send_photo()")
send_document(text_file, caption="Надіслано через send_document()")

print("=== УСІ ТЕСТИ ЗАВЕРШЕНО ===")