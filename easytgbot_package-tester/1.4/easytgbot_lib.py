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
    pass


class InputTimeoutError(TimeoutError):
    pass


def _split_text(text: str, limit: int = MAX_TELEGRAM_MESSAGE_LEN) -> list[str]:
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


def _find_cyrillic_font(size: int):
    from PIL import ImageFont

    candidates = [
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
        "/usr/share/fonts/truetype/noto/NotoSans-Regular.ttf",
        "/system/fonts/Roboto-Regular.ttf",
        "/system/fonts/DroidSans.ttf",
        "C:/Windows/Fonts/arial.ttf",
        "C:/Windows/Fonts/segoeui.ttf",
    ]
    for path in candidates:
        p = Path(path)
        if p.exists():
            try:
                return ImageFont.truetype(str(p), size=size)
            except OSError:
                continue
    return ImageFont.load_default()


def _wrap_text(draw, text: str, font, max_width: int) -> list[str]:
    if max_width <= 20:
        return [str(text)]

    lines: list[str] = []
    for paragraph in str(text).splitlines() or [""]:
        words = paragraph.split(" ")
        current = ""
        for word in words:
            candidate = f"{current} {word}".strip() if current else word
            bbox = draw.textbbox((0, 0), candidate, font=font)
            w = bbox[2] - bbox[0]
            if w <= max_width:
                current = candidate
            else:
                if current:
                    lines.append(current)
                word_w = draw.textbbox((0, 0), word, font=font)[2] - draw.textbbox((0, 0), word, font=font)[0]
                if word_w > max_width:
                    chunk = ""
                    for ch in word:
                        test_chunk = chunk + ch
                        cw = draw.textbbox((0, 0), test_chunk, font=font)[2] - draw.textbbox((0, 0), test_chunk, font=font)[0]
                        if cw <= max_width:
                            chunk = test_chunk
                        else:
                            if chunk:
                                lines.append(chunk)
                            chunk = ch
                    current = chunk
                else:
                    current = word
        lines.append(current)
    return lines


def _parse_bar_entry(raw_val: Any, default_color: str) -> tuple[float, str]:
    if isinstance(raw_val, (tuple, list)) and len(raw_val) >= 2:
        val = max(0.0, min(100.0, float(raw_val[0])))
        color = str(raw_val[1]) if raw_val[1] else default_color
        return val, color
    if isinstance(raw_val, dict):
        val = max(0.0, min(100.0, float(raw_val.get("value", 0.0))))
        color = str(raw_val.get("color", default_color))
        return val, color
    return max(0.0, min(100.0, float(raw_val))), default_color


def render_ui_card(
    output_path: str | Path,
    title: str = "СТАТУС",
    items: dict[str, Any] | None = None,
    bars: dict[str, Any] | None = None,
    notes: str | list[str] | None = None,
    row_items: list[str] | dict[str, Any] | None = None,
    align: str = "left",
    bg_color: str = "#000000",
    fg_color: str = "#FFFFFF",
    title_color: str | None = None,
    border_color: str | None = None,
    bar_bg_color: str | None = None,
    width: int = 640,
    min_height: int = 200,
) -> Path:
    try:
        from PIL import Image, ImageDraw
    except ImportError as exc:
        raise RuntimeError(
            "Для малювання картки потрібен пакет Pillow (PIL). Встанови його: pip install pillow"
        ) from exc

    out = Path(output_path).expanduser().resolve()
    out.parent.mkdir(parents=True, exist_ok=True)

    items = items or {}
    bars = bars or {}
    effective_border = border_color if border_color is not None else fg_color
    effective_title_color = title_color if title_color is not None else fg_color

    norm_align = (align or "left").strip().lower()
    if norm_align in ("up", "top"):
        h_align = "left"
        v_mode = "top"
    elif norm_align in ("down", "bottom"):
        h_align = "left"
        v_mode = "bottom"
    elif norm_align in ("right", "center", "left"):
        h_align = norm_align
        v_mode = "top"
    else:
        h_align = "left"
        v_mode = "top"

    title_font = _find_cyrillic_font(26)
    body_font = _find_cyrillic_font(20)
    small_font = _find_cyrillic_font(16)

    probe_img = Image.new("RGB", (width, 100), color=bg_color)
    probe_draw = ImageDraw.Draw(probe_img)

    pad_x = 28
    pad_y = 24
    inner_w = max(120, width - pad_x * 2)
    line_step = 28
    bar_step = 50
    row_box_h = 64

    elements: list[tuple[str, ...]] = []

    for key, val in items.items():
        for wline in _wrap_text(probe_draw, f"{key}: {val}", body_font, inner_w):
            elements.append(("line", wline, body_font))

    if row_items:
        if isinstance(row_items, dict):
            row_cells = [f"{k}: {v}" for k, v in row_items.items()]
        else:
            row_cells = [str(x) for x in row_items]
        if row_cells:
            if elements:
                elements.append(("spacer", 12))
            elements.append(("row", row_cells))

    if notes:
        note_list = [notes] if isinstance(notes, str) else list(notes)
        if elements:
            elements.append(("spacer", 10))
        for note in note_list:
            for wline in _wrap_text(probe_draw, str(note), small_font, inner_w):
                elements.append(("line", wline, small_font))

    if bars:
        if elements:
            elements.append(("spacer", 10))
        for label, raw_val in bars.items():
            clamped, bar_color = _parse_bar_entry(raw_val, fg_color)
            elements.append(("bar", str(label), clamped, bar_color))

    content_h = 0
    for el in elements:
        if el[0] == "line":
            content_h += line_step
        elif el[0] == "spacer":
            content_h += int(el[1])
        elif el[0] == "row":
            content_h += row_box_h + 10
        elif el[0] == "bar":
            content_h += bar_step

    header_h = 46
    total_height = max(min_height, pad_y * 2 + header_h + 12 + content_h)

    img = Image.new("RGB", (width, total_height), color=bg_color)
    draw = ImageDraw.Draw(img)

    draw.rectangle(
        [8, 8, width - 9, total_height - 9],
        outline=effective_border,
        width=2,
    )

    y = pad_y
    if h_align == "center":
        tb = draw.textbbox((0, 0), str(title), font=title_font)
        tw = tb[2] - tb[0]
        title_x = pad_x + max(0, (inner_w - tw) // 2)
    elif h_align == "right":
        tb = draw.textbbox((0, 0), str(title), font=title_font)
        tw = tb[2] - tb[0]
        title_x = width - pad_x - tw
    else:
        title_x = pad_x

    draw.text((title_x, y), str(title), fill=effective_title_color, font=title_font)
    y += header_h
    draw.line([(pad_x, y - 6), (width - pad_x, y - 6)], fill=effective_border, width=1)
    y += 10

    available_body_h = total_height - y - pad_y
    if v_mode == "bottom" and available_body_h > content_h:
        y += available_body_h - content_h

    bar_x0 = pad_x
    bar_x1 = width - pad_x
    bar_w = bar_x1 - bar_x0
    bar_h = 14

    for el in elements:
        kind = el[0]
        if kind == "line":
            _, text_str, fnt = el
            bbox = draw.textbbox((0, 0), text_str, font=fnt)
            tw = bbox[2] - bbox[0]
            if h_align == "right":
                tx = width - pad_x - tw
            elif h_align == "center":
                tx = pad_x + max(0, (inner_w - tw) // 2)
            else:
                tx = pad_x
            draw.text((tx, y), text_str, fill=fg_color, font=fnt)
            y += line_step
        elif kind == "spacer":
            y += int(el[1])
        elif kind == "row":
            _, row_cells = el
            count = len(row_cells)
            gap = 14
            cell_w = max(40, (inner_w - gap * (count - 1)) // count)
            for idx, cell_text in enumerate(row_cells):
                cx0 = pad_x + idx * (cell_w + gap)
                cx1 = cx0 + cell_w
                cy0 = y
                cy1 = y + row_box_h
                draw.rectangle([cx0, cy0, cx1, cy1], outline=effective_border, width=2)
                cb = draw.textbbox((0, 0), cell_text, font=body_font)
                cw = cb[2] - cb[0]
                ch = cb[3] - cb[1]
                tx = cx0 + max(0, (cell_w - cw) // 2)
                ty = cy0 + max(0, (row_box_h - ch) // 2) - cb[1]
                draw.text((tx, ty), cell_text, fill=fg_color, font=body_font)
            y += row_box_h + 10
        elif kind == "bar":
            _, label, clamped, bar_color = el
            ratio = clamped / 100.0
            label_str = f"{label}: {int(round(clamped))}%"
            bbox = draw.textbbox((0, 0), label_str, font=small_font)
            tw = bbox[2] - bbox[0]
            if h_align == "right":
                lx = width - pad_x - tw
            elif h_align == "center":
                lx = pad_x + max(0, (inner_w - tw) // 2)
            else:
                lx = pad_x
            draw.text((lx, y), label_str, fill=fg_color, font=small_font)
            by = y + 22
            if bar_bg_color:
                draw.rectangle([bar_x0, by, bar_x1, by + bar_h], fill=bar_bg_color, outline=effective_border, width=2)
            else:
                draw.rectangle([bar_x0, by, bar_x1, by + bar_h], outline=effective_border, width=2)
            fill_w = int(round((bar_w - 4) * ratio))
            if fill_w > 0:
                draw.rectangle([bar_x0 + 2, by + 2, bar_x0 + 2 + fill_w, by + bar_h - 2], fill=bar_color)
            y += bar_step

    img.save(out, format="PNG")
    return out


class LiveMessage:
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


class LiveCard:
    def __init__(self, session: "ChatSession", message_id: int, image_path: Path) -> None:
        self._session = session
        self.message_id = message_id
        self.image_path = image_path

    def update(
        self,
        title: str = "СТАТУС",
        items: dict[str, Any] | None = None,
        bars: dict[str, Any] | None = None,
        notes: str | list[str] | None = None,
        row_items: list[str] | dict[str, Any] | None = None,
        align: str = "left",
        bg_color: str = "#000000",
        fg_color: str = "#FFFFFF",
        title_color: str | None = None,
        border_color: str | None = None,
        bar_bg_color: str | None = None,
        width: int = 640,
        min_height: int = 200,
        caption: str | None = None,
    ) -> "LiveCard":
        return self._session.ui_card(
            title=title,
            items=items,
            bars=bars,
            notes=notes,
            row_items=row_items,
            align=align,
            bg_color=bg_color,
            fg_color=fg_color,
            title_color=title_color,
            border_color=border_color,
            bar_bg_color=bar_bg_color,
            width=width,
            min_height=min_height,
            caption=caption,
            new=False,
            target_message_id=self.message_id,
            filename=self.image_path.name,
        )


class MediaSender:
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
        self.last_card_message_id: int | None = None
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

    def _resolve_script_path(self, script_file: str | os.PathLike[str], current_script: Path | None = None) -> Path:
        path = Path(script_file).expanduser()
        if path.is_absolute():
            return path.resolve()
        base_dir = current_script.parent if current_script is not None else self._script_dir()
        candidate = (base_dir / path).resolve()
        if candidate.exists():
            return candidate
        fallback = (self._script_dir() / path).resolve()
        return fallback

    def resolve_save_path(self, filename: str | os.PathLike[str], for_write: bool = False) -> Path:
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
        self._check_stopped()
        target = self.resolve_save_path(filename, for_write=True)
        if isinstance(data, str):
            target.write_text(data, encoding="utf-8")
        else:
            target.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        return target

    def load_state(self, filename: str | os.PathLike[str], default: Any = None, as_json: bool = True) -> Any:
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

    def ui_card(
        self,
        title: str = "СТАТУС",
        items: dict[str, Any] | None = None,
        bars: dict[str, Any] | None = None,
        notes: str | list[str] | None = None,
        row_items: list[str] | dict[str, Any] | None = None,
        buttons: list[str] | None = None,
        button_prompt: str = "Обери дію:",
        columns: int | None = None,
        align: str = "left",
        bg_color: str = "#000000",
        fg_color: str = "#FFFFFF",
        title_color: str | None = None,
        border_color: str | None = None,
        bar_bg_color: str | None = None,
        width: int = 640,
        min_height: int = 200,
        caption: str | None = None,
        new: bool = True,
        target_message_id: int | None = None,
        filename: str = "ui_card.png",
    ) -> LiveCard:
        self._check_stopped()
        img_path = self.resolve_save_path(filename, for_write=True)
        render_ui_card(
            output_path=img_path,
            title=title,
            items=items,
            bars=bars,
            notes=notes,
            row_items=row_items,
            align=align,
            bg_color=bg_color,
            fg_color=fg_color,
            title_color=title_color,
            border_color=border_color,
            bar_bg_color=bar_bg_color,
            width=width,
            min_height=min_height,
        )

        msg_id = target_message_id if target_message_id is not None else self.last_card_message_id
        effective_parse_mode = self.bot_instance.parse_mode

        if not new and msg_id is not None:
            try:
                with open(img_path, "rb") as fh:
                    media = types.InputMediaPhoto(
                        media=fh,
                        caption=caption,
                        parse_mode=effective_parse_mode,
                    )
                    self.bot_instance.tg.edit_message_media(
                        chat_id=self.chat_id,
                        message_id=msg_id,
                        media=media,
                    )
                self.last_card_message_id = msg_id
                card_obj = LiveCard(self, msg_id, img_path)
            except telebot.apihelper.ApiTelegramException as exc:
                if "message is not modified" in str(exc).lower():
                    card_obj = LiveCard(self, msg_id, img_path)
                else:
                    with open(img_path, "rb") as fh:
                        sent = self.bot_instance.tg.send_photo(
                            self.chat_id,
                            fh,
                            caption=caption,
                            parse_mode=effective_parse_mode,
                        )
                    self.last_card_message_id = sent.message_id
                    card_obj = LiveCard(self, sent.message_id, img_path)
        else:
            with open(img_path, "rb") as fh:
                sent = self.bot_instance.tg.send_photo(
                    self.chat_id,
                    fh,
                    caption=caption,
                    parse_mode=effective_parse_mode,
                )
            self.last_card_message_id = sent.message_id
            card_obj = LiveCard(self, sent.message_id, img_path)

        if buttons:
            return self.custom_input(button_prompt, b=buttons, columns=columns)  # type: ignore[return-value]

        return card_obj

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
        new: bool = True,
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

        if not new and self.last_message_id is not None and len(prompt_text) <= MAX_TELEGRAM_MESSAGE_LEN:
            try:
                self.edit_message(self.last_message_id, prompt_text, reply_markup=markup)
                msg_id = self.last_message_id
            except telebot.apihelper.ApiTelegramException:
                msg_id = self._send_chunked(prompt_text, reply_markup=markup, parse_mode=self.bot_instance.parse_mode)
        else:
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

    def _make_continue_fn(self, namespace: dict[str, Any], current_script: Path):
        def _continue_script(script_file: str | os.PathLike[str]) -> None:
            self._check_stopped()
            next_path = self._resolve_script_path(script_file, current_script=current_script)
            if not next_path.exists():
                raise FileNotFoundError(f"Файл продовження не знайдено: {next_path}")
            prev_file = namespace.get("__file__")
            prev_continue = namespace.get("continue_script")
            namespace["__file__"] = str(next_path)
            namespace["continue_script"] = self._make_continue_fn(namespace, next_path)
            try:
                code_text = next_path.read_text(encoding="utf-8")
                compiled = compile(code_text, str(next_path), "exec")
                exec(compiled, namespace)
            finally:
                namespace["__file__"] = prev_file
                namespace["continue_script"] = prev_continue

        return _continue_script

    def _run_script(self) -> None:
        script_path = self.bot_instance.script_path
        namespace: dict[str, Any] = {
            "__name__": "__main__",
            "__file__": str(script_path),
            "print": self.custom_print,
            "input": self.custom_input,
            "edit_message": self.edit_message,
            "ui_card": self.ui_card,
            "render_card": render_ui_card,
            "save_state": self.save_state,
            "load_state": self.load_state,
            "resolve_save_path": self.resolve_save_path,
            "send_photo": self.media.photo,
            "send_document": self.media.document,
            "send_audio": self.media.audio,
        }
        namespace["continue_script"] = self._make_continue_fn(namespace, script_path)

        try:
            code_text = script_path.read_text(encoding="utf-8")
            compiled = compile(code_text, str(script_path), "exec")
            exec(compiled, namespace)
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