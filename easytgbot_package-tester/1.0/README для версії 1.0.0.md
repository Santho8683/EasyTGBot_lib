# EasyTGBot (`easytgbot_lib`) — версія 1.0.0

Стабільна версія чистого ядра для запуску інтерактивних Python-скриптів у Telegram: `print()`, `input()` (текст, кнопки, сітка `columns`, таймаути), розбиття довгих повідомлень і відправка медіафайлів.

Можна назвати еволюцією. Та ключ к новим можливостям)
Тепер у вас є телеграм бот в ваших руках.
Тілбки не переборщіть! Ато ще бан отримаєте...

## Встановлення

Перейди в папку версії `1.0.0` (де лежать `pyproject.toml` та `easytgbot_lib.py`) і виконай:

```bash
pip install --force-reinstall --no-deps .
```

## Параметри `Bot`

- `token: str` — токен Telegram-бота
- `script_file: str = "script.py"` — шлях до файлу сценарію
- `input_timeout: float | None = None` — таймаут очікування відповіді за замовчуванням (у секундах)
- `parse_mode: str | None = None` — режим форматування (`None`, `"HTML"`, `"Markdown"`)
- `button_columns: int = 1` — кількість колонок для інлайн-кнопок за замовчуванням
- `clear_buttons_on_click: bool = True` — прибирати інлайн-кнопки після натискання

## Доступні функції у сценарії (`script.py`)

- `print(*args, sep=" ", end="\n", parse_mode=None)` — надсилає повідомлення в чат (довгі тексти автоматично діляться по 4096 символів)
- `input(prompt="", b=None, columns=None, row_width=None, timeout=None)` — чекає текст або натискання інлайн-кнопки
- `send_photo(file_path, caption=None)` — надсилає фото
- `send_document(file_path, caption=None)` — надсилає файл/документ
- `send_audio(file_path, caption=None)` — надсилає аудіо

Відносні шляхи до медіафайлів шукаються відносно папки, у якій лежить `script.py`.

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
name = input("Як тебе звати?")
print(f"Привіт, {name}!")

choice = input(
    "Обери дію:",
    b=["Альфа", "Бета", "Гамма", "Дельта"],
    columns=2,
)
print(f"Обрано: {choice}")

send_photo("photo.jpg", caption="Приклад фото")
send_document("notes.txt", caption="Приклад документа")
send_audio("sound.mp3", caption="Приклад аудіо")
```

## Основні команди бота

- `/start` — запустити або перезапустити сценарій
- `/stop` — зупинити активну сесію

## Важливі поради

На майбутнє: НЕ ЗАПУСКАЙ КІЛБКА ПРОЦЕСІВ ОДНОЧАСНО, ато доведеться міняти токен бота, бо все це заповнюється в памяті, і тому ви можете запускати старий код в новому чкщо запущенні не одна сесія.

О, забув:
## Примітка

Якщо виникнуть питання: зверніться за допомогою до @Aidol_3 (Telegram), santho8683(Discord)