# EasyTGBot (`easytgbot_lib`) — версія 0.2.0

Проміжна версія з ізольованими сесіями для кожного чату, підтримкою інлайн-кнопок у `input()` та надійним пошуком `script_file` біля файлу проєкту.

Нуууу, можна сказать, просто невеликий фікс з конфеткою)

## Встановлення

Перейди в папку версії `0.2.0` (де лежать `pyproject.toml` та `easytgbot_lib.py`) і виконай:

```bash
pip install --force-reinstall --no-deps .
```

## Параметри `Bot`

- `token: str` — токен Telegram-бота
- `script_file: str = "script.py"` — шлях до файлу сценарію
- `work_dir: Optional[str] = None` — робоча директорія виконання сценарію
- `parse_mode: Optional[str] = None` — режим форматування повідомлень (`None`, `"HTML"`, `"Markdown"`)

## Швидкий старт

### `main.py`

```python
from pathlib import Path
from easytgbot_lib import Bot

BASE_DIR = Path(__file__).resolve().parent

bot = Bot(
    token="ТВІЙ_ТОКЕН",
    script_file=str(BASE_DIR / "script.py"),
)
bot.run()
```

### `script.py`

```python
print("=== Старт сценарію 0.2.0 ===")

name = input("Введи своє ім'я:")
print(f"Привіт, {name}!")

choice = input(
    "Обери варіант:",
    b=["Варіант 1", "Варіант 2", "Варіант 3"],
)
print(f"Ти обрав: {choice}")
```

## Основні команди бота

- `/start` — запустити нову сесію сценарію
- `/stop` — зупинити поточну сесію

## Особливості

- `input(prompt, b=[...])` створює інлайн-кнопки та блокує випадковий текстовий ввід під час очікування кнопки.
- У `run(skip_pending=True)` прибрано конфлікт із `non_stop` у `infinity_polling()`.

## Примітка

Якщо виникнуть питання: зверніться за допомогою до @Aidol_3 (Telegram), santho8683(Discord).