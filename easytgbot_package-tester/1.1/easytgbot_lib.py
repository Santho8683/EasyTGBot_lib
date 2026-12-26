"""easytgbot_lib 1.1.0 — запуск інтерактивних Python-скриптів у Telegram.

Нове у 1.1.0:
- Редагування існуючого повідомлення через `print(..., new=False)` (за замовчуванням `new=True`),
  а також через `edit_message(...)` та об'єкт `LiveMessage`.
- Надійне збереження стану та пошук файлів (`save_state`, `load_state`, `resolve_save_path`):
  шукає файл біля сценарію або в підпапці `saves/`.
- Прив'язка відносного шляху `script_file` до каталогу `easytgbot_lib.py` (захист від `/0/script.py` на Android).
"""

from __future__ import annotations

import json
import os
import queue
import threading
import uuid
from pathlib import Path
from typing import Any

import telebot
from telebot import types

MAX_TELEGRAM_MESSAGE_LEN = 4096


class SessionStopped(Exception):
    """Внутрішній виняток для коректної зупинки активної сесії."""


class InputTimeoutError(TimeoutError):
    """Виняток, який виникає при перевищенні часу очікування відповіді."""


def _split_text(text: str, limit: int = MAX_TELEGRAM_MESSAGE_LEN) -> list[str]:
    """Розбиває довгий текст на частини, що не перевищують ліміт Telegram."""
    if len(text) <= limit:
        return [text]

    chunks: list[str] = []
    remaining = text
    while remaining:
        if len(remaining) <= limit:
            chunks.append(remaining)
            break

        split_pos = remaining.rfind("\n", 0, limit)
        if split_pos <= 0:
            split_pos = remaining.rfind(" ", 0, limit)
        if split_pos <= 0:
            split_pos = limit

        part = remaining[:split_pos]
        if not part:
            part = remaining[:limit]
            split_pos = limit
        chunks.append(part)
        remaining = remaining[split_pos:].lstrip("\n")
    return chunks


class LiveMessage:
    """Обгортка над надісланим повідомленням для зручного оновлення тексту."""

    def __init__(self, session: "ChatSession", message_id: int) -> None:
        self._session = session
        self.message_id = message_id

    def edit(self, text: str, parse_mode: str | None = None, reply_markup: Any = None) -> bool:
        return self._session.edit_message(
            self.message_id,
            text,
            parse_mode=parse_mode,
            reply_markup=reply_markup,
        )


class MediaSender:
    """Хелпер для надсилання медіафайлів із користувацького сценарію."""

    def __init__(self, session: "ChatSession") -> None:
        self._session = session

    def _resolve_file(self, file_path: str | os.PathLike[str]) -> Path:
        path = Path(file_path).expanduser()
        if not path.is_absolute():
            script_dir = self._session.bot_instance.script_path.parent
            candidate_local = (script_dir / path).resolve()
            candidate_saves = (script_dir / "saves" / path).resolve()
            if candidate_local.exists():
                path = candidate_local
            elif candidate_saves.exists():
                path = candidate_saves
            else:
                path = candidate_local
        if not path.exists():
            raise FileNotFoundError(f"Медіафайл не знайдено: {path}")
        return path

    def photo(self, file_path: str | os.PathLike[str], caption: str | None = None) -> None:
        self._session._check_stopped()
        resolved = self._resolve_file(file_path)
        with open(resolved, "rb") as fh:
            self._session.bot_instance.tg.send_photo(
                self._session.chat_id,
                fh,
                caption=caption,
                parse_mode=self._session.bot_instance.parse_mode,
            )

    def document(self, file_path: str | os.PathLike[str], caption: str | None = None) -> None:
        self._session._check_stopped()
        resolved = self._resolve_file(file_path)
        with open(resolved, "rb") as fh:
            self._session.bot_instance.tg.send_document(
                self._session.chat_id,
                fh,
                caption=caption,
                parse_mode=self._session.bot_instance.parse_mode,
            )

    def audio(self, file_path: str | os.PathLike[str], caption: str | None = None) -> None:
        self._session._check_stopped()
        resolved = self._resolve_file(file_path)
        with open(resolved, "rb") as fh:
            self._session.bot_instance.tg.send_audio(
                self._session.chat_id,
                fh,
                caption=caption,
                parse_mode=self._session.bot_instance.parse_mode,
            )


class ChatSession:
    """Ізольована сесія виконання сценарію для одного чату."""

    def __init__(
        self,
        bot_instance: "Bot",
        chat_id: int,
        session_id: str,
        default_timeout: float | None = None,
        button_columns: int = 1,
        clear_buttons_on_click: bool = True,
    ) -> None:
        self.bot_instance = bot_instance
        self.chat_id = chat_id
        self.session_id = session_id
        self.default_timeout = default_timeout
        self.button_columns = max(1, int(button_columns))
        self.clear_buttons_on_click = clear_buttons_on_click
        self.input_queue: queue.Queue[str] = queue.Queue()
        self.waiting_for_input = False
        self.active_prompt_token: str | None = None
        self.last_message_id: int | None = None
        self.stop_event = threading.Event()
        self.thread: threading.Thread | None = None
        self.media = MediaSender(self)

    def start(self) -> None:
        self.thread = threading.Thread(
            target=self._run_script,
            name=f"easytgbot-session-{self.chat_id}",
            daemon=True,
        )
        self.thread.start()

    def stop(self) -> None:
        self.stop_event.set()
        try:
            self.input_queue.put_nowait("")
        except queue.Full:
            pass

    def _check_stopped(self) -> None:
        if self.stop_event.is_set():
            raise SessionStopped()

    def _script_dir(self) -> Path:
        return self.bot_instance.script_path.parent

    def _saves_dir(self) -> Path:
        saves = self._script_dir() / "saves"
        saves.mkdir(parents=True, exist_ok=True)
        return saves

    def resolve_save_path(self, filename: str | os.PathLike[str], for_write: bool = False) -> Path:
        """Шукає файл біля сценарію або в підпапці saves/.

        Для читання: спочатку біля сценарію, потім у saves/.
        Для запису: якщо файл уже існує біля сценарію — оновлює його, інакше пише в saves/.
        """
        raw = Path(filename).expanduser()
        if raw.is_absolute():
            if for_write:
                raw.parent.mkdir(parents=True, exist_ok=True)
            return raw

        local_path = (self._script_dir() / raw).resolve()
        saves_path = (self._saves_dir() / raw).resolve()

        if local_path.exists():
            return local_path
        if saves_path.exists():
            return saves_path

        if for_write:
            saves_path.parent.mkdir(parents=True, exist_ok=True)
            return saves_path

        return local_path

    def save_state(self, filename: str | os.PathLike[str], data: Any) -> Path:
        """Зберігає текст або JSON-сумісні дані у файл (біля сценарію або в saves/)."""
        self._check_stopped()
        target = self.resolve_save_path(filename, for_write=True)
        if isinstance(data, str):
            target.write_text(data, encoding="utf-8")
        else:
            target.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        return target

    def load_state(self, filename: str | os.PathLike[str], default: Any = None, as_json: bool = True) -> Any:
        """Читає файл стану (шукає біля сценарію або в saves/)."""
        self._check_stopped()
        target = self.resolve_save_path(filename, for_write=False)
        if not target.exists():
            return default
        raw_text = target.read_text(encoding="utf-8")
        if not as_json:
            return raw_text
        try:
            return json.loads(raw_text)
        except json.JSONDecodeError:
            return raw_text

    def _send_chunked(
        self,
        text: str,
        reply_markup: Any = None,
        parse_mode: str | None = None,
    ) -> int | None:
        effective_parse_mode = self.bot_instance.parse_mode if parse_mode is None else parse_mode
        chunks = _split_text(text)
        last_message_id: int | None = None
        for idx, chunk in enumerate(chunks):
            self._check_stopped()
            markup_for_chunk = reply_markup if idx == len(chunks) - 1 else None
            msg = self.bot_instance.tg.send_message(
                self.chat_id,
                chunk,
                parse_mode=effective_parse_mode,
                reply_markup=markup_for_chunk,
            )
            last_message_id = msg.message_id
        return last_message_id

    def edit_message(
        self,
        target: int | LiveMessage,
        text: str,
        parse_mode: str | None = None,
        reply_markup: Any = None,
    ) -> bool:
        """Оновлює текст уже надісланого повідомлення."""
        self._check_stopped()
        msg_id = target.message_id if isinstance(target, LiveMessage) else int(target)
        effective_parse_mode = self.bot_instance.parse_mode if parse_mode is None else parse_mode
        safe_text = str(text)
        if len(safe_text) > MAX_TELEGRAM_MESSAGE_LEN:
            safe_text = safe_text[: MAX_TELEGRAM_MESSAGE_LEN - 3] + "..."
        try:
            self.bot_instance.tg.edit_message_text(
                chat_id=self.chat_id,
                message_id=msg_id,
                text=safe_text,
                parse_mode=effective_parse_mode,
                reply_markup=reply_markup,
            )
            return True
        except telebot.apihelper.ApiTelegramException as exc:
            if "message is not modified" in str(exc).lower():
                return False
            raise

    def custom_print(
        self,
        *args: Any,
        sep: str = " ",
        end: str = "\n",
        parse_mode: str | None = None,
        new: bool = True,
        **kwargs: Any,
    ) -> LiveMessage | None:
        self._check_stopped()
        if "file" in kwargs and kwargs["file"] is not None:
            print(*args, sep=sep, end=end, **kwargs)
            return None
        text = sep.join(str(a) for a in args) + ("" if end == "\n" else str(end))
        clean_text = text.strip()
        if not clean_text:
            return None

        if not new and self.last_message_id is not None:
            self.edit_message(self.last_message_id, clean_text, parse_mode=parse_mode)
            return LiveMessage(self, self.last_message_id)

        msg_id = self._send_chunked(clean_text, parse_mode=parse_mode)
        if msg_id is not None:
            self.last_message_id = msg_id
            return LiveMessage(self, msg_id)
        return None

    def custom_input(
        self,
        prompt: str = "",
        b: list[str] | None = None,
        columns: int | None = None,
        row_width: int | None = None,
        timeout: float | None = None,
    ) -> str:
        self._check_stopped()
        prompt_text = str(prompt) if prompt else "Введіть значення:"
        prompt_token = uuid.uuid4().hex[:10]
        self.active_prompt_token = prompt_token
        self.waiting_for_input = True
        effective_timeout = self.default_timeout if timeout is None else timeout

        while not self.input_queue.empty():
            try:
                self.input_queue.get_nowait()
            except queue.Empty:
                break

        markup: types.InlineKeyboardMarkup | None = None
        if b:
            chosen_cols = (
                columns
                if columns is not None
                else (row_width if row_width is not None else self.button_columns)
            )
            safe_width = max(1, int(chosen_cols))
            markup = types.InlineKeyboardMarkup(row_width=safe_width)
            buttons: list[types.InlineKeyboardButton] = []
            for option in b:
                opt_str = str(option)
                callback_data = f"btn|{self.session_id}|{prompt_token}|{opt_str[:36]}"
                buttons.append(types.InlineKeyboardButton(text=opt_str, callback_data=callback_data))
            markup.add(*buttons)

        msg_id = self._send_chunked(prompt_text, reply_markup=markup, parse_mode=self.bot_instance.parse_mode)
        if msg_id is not None:
            self.last_message_id = msg_id

        elapsed = 0.0
        step = 0.25
        try:
            while True:
                self._check_stopped()
                if effective_timeout is not None and elapsed >= effective_timeout:
                    raise InputTimeoutError(f"Час очікування відповіді ({effective_timeout} с) вичерпано.")
                try:
                    value = self.input_queue.get(timeout=step)
                    self._check_stopped()
                    return value
                except queue.Empty:
                    elapsed += step
                    continue
        finally:
            self.waiting_for_input = False
            self.active_prompt_token = None

    def _run_script(self) -> None:
        script_path = self.bot_instance.script_path
        namespace: dict[str, Any] = {
            "__name__": "__main__",
            "__file__": str(script_path),
            "print": self.custom_print,
            "input": self.custom_input,
            "edit_message": self.edit_message,
            "save_state": self.save_state,
            "load_state": self.load_state,
            "resolve_save_path": self.resolve_save_path,
            "send_photo": self.media.photo,
            "send_document": self.media.document,
            "send_audio": self.media.audio,
        }

        try:
            code_text = script_path.read_text(encoding="utf-8")
            compiled = compile(code_text, str(script_path), "exec")
            exec(compiled, namespace)
            if not self.stop_event.is_set():
                self.bot_instance.tg.send_message(self.chat_id, "Сценарій завершено.")
        except SessionStopped:
            if not self.bot_instance.is_replacing(self.chat_id, self.session_id):
                try:
                    self.bot_instance.tg.send_message(self.chat_id, "Сесію зупинено.")
                except Exception:
                    pass
        except Exception as exc:
            error_msg = f"Помилка під час виконання сценарію ({type(exc).__name__}): {exc}"
            try:
                for chunk in _split_text(error_msg):
                    self.bot_instance.tg.send_message(self.chat_id, chunk)
            except Exception:
                pass
        finally:
            self.bot_instance._cleanup_session(self.chat_id, self.session_id)


class Bot:
    """Головний клас бота на базі pyTelegramBotAPI."""

    def __init__(
        self,
        token: str,
        script_file: str = "script.py",
        input_timeout: float | None = None,
        parse_mode: str | None = None,
        button_columns: int = 1,
        clear_buttons_on_click: bool = True,
    ) -> None:
        if not token or not isinstance(token, str):
            raise ValueError("Потрібно передати коректний Telegram bot token.")
        self.token = token

        script_path = Path(script_file).expanduser()
        if not script_path.is_absolute():
            base_dir = Path(__file__).resolve().parent
            self.script_path = (base_dir / script_path).resolve()
        else:
            self.script_path = script_path.resolve()

        self.input_timeout = input_timeout
        self.parse_mode = parse_mode
        self.button_columns = max(1, int(button_columns))
        self.clear_buttons_on_click = clear_buttons_on_click
        self.tg = telebot.TeleBot(token, parse_mode=parse_mode)
        self.sessions: dict[int, ChatSession] = {}
        self.replacing_chats: set[int] = set()
        self._lock = threading.Lock()
        self._register_handlers()

    def is_replacing(self, chat_id: int, session_id: str) -> bool:
        with self._lock:
            current = self.sessions.get(chat_id)
            return chat_id in self.replacing_chats and (current is None or current.session_id != session_id)

    def _cleanup_session(self, chat_id: int, session_id: str) -> None:
        with self._lock:
            current = self.sessions.get(chat_id)
            if current is not None and current.session_id == session_id:
                del self.sessions[chat_id]
            self.replacing_chats.discard(chat_id)

    def _start_session(self, chat_id: int) -> None:
        if not self.script_path.exists():
            self.tg.send_message(
                chat_id,
                f"Файл сценарію не знайдено: {self.script_path}",
            )
            return

        with self._lock:
            old_session = self.sessions.get(chat_id)
            if old_session is not None:
                self.replacing_chats.add(chat_id)
                old_session.stop()

            new_session = ChatSession(
                self,
                chat_id=chat_id,
                session_id=uuid.uuid4().hex[:8],
                default_timeout=self.input_timeout,
                button_columns=self.button_columns,
                clear_buttons_on_click=self.clear_buttons_on_click,
            )
            self.sessions[chat_id] = new_session

        new_session.start()

    def _stop_session(self, chat_id: int) -> None:
        with self._lock:
            session = self.sessions.get(chat_id)
        if session is None:
            self.tg.send_message(chat_id, "Активної сесії зараз немає.")
            return
        session.stop()

    def _register_handlers(self) -> None:
        @self.tg.message_handler(commands=["start"])
        def handle_start(message: types.Message) -> None:
            self._start_session(message.chat.id)

        @self.tg.message_handler(commands=["stop"])
        def handle_stop(message: types.Message) -> None:
            self._stop_session(message.chat.id)

        @self.tg.callback_query_handler(func=lambda call: True)
        def handle_callback(call: types.CallbackQuery) -> None:
            chat_id = call.message.chat.id if call.message else None
            data = call.data or ""
            if chat_id is None or not data.startswith("btn|"):
                self.tg.answer_callback_query(call.id, "Ця кнопка вже неактивна.")
                return

            parts = data.split("|", 3)
            if len(parts) != 4:
                self.tg.answer_callback_query(call.id, "Некоректна кнопка.")
                return

            _, session_id, prompt_token, chosen_value = parts

            with self._lock:
                session = self.sessions.get(chat_id)

            if (
                session is None
                or session.session_id != session_id
                or not session.waiting_for_input
                or session.active_prompt_token != prompt_token
            ):
                self.tg.answer_callback_query(
                    call.id,
                    "Ця кнопка належить завершеній або старій сесії.",
                    show_alert=False,
                )
                return

            self.tg.answer_callback_query(call.id, f"Обрано: {chosen_value}")
            if call.message and session.clear_buttons_on_click:
                try:
                    self.tg.edit_message_reply_markup(
                        chat_id=chat_id,
                        message_id=call.message.message_id,
                        reply_markup=None,
                    )
                except Exception:
                    pass
            session.input_queue.put(chosen_value)

        @self.tg.message_handler(func=lambda message: True, content_types=["text"])
        def handle_text(message: types.Message) -> None:
            chat_id = message.chat.id
            text = message.text or ""
            if text.startswith("/"):
                return

            with self._lock:
                session = self.sessions.get(chat_id)

            if session is not None and session.waiting_for_input:
                session.input_queue.put(text)

    def run(self, skip_pending: bool = True) -> None:
        self.tg.infinity_polling(skip_pending=skip_pending)
