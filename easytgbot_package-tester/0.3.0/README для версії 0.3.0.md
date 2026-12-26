# EasyTGBot (`easytgbot_lib`) — версія 0.3.0

Версія з розбиттям довгих повідомлень (ліміт Telegram 4096 символів), підтримкою таймаутів введення та керуванням сіткою кнопок.

Ех, ми вийшли з бази(
Ну тепер це більше схоже на зручність та функціональності.
Комусь може не зподобатися, але без цього не було б продовження оновленнь.
мені було не леньки.

## Встановлення

Перейди в папку версії `0.3.0` (де лежать `pyproject.toml` та `easytgbot_lib.py`) і виконай:

```bash
pip install --force-reinstall --no-deps .
```

## Параметри `input()` у сценарії

```python
input(
    prompt="",
    b=None,          # список варіантів для інлайн-кнопок
    columns=None,    # кількість кнопок у рядку (має пріоритет над row_width)
    row_width=2,     # запасне значення колонок
    timeout=None,    # локальний таймаут у секундах
)
```

## Швидкий старт

### `main.py`

```python
from easytgbot_lib import Bot

bot = Bot(
    token="ТВІЙ_ТОКЕН",
    script_file="script.py",
    input_timeout=None,
)
bot.run()
```

### `script.py`

```python
name = input("Введи ім'я:")
print(f"Привіт, {name}!")

choice = input(
    "Обери пункт:",
    b=["Один", "Два", "Три", "Чотири"],
    columns=2,
)
print(f"Ти обрав: {choice}")

try:
    ans = input("Відповіси за 5 секунд?", timeout=5)
    print(f"Відповідь: {ans}")
except TimeoutError as exc:
    print(f"Таймаут спрацював: {exc}")
```

## Основні команди бота

- `/start` — запустити або перезапустити сценарій
- `/stop` — зупинити активну сесію

## Примітка

Якщо виникнуть питання: зверніться за допомогою до @Aidol_3 (Telegram), santho8683(Discord).