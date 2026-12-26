import os
import queue
import runpy
import threading
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

import telebot
from telebot import types


class SessionStopped(Exception):
    """Внутрішній виняток для коректної зупинки сесії користувача."""


class Session:
    """Окрема сесія виконання сценарію для конкретного чату."""

    def __init__(
        self,
        chat_id: int,
        bot_instance: telebot.TeleBot,
        script_path: str,
        work_dir: str,
        on_finish: Callable[[int], None],
    ) -> None:
        self.chat_id = chat_id
        self.bot = bot_instance
        self.script_path = script_path
        self.work_dir = work_dir
        self.on_finish = on_finish

        self.input_queue: "queue.Queue[str]" = queue.Queue()
        self.stop_event = threading.Event()
        self.active = True
        self.session_id = 0
        self.waiting_for_button = False
        self.current_buttons: List[str] = []
        self.thread = threading.Thread(target=self._run, daemon=True)

    def start(self) -> None:
        self.thread = threading.Thread(
            target=self._run,
            name=f"easytgbot-session-{self.chat_id}",
            daemon=True,
        )
        self.session_id = id(self.thread)
        self.thread.start()

    def stop(self) -> None:
        self.active = False
        self.waiting_for_button = False
        self.current_buttons = []
        self.stop_event.set()
        try:
            self.input_queue.put_nowait("")
        except queue.Full:
            pass

    def submit_input(self, text: str) -> None:
        if not self.active or self.stop_event.is_set():
            return
        self.waiting_for_button = False
        self.current_buttons = []
        self.input_queue.put(text)

    def _send_text(self, text: str, reply_markup: Any = None) -> None:
        if not self.active or self.stop_event.is_set():
            return
        content = str(text)
        if content == "":
            content = " "
        self.bot.send_message(self.chat_id, content, reply_markup=reply_markup)

    def _custom_print(self, *args: Any, sep: str = " ", end: str = "\n", file: Any = None, flush: bool = False) -> None:
        if not self.active or self.stop_event.is_set():
            raise SessionStopped()
        if file is not None:
            print(*args, sep=sep, end=end, file=file, flush=flush)
            return
        message = sep.join(str(a) for a in args) + ("" if end == "\n" else end)
        if message.strip() != "" or end == "\n":
            self._send_text(message.rstrip("\n") if message.endswith("\n") else message)

    def _custom_input(self, prompt: str = "", b: Optional[List[str]] = None) -> str:
        if not self.active or self.stop_event.is_set():
            raise SessionStopped()

        prompt_text = str(prompt) if prompt else "Введіть значення:"
        markup = None

        if b:
            self.waiting_for_button = True
            self.current_buttons = [str(item) for item in b]
            kb = types.InlineKeyboardMarkup()
            for idx, label in enumerate(self.current_buttons):
                callback_data = f"btn:{self.session_id}:{idx}"
                kb.add(types.InlineKeyboardButton(text=label, callback_data=callback_data))
            markup = kb
        else:
            self.waiting_for_button = False
            self.current_buttons = []

        self._send_text(prompt_text, reply_markup=markup)

        while self.active and not self.stop_event.is_set():
            try:
                value = self.input_queue.get(timeout=0.25)
                if self.stop_event.is_set() or not self.active:
                    raise SessionStopped()
                return value
            except queue.Empty:
                continue

        raise SessionStopped()

    def _run(self) -> None:
        prev_cwd = os.getcwd()
        os.makedirs(self.work_dir, exist_ok=True)
        os.chdir(self.work_dir)

        init_globals: Dict[str, Any] = {
            "print": self._custom_print,
            "input": self._custom_input,
        }

        try:
            runpy.run_path(self.script_path, init_globals=init_globals, run_name="__main__")
            if self.active and not self.stop_event.is_set():
                self.bot.send_message(self.chat_id, "Сценарій завершено.")
        except SessionStopped:
            if self.stop_event.is_set():
                try:
                    self.bot.send_message(self.chat_id, "Сесію зупинено.")
                except Exception:
                    pass
        except Exception as exc:
            try:
                self.bot.send_message(
                    self.chat_id,
                    f"Під час виконання сценарію сталася помилка ({type(exc).__name__}): {exc}",
                )
            except Exception:
                pass
        finally:
            self.active = False
            self.waiting_for_button = False
            self.current_buttons = []
            try:
                os.chdir(prev_cwd)
            except Exception:
                pass
            self.on_finish(self.chat_id)


class Bot:
    """Головний клас обгортки для запуску інтерактивних скриптів у Telegram."""

    def __init__(
        self,
        token: str,
        script_file: str = "script.py",
        work_dir: Optional[str] = None,
        parse_mode: Optional[str] = None,
    ) -> None:
        if not token:
            raise ValueError("Потрібно передати непорожній token бота.")

        self.token = token
        self.bot = telebot.TeleBot(token, parse_mode=parse_mode)

        module_dir = Path(__file__).resolve().parent
        raw_script = Path(script_file).expanduser()
        if raw_script.is_absolute():
            resolved_script = raw_script.resolve()
        else:
            candidate_module = (module_dir / raw_script).resolve()
            candidate_cwd = (Path.cwd() / raw_script).resolve()
            resolved_script = candidate_module if candidate_module.exists() else candidate_cwd

        self.script_path = str(resolved_script)
        if work_dir is not None:
            raw_work = Path(work_dir).expanduser()
            resolved_work = (
                raw_work.resolve()
                if raw_work.is_absolute()
                else (module_dir / raw_work).resolve()
            )
            self.work_dir = str(resolved_work)
        else:
            self.work_dir = str(resolved_script.parent)

        self.sessions: Dict[int, Session] = {}
        self.lock = threading.Lock()
        self._register_handlers()

    def _remove_session(self, chat_id: int) -> None:
        with self.lock:
            self.sessions.pop(chat_id, None)

    def _start_session(self, chat_id: int) -> None:
        if not os.path.isfile(self.script_path):
            self.bot.send_message(
                chat_id,
                f"Файл сценарію не знайдено: {self.script_path}",
            )
            return

        with self.lock:
            existing = self.sessions.get(chat_id)
            if existing is not None:
                existing.stop()

            session = Session(
                chat_id=chat_id,
                bot_instance=self.bot,
                script_path=self.script_path,
                work_dir=self.work_dir,
                on_finish=self._remove_session,
            )
            self.sessions[chat_id] = session

        session.start()

    def _stop_session(self, chat_id: int) -> None:
        with self.lock:
            session = self.sessions.get(chat_id)

        if session is None or not session.active:
            self.bot.send_message(chat_id, "Активної сесії зараз немає.")
            return

        session.stop()

    def _register_handlers(self) -> None:
        @self.bot.message_handler(commands=["start"])
        def handle_start(message: types.Message) -> None:
            self._start_session(message.chat.id)

        @self.bot.message_handler(commands=["stop"])
        def handle_stop(message: types.Message) -> None:
            self._stop_session(message.chat.id)

        @self.bot.callback_query_handler(func=lambda call: True)
        def handle_callback(call: types.CallbackQuery) -> None:
            chat_id = call.message.chat.id if call.message else None
            if chat_id is None:
                self.bot.answer_callback_query(call.id, "Кнопка неактивна.")
                return

            with self.lock:
                session = self.sessions.get(chat_id)

            data = call.data or ""
            parts = data.split(":")

            if (
                session is None
                or not session.active
                or not session.waiting_for_button
                or len(parts) != 3
                or parts[0] != "btn"
            ):
                self.bot.answer_callback_query(call.id, "Ця кнопка вже застаріла.")
                return

            try:
                btn_session_id = int(parts[1])
                btn_index = int(parts[2])
            except ValueError:
                self.bot.answer_callback_query(call.id, "Ця кнопка вже застаріла.")
                return

            if btn_session_id != session.session_id or not (0 <= btn_index < len(session.current_buttons)):
                self.bot.answer_callback_query(call.id, "Ця кнопка вже застаріла.")
                return

            chosen_value = session.current_buttons[btn_index]
            self.bot.answer_callback_query(call.id, f"Обрано: {chosen_value}")

            if call.message:
                try:
                    self.bot.edit_message_reply_markup(
                        chat_id=chat_id,
                        message_id=call.message.message_id,
                        reply_markup=None,
                    )
                except Exception:
                    pass

            session.submit_input(chosen_value)

        @self.bot.message_handler(func=lambda message: True, content_types=["text"])
        def handle_text(message: types.Message) -> None:
            text = message.text or ""
            if text.startswith("/"):
                self.bot.send_message(
                    message.chat.id,
                    "Невідома команда. Доступні: /start та /stop.",
                )
                return

            with self.lock:
                session = self.sessions.get(message.chat.id)

            if session is None or not session.active:
                self.bot.send_message(
                    message.chat.id,
                    "Сесія ще не запущена. Напишіть /start, щоб почати.",
                )
                return

            if session.waiting_for_button:
                self.bot.send_message(
                    message.chat.id,
                    "Будь ласка, натисніть одну з кнопок під повідомленням.",
                )
                return

            session.submit_input(text)

    def run(self, skip_pending: bool = True) -> None:
        self.bot.infinity_polling(skip_pending=skip_pending)
