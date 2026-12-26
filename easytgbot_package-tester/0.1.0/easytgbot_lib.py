import ast
import json
import os
import shutil
import subprocess
import threading
import traceback
from queue import Queue
from typing import Iterable
import telebot
from telebot import types

DEFAULT_OWNER_DENIED_TEXT = "У вас немає прав власника цього бота."


def _clear_terminal() -> None:
    """Очищує екран консолі/терміналу."""
    if shutil.which("clear"):
        subprocess.run(["clear"], check=False)
    else:
        print("\033[2J\033[H", end="", flush=True)


class _OSProxy:
    """Проксі-об'єкт для os усередині скрипта користувача."""

    def __init__(self, real_os) -> None:
        self._real_os = real_os

    def system(self, cmd) -> int:
        if isinstance(cmd, str) and cmd.strip().lower() in ("clear", "cls"):
            _clear_terminal()
            return 0
        return self._real_os.system(cmd)

    def __getattr__(self, name):
        return getattr(self._real_os, name)


class Runner:
    """Виконує звичайний Python-скрипт для окремого чату з print() та input()."""

    def __init__(self, bot_api: telebot.TeleBot, chat_id: int, on_message_sent=None) -> None:
        self.api = bot_api
        self.chat_id = chat_id
        self.inbox: Queue[str] = Queue()
        self.active = True
        self._on_message_sent = on_message_sent

    def _record_msg(self, msg) -> None:
        if msg is not None and callable(self._on_message_sent):
            self._on_message_sent(self.chat_id, msg.message_id)

    def out(self, *args, sep: str = " ", end: str = "\n") -> None:
        if not self.active:
            return
        text = sep.join(str(a) for a in args) + ("" if end == "\n" else end)
        if text.strip():
            sent = self.api.send_message(self.chat_id, text)
            self._record_msg(sent)

    def ask(self, prompt: str = "", *extra, b=None) -> str:
        """Запитує введення у користувача; підтримує швидкі кнопки через b=... або доп. аргументи."""
        if not self.active:
            return ""

        buttons: list[str] = []
        if b is not None:
            if isinstance(b, (list, tuple)):
                buttons.extend(str(item) for item in b if item is not None)
            else:
                buttons.append(str(b))

        for item in extra:
            if item is not None:
                buttons.append(str(item))

        if buttons:
            markup = types.ReplyKeyboardMarkup(resize_keyboard=True, one_time_keyboard=True)
            for label in buttons:
                markup.add(types.KeyboardButton(label))
            if prompt:
                sent = self.api.send_message(self.chat_id, str(prompt), reply_markup=markup)
                self._record_msg(sent)
            answer = self.inbox.get()
            if not self.active:
                return ""
            sent_ack = self.api.send_message(
                self.chat_id,
                "Прийнято.",
                reply_markup=types.ReplyKeyboardRemove(),
            )
            self._record_msg(sent_ack)
            return answer

        if prompt:
            sent = self.api.send_message(self.chat_id, str(prompt))
            self._record_msg(sent)
        answer = self.inbox.get()
        return answer if self.active else ""


class Bot:
    """Легка обгортка для запуску інтерактивних Python-скриптів у Telegram."""

    def __init__(
        self,
        token: str,
        script_file: str,
        owner_ids: Iterable[int] | None = None,
        owner_usernames: Iterable[str] | None = None,
        owner_denied_text: str = DEFAULT_OWNER_DENIED_TEXT,
        chats_file: str | None = None,
    ) -> None:
        self.api = telebot.TeleBot(token)
        me = self.api.get_me()
        self.bot_id = me.id
        self.bot_username = (me.username or "").lower()

        self.owner_ids: set[int] = {int(uid) for uid in (owner_ids or ())}
        self.owner_usernames: set[str] = {
            str(u).strip().lstrip("@").lower() for u in (owner_usernames or ()) if str(u).strip()
        }
        self.owner_denied_text = owner_denied_text

        self.script_file = script_file
        self.code_obj = self._load_script(script_file)
        self.runners: dict[int, Runner] = {}
        self.known_chats: set[int] = set()
        self.chat_titles: dict[int, str] = {}
        self._chats_file = chats_file or os.path.join(
            os.path.dirname(os.path.abspath(__file__)),
            "known_chats.json",
        )
        self._load_known_chats()

        self.bot_messages: dict[int, list[int]] = {}
        self.maintenance = False
        self.last_error: str = ""
        self.pending_say_targets: dict[int, int] = {}
        self.pending_inject_targets: dict[int, int] = {}
        self.pending_start_targets: dict[int, bool] = {}

        def _is_owner(user) -> bool:
            if not user:
                return False
            if self.owner_ids and user.id in self.owner_ids:
                return True
            uname = (user.username or "").strip().lstrip("@").lower()
            if self.owner_usernames and uname in self.owner_usernames:
                return True
            return False

        def _register_chat(chat) -> None:
            if chat is None or getattr(chat, "id", None) is None:
                return
            cid = chat.id
            changed = cid not in self.known_chats
            self.known_chats.add(cid)
            title = (
                getattr(chat, "title", None)
                or getattr(chat, "username", None)
                or getattr(chat, "first_name", None)
            )
            if title:
                title_str = str(title)
                if self.chat_titles.get(cid) != title_str:
                    self.chat_titles[cid] = title_str
                    changed = True
            if changed:
                self._save_known_chats()

        def _track_bot_message(target_chat_id: int, msg) -> None:
            if msg is not None and getattr(msg, "message_id", None) is not None:
                self.bot_messages.setdefault(target_chat_id, []).append(msg.message_id)

        def _send_tracked(target_chat_id: int, text: str, reply_markup=None):
            sent = self.api.send_message(target_chat_id, text, reply_markup=reply_markup)
            _track_bot_message(target_chat_id, sent)
            return sent

        def _is_reply_to_bot(message) -> bool:
            reply = getattr(message, "reply_to_message", None)
            if reply is None or reply.from_user is None:
                return False
            return reply.from_user.id == self.bot_id

        def _is_bot_slash_command(raw_cmd_token: str, base_cmd: str) -> bool:
            if not raw_cmd_token:
                return False
            token = raw_cmd_token.strip().lower()
            if not token.startswith(base_cmd):
                return False
            if token == base_cmd:
                return True
            if "@" not in token:
                return False
            cmd_part, mention_part = token.split("@", 1)
            if cmd_part != base_cmd:
                return False
            mention_norm = mention_part.strip().lstrip("@").lower()
            return bool(self.bot_username and mention_norm == self.bot_username)

        def _is_start_command(raw_cmd_token: str) -> bool:
            return _is_bot_slash_command(raw_cmd_token, "/start")

        def _is_stop_command(raw_cmd_token: str) -> bool:
            return _is_bot_slash_command(raw_cmd_token, "/stop")

        def _clear_pending_for_user(uid: int) -> None:
            self.pending_say_targets.pop(uid, None)
            self.pending_inject_targets.pop(uid, None)
            self.pending_start_targets.pop(uid, None)

        def _build_admin_markup() -> types.InlineKeyboardMarkup:
            markup = types.InlineKeyboardMarkup()
            markup.add(
                types.InlineKeyboardButton("Статус", callback_data="adm_status"),
                types.InlineKeyboardButton("Запустити в чаті", callback_data="adm_start_menu"),
            )
            markup.add(
                types.InlineKeyboardButton("Скинути сесію", callback_data="adm_reset_menu"),
                types.InlineKeyboardButton("Пауза для інших", callback_data="adm_maint"),
            )
            markup.add(
                types.InlineKeyboardButton("Перезавантажити скрипт", callback_data="adm_reload"),
                types.InlineKeyboardButton("Остання помилка", callback_data="adm_last_err"),
            )
            return markup

        @self.api.my_chat_member_handler()
        def _on_my_chat_member(update):
            if getattr(update, "chat", None) is not None:
                _register_chat(update.chat)

        @self.api.message_handler(commands=["admin"])
        def _on_admin(message):
            _register_chat(message.chat)
            if not _is_owner(message.from_user):
                _send_tracked(message.chat.id, self.owner_denied_text)
                return
            _send_tracked(
                message.chat.id,
                "Адмін-меню керування ботом:",
                reply_markup=_build_admin_markup(),
            )

        @self.api.callback_query_handler(func=lambda c: c.data and c.data.startswith("adm_"))
        def _on_admin_btn(call):
            if not _is_owner(call.from_user):
                try:
                    self.api.answer_callback_query(call.id, self.owner_denied_text, show_alert=True)
                except Exception:
                    pass
                return

            if not call.message:
                try:
                    self.api.answer_callback_query(call.id, "Повідомлення недоступне", show_alert=True)
                except Exception:
                    pass
                return

            chat_id = call.message.chat.id
            user_id = call.from_user.id
            _register_chat(call.message.chat)

            try:
                if call.data == "adm_menu":
                    _clear_pending_for_user(user_id)
                    self.api.answer_callback_query(call.id, "Меню відкрито")
                    _send_tracked(chat_id, "Адмін-меню керування ботом:", reply_markup=_build_admin_markup())

                elif call.data == "adm_status":
                    active_count = sum(1 for r in self.runners.values() if r.active)
                    mode = "УВІМКНЕНА" if self.maintenance else "ВИМКНЕНА"
                    has_err = "так" if self.last_error else "ні"
                    self.api.answer_callback_query(call.id, "Статус оновлено")
                    _send_tracked(
                        chat_id,
                        f"Активних сесій: {active_count}\nВідомих чатів: {len(self.known_chats)}\nПауза для інших: {mode}\nБули помилки: {has_err}",
                    )

                elif call.data == "adm_start_menu":
                    all_chats = sorted(set(self.known_chats) | set(self.runners.keys()))
                    markup = types.InlineKeyboardMarkup()
                    markup.add(types.InlineKeyboardButton("У поточному чаті", callback_data=f"adm_start_to:{chat_id}"))
                    for cid in all_chats[:10]:
                        if cid != chat_id:
                            name = self.chat_titles.get(cid)
                            label = f"{name} ({cid})" if name else f"Чат {cid}"
                            markup.add(types.InlineKeyboardButton(label, callback_data=f"adm_start_to:{cid}"))
                    markup.add(types.InlineKeyboardButton("Назад", callback_data="adm_menu"))
                    self.api.answer_callback_query(call.id, "Обери чат")
                    _send_tracked(chat_id, "Де запустити скрипт?", reply_markup=markup)

                elif call.data.startswith("adm_start_to:"):
                    target_cid = int(call.data.split(":", 1)[1])
                    self._start_for_user(target_cid)
                    self.api.answer_callback_query(call.id, "Запущено")
                    if target_cid != chat_id:
                        _send_tracked(chat_id, f"Скрипт запущено в чаті {target_cid}.")

                elif call.data == "adm_reset_menu":
                    count = 0
                    for r in list(self.runners.values()):
                        r.active = False
                        count += 1
                    self.runners.clear()
                    self.api.answer_callback_query(call.id, f"Зупинено: {count}")
                    _send_tracked(chat_id, f"Зупинено активних сесій: {count}.")

                elif call.data == "adm_maint":
                    self.maintenance = not self.maintenance
                    state = "увімкнено" if self.maintenance else "вимкнено"
                    self.api.answer_callback_query(call.id, f"Пауза: {state}")
                    _send_tracked(chat_id, f"Режим паузи для інших користувачів {state}.")

                elif call.data == "adm_reload":
                    try:
                        self.code_obj = self._load_script(self.script_file)
                        self.api.answer_callback_query(call.id, "Перезавантажено")
                        _send_tracked(chat_id, f"Файл {self.script_file} перезавантажено.")
                    except Exception as e:
                        self.last_error = traceback.format_exc()
                        self.api.answer_callback_query(call.id, "Помилка", show_alert=True)
                        _send_tracked(chat_id, f"Помилка при перезавантаженні: {e}")

                elif call.data == "adm_last_err":
                    self.api.answer_callback_query(call.id, "Лог помилок")
                    if not self.last_error:
                        _send_tracked(chat_id, "Помилок ще не було.")
                    else:
                        _send_tracked(chat_id, f"Остання помилка:\n\n{self.last_error[-3500:]}")
            except Exception as e:
                self.last_error = traceback.format_exc()
                try:
                    self.api.answer_callback_query(call.id, f"Помилка: {e}", show_alert=True)
                except Exception:
                    pass

        @self.api.message_handler(func=lambda m: m.content_type == "text")
        def _on_message(message):
            chat_id = message.chat.id
            _register_chat(message.chat)
            raw_text = message.text or ""
            text = raw_text.strip()
            first_token = text.split()[0] if text else ""
            user = message.from_user
            user_id = user.id if user else None

            if _is_stop_command(first_token):
                parts = text.split()
                stop_arg = parts[1].lower() if len(parts) > 1 else ""
                if stop_arg == "all":
                    if not _is_owner(user):
                        _send_tracked(chat_id, self.owner_denied_text)
                        return
                    count = 0
                    for r in list(self.runners.values()):
                        r.active = False
                        count += 1
                    self.runners.clear()
                    if user_id is not None:
                        _clear_pending_for_user(user_id)
                    _send_tracked(chat_id, f"Зупинено всі активні сесії ({count}).")
                    return

                addressed_stop = (
                    message.chat.type not in ("group", "supergroup")
                    or _is_reply_to_bot(message)
                    or ("@" in first_token)
                    or _is_owner(user)
                )
                if not addressed_stop:
                    return
                if user_id is not None:
                    _clear_pending_for_user(user_id)
                old_r = self.runners.pop(chat_id, None)
                if old_r is not None:
                    old_r.active = False
                    _send_tracked(chat_id, "Сесію в цьому чаті зупинено.")
                else:
                    _send_tracked(chat_id, "У цьому чаті немає активної сесії.")
                return

            if self.maintenance and not _is_owner(user):
                return

            addressed_in_group = _is_reply_to_bot(message) or _is_start_command(first_token)
            if message.chat.type in ("group", "supergroup") and not addressed_in_group:
                return

            if _is_start_command(first_token):
                self._start_for_user(chat_id)
                return

            runner = self.runners.get(chat_id)
            if runner is None or not runner.active:
                _send_tracked(chat_id, "Напиши /start, щоб почати.")
                return

            runner.inbox.put(raw_text)

    def _load_known_chats(self) -> None:
        try:
            if os.path.exists(self._chats_file):
                with open(self._chats_file, "r", encoding="utf-8") as f:
                    data = json.load(f)
                if isinstance(data, dict):
                    for k, v in data.items():
                        cid = int(k)
                        self.known_chats.add(cid)
                        if v:
                            self.chat_titles[cid] = str(v)
        except Exception:
            pass

    def _save_known_chats(self) -> None:
        try:
            os.makedirs(os.path.dirname(os.path.abspath(self._chats_file)), exist_ok=True)
            payload = {str(cid): self.chat_titles.get(cid, "") for cid in sorted(self.known_chats)}
            with open(self._chats_file, "w", encoding="utf-8") as f:
                json.dump(payload, f, ensure_ascii=False, indent=2)
        except Exception:
            pass

    def _load_script(self, filename: str):
        with open(filename, "r", encoding="utf-8") as f:
            source = f.read()
        tree = ast.parse(source, filename=filename)
        return compile(tree, filename=filename, mode="exec")

    def _start_for_user(self, chat_id: int) -> None:
        old_runner = self.runners.get(chat_id)
        if old_runner is not None:
            old_runner.active = False

        runner = Runner(
            self.api,
            chat_id,
            on_message_sent=lambda cid, mid: self.bot_messages.setdefault(cid, []).append(mid),
        )
        self.runners[chat_id] = runner

        def _worker():
            env = {
                "__name__": "__bot_script__",
                "os": _OSProxy(os),
                "print": runner.out,
                "input": runner.ask,
            }
            try:
                exec(self.code_obj, env)
            except Exception as e:
                self.last_error = traceback.format_exc()
                if runner.active:
                    runner.out(f"Сталася помилка: {e}")
            finally:
                if self.runners.get(chat_id) is runner:
                    self.runners.pop(chat_id, None)

        threading.Thread(target=_worker, daemon=True).start()

    def run(self) -> None:
        print("Bot запущено...")
        try:
            self.api.set_my_commands([
                types.BotCommand("start", "Запустити сесію бота"),
                types.BotCommand("stop", "Зупинити сесію в поточному чаті (або /stop all для всіх)"),
                types.BotCommand("admin", "Відкрити адмін-меню (для власника)"),
            ])
        except Exception:
            pass
        self.api.infinity_polling(timeout=20, long_polling_timeout=20, skip_pending=True)
