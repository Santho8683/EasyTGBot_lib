# EasyTGBot (`easytgbot_lib`) — версія 1.3.0

Оновлена версія бібліотеки для створення ігор та інтерактивних програм у Telegram із кольоровими шкалами, горизонтальними блоками в картках, живим редагуванням повідомлень і збереженням стану.

Мммм, стилізація на новому рівні!
для карточок)

## Встановлення

Перейди в папку проєкту (де лежать `pyproject.toml` та `easytgbot_lib.py`) і виконай:

```bash
pip install --force-reinstall --no-deps .
```

Якщо `pyTelegramBotAPI` або `Pillow` ще не встановлені:

```bash
pip install pyTelegramBotAPI Pillow
```

## Що нового у 1.3.0

- **Індивідуальні кольорові шкали (`bars`):** для кожної шкали можна задати власний колір через кортеж `(значення, "#колір")` або словник `{"value": значення, "color": "#колір"}` (або передати число для використання кольору тексту за замовчуванням).
- **Додаткові кольори картки:** параметри `title_color` (колір заголовка) та `bar_bg_color` (колір фону шкали).
- **Горизонтальний ряд блоків (`row_items`):** виводить список або словник елементів в один рядок у рамці на картці (зручно для чашок чи варіантів вибору).

## Доступні функції у сценарії (`script.py`)

- `print(*args, sep=" ", end="\n", parse_mode=None, new=True)` — надсилає нове повідомлення або редагує останнє (`new=False`). Повертає `LiveMessage`.
- `input(prompt="", b=None, columns=None, row_width=None, timeout=None, new=True)` — чекає текст або натискання інлайн-кнопки; з `new=False` оновлює останнє повідомлення.
- `edit_message(target, text, parse_mode=None, reply_markup=None)` — оновлює текст вказаного повідомлення.
- `ui_card(...)` — малює та надсилає або оновлює картку-зображення (`new=False`), повертає `LiveCard`.
- `render_card(...)` — зберігає PNG-картку за вказаним шляхом без відправки в Telegram.
- `save_state(filename, data)` — зберігає рядок або JSON-дані біля сценарію чи в `saves/`.
- `load_state(filename, default=None, as_json=True)` — читає файл стану або повертає `default`.
- `resolve_save_path(filename, for_write=False)` — шукає або готує шлях біля сценарію чи в `saves/`.
- `send_photo(file_path, caption=None)`, `send_document(...)`, `send_audio(...)` — надсилають медіафайли.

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
row_items = ["Чашка 1: ?", "Чашка 2: ?", "Чашка 3: ?"]
bars = {
    "Здоров'я": (85, "#E74C3C"),
    "Мана": {"value": 60, "color": "#3498DB"},
}

card = ui_card(
    title="СТАТУС 1.3.0",
    items={"Рівень": 1, "Монети": 50},
    row_items=row_items,
    bars=bars,
    notes="Обери варіант нижче.",
    align="center",
    bg_color="#000000",
    fg_color="#FFFFFF",
    title_color="#F1C40F",
    bar_bg_color="#222222",
    new=True,
)

ans = input("Обери чашку:", b=["1", "2", "3"], columns=3)
row_items[int(ans) - 1] = f"Чашка {ans}: 1"

card.update(
    title="СТАТУС 1.3.0",
    items={"Рівень": 1, "Монети": 75},
    row_items=row_items,
    bars=bars,
    notes=f"Відкрито чашку {ans}.",
    align="center",
    bg_color="#000000",
    fg_color="#FFFFFF",
    title_color="#2ECC71",
    bar_bg_color="#222222",
)
```

## Основні команди бота

- `/start` — запустити або перезапустити сценарій
- `/stop` — зупинити активну сесію

## Примітка

Якщо виникнуть питання: зверніться за допомогою до @Aidol_3 (Telegram), santho8683(Discord)
