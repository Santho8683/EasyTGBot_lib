# EasyTGBot (`easytgbot_lib`) — версія 1.2.0

Оновлена версія бібліотеки для створення ігор та інтерактивних програм у Telegram із живим редагуванням повідомлень, динамічними картками-зображеннями (`ui_card`) і надійним збереженням стану.

Мммм, сучасність на палочці)
Красота.

## Встановлення

Перейди в папку версії `1.2.0` (де лежать `pyproject.toml` та `easytgbot_lib.py`) і виконай:

```bash
pip install --force-reinstall --no-deps .
```

Якщо `pyTelegramBotAPI` або `Pillow` ще не встановлені:

```bash
pip install pyTelegramBotAPI Pillow
```

## Що нового у 1.2.0

- **Динамічні картки-зображення (`ui_card`, `render_card`, `LiveCard`):** малюють мінімалістичну PNG-картку на льоту (за замовчуванням чорний фон `#000000`, білий текст `#FFFFFF`), підтримують автоперенесення тексту, шкали `0..100%` (`bars`), позиціювання (`align`: `"left"`, `"right"`, `"center"`, `"up"`/`"top"`, `"down"`/`"bottom"`), кастомні кольори (`bg_color`, `fg_color`, `border_color`) та оновлення існуючого фото через `edit_message_media` без кнопок під карткою чи з опціональними кнопками нижче.
- **Оновлення кнопок на місці (`input(..., new=False)`):** тепер не лише `print()`, а й `input()` підтримує `new=False`, щоб оновлювати існуюче повідомлення з інлайн-кнопками без спаму новими повідомленнями.
- **Усе з `1.1.0` збережено:** `print(..., new=False)`, `edit_message`, `LiveMessage`, `save_state`, `load_state`, `resolve_save_path` (`saves/` або біля сценарію), медіа-хелпери та фікси шляхів.

## Доступні функції у сценарії (`script.py`)

- `print(*args, sep=" ", end="\n", parse_mode=None, new=True)` — надсилає нове повідомлення або редагує останнє (`new=False`). Повертає об'єкт `LiveMessage`.
- `input(prompt="", b=None, columns=None, row_width=None, timeout=None, new=True)` — чекає текст або натискання інлайн-кнопки. При `new=False` оновлює останнє повідомлення замість надсилання нового.
- `edit_message(target, text, parse_mode=None, reply_markup=None)` — оновлює текст вказаного повідомлення.
- `ui_card(title="СТАТУС", items=None, bars=None, notes=None, buttons=None, button_prompt="Обери дію:", columns=None, align="left", bg_color="#000000", fg_color="#FFFFFF", border_color=None, width=640, min_height=200, caption=None, new=True, target_message_id=None, filename="ui_card.png")` — малює картку-зображення та надсилає або оновлює її. Повертає `LiveCard` (або обране значення кнопки, якщо передано `buttons`).
- `render_card(output_path, title="СТАТУС", items=None, bars=None, notes=None, align="left", bg_color="#000000", fg_color="#FFFFFF", border_color=None, width=640, min_height=200)` — напряму генерує PNG-файл картки без надсилання в Telegram.
- `save_state(filename, data)` — зберігає рядок або JSON-дані у файл стану.
- `load_state(filename, default=None, as_json=True)` — читає файл стану (або повертає `default`, якщо файлу ще немає).
- `resolve_save_path(filename, for_write=False)` — повертає шлях до файлу біля сценарію або в `saves/`.
- `send_photo(file_path, caption=None)`, `send_document(...)`, `send_audio(...)` — надсилають медіафайли (шукають біля сценарію або в `saves/`).

## Швидкий старт

### `main.py`

```python
from easytgbot_lib import Bot

bot = Bot(
    token="ТВІЙ_ТОКЕН",
    script_file="script.py",
    button_columns=1,
    clear_buttons_on_click=True,
)
bot.run()
```

### `script.py`

```python
import time

state = load_state("progress.json", default={"runs": 0, "hp": 100, "name": None})
state["runs"] += 1

if not state.get("name"):
    state["name"] = input("Як тебе звати? (збережемо у saves/progress.json):")

save_state("progress.json", state)

card = ui_card(
    title="ПЕРСОНАЖ",
    items={"Ім'я": state["name"], "Запуск": f"#{state['runs']}"},
    bars={"Здоров'я": state["hp"]},
    notes="Обери дію нижче:",
    align="center",
    bg_color="#000000",
    fg_color="#FFFFFF",
)

choice = input("Обери дію:", b=["Атака", "Лікування", "Втеча"], columns=3)

if choice == "Атака":
    state["hp"] = max(0, state["hp"] - 20)
elif choice == "Лікування":
    state["hp"] = min(100, state["hp"] + 20)

save_state("progress.json", state)

card.update(
    title="ПЕРСОНАЖ",
    items={"Ім'я": state["name"], "Запуск": f"#{state['runs']}"},
    bars={"Здоров'я": state["hp"]},
    notes=f"Обрано: {choice}",
    align="center",
)

print(f"Гравець: {state['name']} | Обрано: {choice}", new=False)
```

## Основні команди бота

- `/start` — запустити або перезапустити сценарій
- `/stop` — зупинити активну сесію

## Примітка

Якщо виникнуть питання: зверніться за допомогою до @Aidol_3 (Telegram), santho8683(Discord)

