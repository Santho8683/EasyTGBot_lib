# EasyTGBot (`easytgbot_lib`) — версія 1.1.0

Оновлена версія бібліотеки для створення ігор та інтерактивних програм у Telegram із живим редагуванням повідомлень і надійним збереженням стану.

Просто менше засиранності чату в тг-шці
Тепер не доведеться викідати сміття🎉🎉🎉

## Встановлення

Перейди в папку версії `1.1.0` (де лежать `pyproject.toml` та `easytgbot_lib.py`) і виконай:

```bash
pip install --force-reinstall --no-deps .
```

## Що нового у 1.1.0

- **Живе оновлення повідомлень (`new=False`):** `print("...", new=False)` редагує останнє надіслане повідомлення (зокрема й те, де щойно були інлайн-кнопки з `input()`). За замовчуванням `new=True`.
- **Точкове редагування (`edit_message`):** можна зберігати об'єкт повідомлення `msg = print("...")` і викликати `msg.edit("...")` або `edit_message(msg, "...")`.
- **Збереження стану (`save_state`, `load_state`, `resolve_save_path`):** автоматично шукає файл біля сценарію або в підпапці `saves/`. При записі нового файлу створює `saves/` автоматично. Підтримує текст і JSON (`dict` / `list`).

## Доступні функції у сценарії (`script.py`)

- `print(*args, sep=" ", end="\n", parse_mode=None, new=True)` — надсилає нове повідомлення або редагує останнє (`new=False`). Повертає об'єкт `LiveMessage`.
- `input(prompt="", b=None, columns=None, row_width=None, timeout=None)` — чекає текст або натискання інлайн-кнопки.
- `edit_message(target, text, parse_mode=None, reply_markup=None)` — оновлює текст вказаного повідомлення.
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

state = load_state("progress.json", default={"runs": 0, "name": None})
state["runs"] += 1

if not state.get("name"):
    state["name"] = input("Як тебе звати? (збережемо у saves/progress.json):")

save_state("progress.json", state)

choice = input("Обери дію:", b=["Атака", "Захист", "Втеча"], columns=3)
print(f"Гравець: {state['name']} (запуск #{state['runs']})\nОбрано: {choice}", new=False)

for i in range(1, 4):
    time.sleep(0.7)
    print(
        f"Гравець: {state['name']} (запуск #{state['runs']})\n"
        f"Обрано: {choice} | Обробка: {i * 33}%",
        new=False,
    )
```

## Основні команди бота

- `/start` — запустити або перезапустити сценарій
- `/stop` — зупинити активну сесію

## Примітка

Не забувайте що якщо виникнуть питання: зверніться за допомогою до @Aidol_3 (Telegram), santho8683(Discord)

Ех, пора міняти santho8683 на Santho8683...