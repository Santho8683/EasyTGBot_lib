# EasyTGBot 2.0

EasyTGBot 2.0 — це бібліотека для швидкого створення інтерактивних Telegram-сценаріїв у синхронному стилі з підтримкою живих повідомлень (`LiveMessage`), інтерактивних карток (`ui_card` / `LiveCard`), кнопок, таймаутів, збереження стану та структурованого робочого простору.

І Ось початок лінійки 2.0
. + більше можливостей для мене)
. - кучу багів(
я хз що нового можна буде додавати

## Особливості версії 2.0

* **Структурований робочий простір (`WorkspacePaths`):**
  * `saves/` — збереження станів сесій та проміжних даних (`save_state`, `load_state`, `resolve_save_path`).
  * `content/media/` — медіафайли, аудіо, зображення та згенеровані картки (`send_photo`, `send_audio`, `ui_card`, `render_card`).
  * `content/documents/` — текстові файли, конфігурації та документи (`create_file`, `write_file`, `append_file`, `read_file`, `edit_file`, `send_document`).
* **Зручна робота з файлами та JSON:**
  * За замовчуванням `overwrite=True` під час створення файлів.
  * Автоматичне визначення JSON-формату за розширенням `.json` у `load_state`, `read_file` та `edit_file` (з підтримкою параметра `updates` для словників).
* **Інтерактивні елементи та оновлення в реальному часі:**
  * `print(..., new=False)`, `LiveMessage.edit()`, `edit_message(...)`.
  * `input(...)` з підтримкою кнопок (`b=...`), `columns`, `row_width`, `timeout` та редагування попереднього повідомлення (`new=False`).
  * `ui_card(...)` та `card.update(...)` з підтримкою `items`, `row_items`, кольорових шкал `bars`, вирівнювання `align`, кольорів фону/тексту/заголовка/рамок і шкал.
* **Модульність сценаріїв:**
  * `continue_script(...)` для передачі виконання в інший скрипт із поверненням у поточний контекст сесії.

## Швидкий старт

### 1. Встановлення залежностей

```bash
pip install python-telegram-bot pillow
```

### 2. Базовий запуск (`main.py`)

```python
from easytgbot_lib import Bot

bot = Bot(
    token="ВАШ_ТОКЕН_БОТА",
    script_file="script.py",
    button_columns=1,
    clear_buttons_on_click=True,
)

if __name__ == "__main__":
    bot.run()
```

### 3. Приклад сценарію (`script.py`)

```python
name = input("Як тебе звати?")
choice = input(f"Привіт, {name}! Обери дію:", b=["Старт", "Профіль"], columns=2)

save_state("profile.json", {"name": name, "choice": choice})
create_file("greeting.txt", f"Користувач: {name}, вибір: {choice}")

ui_card(
    title="ПРОФІЛЬ ГРАВЦЯ",
    items={"Ім'я": name, "Вибір": choice},
    bars={"Енергія": (85, "#2ECC71")},
    filename="profile_card.png",
)

print("Дані збережено успішно!", new=False)
```

## Команди керування сесією

* `/start` — запускає або перезапускає сценарій для поточного чату.
* `/stop` — зупиняє активне виконання сценарію.
