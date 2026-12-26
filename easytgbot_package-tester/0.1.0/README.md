# EasyTGBot (`easytgbot_lib`) — версія 0.1.0

Базова рання версія бібліотеки для запуску простих консольних Python-сценаріїв у Telegram.
Любимо цю версію за її стабільність та ідею❤️

## Встановлення

Перейди в папку версії `0.1.0` (де лежать `pyproject.toml` та `easytgbot_lib.py`) і виконай:

```bash
pip install --force-reinstall --no-deps .
```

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
print("Привіт! Це версія 0.1.0.")
name = input("Як тебе звати?")
print(f"Радий знайомству, {name}!")
```

## Основні команди бота

- `/start` — запустити сценарій
- `/stop` — зупинити активну сесію

## Примітка

Якщо виникнуть питання: зверніться за допомогою до @Aidol_3 (Telegram), santho8683(Discord)