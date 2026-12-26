import time

sub_script_code = """print("--- Виконується sub_v2.py (через continue_script) ---")
sub_ans = input("Підтверди повернення у головний тест v2:", b=["Повернутися"], columns=1)
print(f"sub_v2.py завершив роботу з відповіддю: {sub_ans}", new=False)
"""
create_file("sub_v2.py", sub_script_code, overwrite=True)

print("=== КРОК 1: print, LiveMessage, edit_message ===")
msg = print("Повідомлення 1: базовий print", sep=" ", end="\n")
time.sleep(0.5)
print("Повідомлення 2: оновлено через print(..., new=False)", new=False)
time.sleep(0.5)
msg.edit("Повідомлення 3: оновлено через LiveMessage.edit()")
time.sleep(0.5)
edit_message(msg, "Повідомлення 4: оновлено через edit_message(msg, ...)")
input("Крок 1 завершено. Натисни кнопку:", b=["Далі -> Крок 2"], columns=1)

print("=== КРОК 2: input (текст, кнопки, columns, row_width, new=False, timeout) ===", new=False)
user_name = input("Введи текст або ім'я для тесту v2:")
choice_btn = input(
    f"Вітаю, {user_name}! Обери кнопку:",
    b=["Варіант A", "Варіант B", "Варіант C", "Варіант D"],
    columns=2,
)
choice_inline = input(
    f"Обрано: {choice_btn}. Перевірка input(..., new=False):",
    b=["Підтвердити", "Продовжити"],
    row_width=2,
    new=False,
)

print("Перевірка timeout (2 сек) — нічого не вводь:", new=False)
try:
    input("Чекаю 2 секунди...", timeout=2)
    print("Відповідь отримано до таймауту.", new=False)
except TimeoutError as exc:
    print(f"Таймаут спрацював коректно: {exc}", new=False)
input("Крок 2 завершено. Натисни кнопку:", b=["Далі -> Крок 3"], columns=1)

print("=== КРОК 3: save_state, load_state (авто-JSON), resolve_save_path ===", new=False)
save_state("v2_state.json", {"user": user_name, "btn": choice_btn, "inline": choice_inline, "ver": "2.0.0"})
save_state("v2_note.txt", "Звичайний текст у saves/")

st_json = load_state("v2_state.json", default={})
st_txt = load_state("v2_note.txt", default="")
st_missing = load_state("v2_missing.json", default="DEFAULT_OK")
save_full_path = resolve_save_path("v2_state.json", for_write=False)

print(
    f"JSON state: {st_json}\n"
    f"TXT state: {st_txt}\n"
    f"Missing fallback: {st_missing}\n"
    f"Path: {save_full_path}",
    new=False,
)
input("Крок 3 завершено. Натисни кнопку:", b=["Далі -> Крок 4"], columns=1)

print("=== КРОК 4: файли у 2.0 (create_file, write_file, append_file, read_file, edit_file, list_files, file_exists) ===", new=False)
doc_path = create_file("test_doc.txt", "Перший рядок", overwrite=False)
append_file("test_doc.txt", "\nДругий рядок (старий)")
edit_file("test_doc.txt", replace=("(старий)", "(оновлено)"))
doc_content = read_file("test_doc.txt", default="")

cfg_path = create_file("test_config.json", {"player": user_name, "score": 10})
edit_file("test_config.json", updates={"score": 25, "choice": choice_btn})
cfg_data = read_file("test_config.json", default={})

media_path = create_file("test_media.mp3", b"FAKE_MP3_BYTES_V2")
exists_doc = file_exists("test_doc.txt")
exists_media = file_exists("test_media.mp3")
docs_list = list_files("content/documents")
media_list = list_files("content/media")

print(
    f"Doc: {doc_path} -> {doc_content}\n"
    f"JSON auto-read: {cfg_path} -> {cfg_data}\n"
    f"Media: {media_path} (exists={exists_media}, doc_exists={exists_doc})\n"
    f"Docs: {docs_list}\n"
    f"Media: {media_list}",
    new=False,
)
input("Крок 4 завершено. Натисни кнопку:", b=["Далі -> Крок 5"], columns=1)

print("=== КРОК 5: ui_card, LiveCard.update, кольорові bars, row_items, title_color, bar_bg_color ===", new=False)
cups = ["Чашка 1: ?", "Чашка 2: ?", "Чашка 3: ?"]
card = ui_card(
    title="КАРТКА V2.0",
    items={"Гравець": user_name, "Вибір": choice_btn},
    row_items=cups,
    bars={
        "HP": (90, "#E74C3C"),
        "MP": {"value": 60, "color": "#3498DB"},
        "EXP": 75,
    },
    notes="Створено картку у content/media/v2_card.png",
    align="center",
    bg_color="#000000",
    fg_color="#FFFFFF",
    title_color="#F1C40F",
    border_color="#888888",
    bar_bg_color="#222222",
    filename="v2_card.png",
    new=True,
)

cup_choice = input("Обери чашку (1-3) для оновлення картки:", b=["1", "2", "3"], columns=3)
cups[int(cup_choice) - 1] = f"Чашка {cup_choice}: 1"

card.update(
    title="ОНОВЛЕНА КАРТКА V2.0",
    items={"Гравець": user_name, "Чашка": cup_choice},
    row_items=cups,
    bars={
        "HP": (70, "#E67E22"),
        "MP": {"value": 95, "color": "#2ECC71"},
    },
    notes=f"Оновлено після вибору {cup_choice}",
    align="right",
    bg_color="#111111",
    fg_color="#ECF0F1",
    title_color="#2ECC71",
    border_color="#2ECC71",
    bar_bg_color="#333333",
    caption=f"Чашка {cup_choice} відкрита",
)
input("Крок 5 завершено. Натисни кнопку:", b=["Далі -> Крок 6"], columns=1)

print("=== КРОК 6: render_card, send_photo, send_document, send_audio ===", new=False)
direct_card_path = resolve_save_path("v2_direct_render.png", for_write=True)
render_card(
    output_path=direct_card_path,
    title="DIRECT RENDER V2",
    items={"Статус": "OK", "Користувач": user_name},
    bars={"Прогрес": (100, "#2ECC71")},
    title_color="#F39C12",
    bar_bg_color="#222222",
)
send_photo(direct_card_path, caption="Перевірка send_photo()")
send_document("test_config.json", caption="Перевірка send_document() з content/documents/")
send_audio("test_media.mp3", caption="Перевірка send_audio() з content/media/")
input("Крок 6 завершено. Натисни кнопку:", b=["Далі -> Крок 7"], columns=1)

print("=== КРОК 7: continue_script та повернення ===", new=False)
continue_script("sub_v2.py")
print(f"Повернулися у головний тест v2! Користувач: {user_name}", new=False)
input("Фінальна кнопка тесту v2:", b=["Завершити повний тест"], columns=1)
