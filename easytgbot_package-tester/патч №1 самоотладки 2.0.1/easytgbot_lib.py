from __future__ import annotations

import asyncio
import json
import os
import re
import threading
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterable

from PIL import Image, ImageDraw, ImageFont
from telegram import Bot as TgBot
from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import (
    Application,
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

MEDIA_EXTENSIONS = {
    ".png",
    ".jpg",
    ".jpeg",
    ".webp",
    ".gif",
    ".mp4",
    ".mov",
    ".avi",
    ".mkv",
    ".mp3",
    ".wav",
    ".ogg",
    ".flac",
    ".m4a",
}

DOCUMENT_EXTENSIONS = {
    ".txt",
    ".json",
    ".csv",
    ".md",
    ".log",
    ".xml",
    ".yaml",
    ".yml",
    ".zip",
    ".pdf",
    ".doc",
    ".docx",
    ".xls",
    ".xlsx",
}


def _sanitize_relative_path(raw_path: str | Path) -> Path:
    text = str(raw_path).strip().replace("\\", "/")
    parts = [p for p in Path(text).parts if p not in ("", ".", "..")]
    if not parts:
        raise ValueError("Invalid file path")
    safe_parts = [re.sub(r'[<>:"|?*]', "_", part) for part in parts]
    return Path(*safe_parts)


def _ensure_within_base(base_dir: Path, target_path: Path) -> Path:
    base_resolved = base_dir.resolve()
    target_resolved = target_path.resolve()
    if target_resolved != base_resolved and base_resolved not in target_resolved.parents:
        raise ValueError(f"Path escapes base directory: {target_path}")
    return target_resolved


@dataclass
class WorkspacePaths:
    root_dir: Path
    saves_dir: Path
    media_dir: Path
    documents_dir: Path

    @classmethod
    def from_root(cls, root_dir: str | Path) -> "WorkspacePaths":
        root = Path(root_dir).resolve()
        return cls(
            root_dir=root,
            saves_dir=root / "saves",
            media_dir=root / "content" / "media",
            documents_dir=root / "content" / "documents",
        )

    def ensure_all(self) -> None:
        self.saves_dir.mkdir(parents=True, exist_ok=True)
        self.media_dir.mkdir(parents=True, exist_ok=True)
        self.documents_dir.mkdir(parents=True, exist_ok=True)

    def resolve_content_path(self, filename: str | Path, for_write: bool = False) -> Path:
        self.ensure_all()
        rel = _sanitize_relative_path(filename)
        first = rel.parts[0].lower()

        if first == "content" and len(rel.parts) >= 2:
            sub = rel.parts[1].lower()
            if sub == "media":
                base = self.media_dir
                inner = Path(*rel.parts[2:]) if len(rel.parts) > 2 else Path(rel.name)
            elif sub == "documents":
                base = self.documents_dir
                inner = Path(*rel.parts[2:]) if len(rel.parts) > 2 else Path(rel.name)
            else:
                base = self.documents_dir
                inner = Path(*rel.parts[1:])
        elif first in ("media", "documents") and len(rel.parts) >= 2:
            base = self.media_dir if first == "media" else self.documents_dir
            inner = Path(*rel.parts[1:])
        else:
            ext = rel.suffix.lower()
            base = self.media_dir if ext in MEDIA_EXTENSIONS else self.documents_dir
            inner = rel

        resolved = _ensure_within_base(base, base / inner)
        if for_write:
            resolved.parent.mkdir(parents=True, exist_ok=True)
        return resolved

    def resolve_save_path(self, filename: str | Path, for_write: bool = False) -> Path:
        self.ensure_all()
        rel = _sanitize_relative_path(filename)
        if rel.parts[0].lower() == "saves" and len(rel.parts) > 1:
            inner = Path(*rel.parts[1:])
        else:
            inner = rel
        resolved = _ensure_within_base(self.saves_dir, self.saves_dir / inner)
        if for_write:
            resolved.parent.mkdir(parents=True, exist_ok=True)
        return resolved

    def list_files(self, folder: str | Path = "content/documents") -> list[str]:
        self.ensure_all()
        raw = str(folder).strip().replace("\\", "/").strip("/")
        lower = raw.lower()
        if lower in ("saves",):
            base = self.saves_dir
        elif lower in ("content/media", "media"):
            base = self.media_dir
        elif lower in ("content/documents", "documents", "content"):
            base = self.documents_dir if lower != "content" else (self.root_dir / "content")
        else:
            rel = _sanitize_relative_path(raw)
            base = _ensure_within_base(self.root_dir, self.root_dir / rel)

        if not base.exists():
            return []

        results: list[str] = []
        for p in sorted(base.rglob("*")):
            if p.is_file():
                results.append(p.relative_to(self.root_dir).as_posix())
        return results


def _detect_json_mode(path: str | Path, as_json: bool | None) -> bool:
    if as_json is not None:
        return bool(as_json)
    return Path(str(path)).suffix.lower() == ".json"


@dataclass
class LiveMessage:
    chat_id: int
    message_id: int
    runtime: "BotRuntime"

    def edit(
        self,
        text: str,
        parse_mode: str | None = None,
        reply_markup: InlineKeyboardMarkup | None = None,
    ) -> "LiveMessage":
        self.runtime.edit_message_sync(
            chat_id=self.chat_id,
            message_id=self.message_id,
            text=text,
            parse_mode=parse_mode,
            reply_markup=reply_markup,
        )
        return self


@dataclass
class LiveCard:
    chat_id: int
    message_id: int
    filename: str
    runtime: "BotRuntime"
    last_image_path: Path

    def update(
        self,
        title: str = "",
        items: dict[str, Any] | list[Any] | None = None,
        row_items: dict[str, Any] | list[Any] | None = None,
        bars: dict[str, Any] | None = None,
        notes: str | list[str] | None = None,
        align: str = "left",
        bg_color: str = "#000000",
        fg_color: str = "#FFFFFF",
        title_color: str | None = None,
        border_color: str = "#666666",
        bar_bg_color: str = "#222222",
        width: int = 640,
        min_height: int = 200,
        caption: str | None = None,
    ) -> "LiveCard":
        out_path = self.runtime.paths.resolve_content_path(self.filename, for_write=True)
        render_card(
            output_path=out_path,
            title=title,
            items=items,
            row_items=row_items,
            bars=bars,
            notes=notes,
            align=align,
            bg_color=bg_color,
            fg_color=fg_color,
            title_color=title_color,
            border_color=border_color,
            bar_bg_color=bar_bg_color,
            width=width,
            min_height=min_height,
        )
        if not out_path.exists():
            render_card(
                output_path=out_path,
                title=title,
                items=items,
                row_items=row_items,
                bars=bars,
                notes=notes,
                align=align,
                bg_color=bg_color,
                fg_color=fg_color,
                title_color=title_color,
                border_color=border_color,
                bar_bg_color=bar_bg_color,
                width=width,
                min_height=min_height,
            )
        self.runtime.edit_photo_sync(
            chat_id=self.chat_id,
            message_id=self.message_id,
            photo_path=out_path,
            caption=caption,
        )
        self.last_image_path = out_path
        return self


def _load_font(size: int) -> ImageFont.ImageFont | ImageFont.FreeTypeFont:
    candidates = [
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
        "C:/Windows/Fonts/arial.ttf",
        "C:/Windows/Fonts/segoeui.ttf",
    ]
    for candidate in candidates:
        if os.path.exists(candidate):
            try:
                return ImageFont.truetype(candidate, size=size)
            except OSError:
                continue
    return ImageFont.load_default()


def _parse_bar_spec(spec: Any, default_color: str) -> tuple[float, str]:
    if isinstance(spec, (tuple, list)) and len(spec) >= 2:
        val = float(spec[0])
        color = str(spec[1]) if spec[1] else default_color
        return max(0.0, min(100.0, val)), color
    if isinstance(spec, dict):
        raw_val = spec.get("value", spec.get("val", 0))
        val = float(raw_val)
        color = str(spec.get("color") or default_color)
        return max(0.0, min(100.0, val)), color
    return max(0.0, min(100.0, float(spec))), default_color


def render_card(
    output_path: str | Path,
    title: str = "",
    items: dict[str, Any] | list[Any] | None = None,
    row_items: dict[str, Any] | list[Any] | None = None,
    bars: dict[str, Any] | None = None,
    notes: str | list[str] | None = None,
    align: str = "left",
    bg_color: str = "#000000",
    fg_color: str = "#FFFFFF",
    title_color: str | None = None,
    border_color: str = "#666666",
    bar_bg_color: str = "#222222",
    width: int = 640,
    min_height: int = 200,
) -> Path:
    dest = Path(output_path)
    dest.parent.mkdir(parents=True, exist_ok=True)

    title_font = _load_font(26)
    body_font = _load_font(18)
    small_font = _load_font(15)

    active_title_color = title_color or fg_color
    pad_x = 28
    pad_y = 24
    line_gap = 10

    lines: list[tuple[str, str, Any]] = []
    if title:
        lines.append(("title", title, title_font))

    if items:
        if isinstance(items, dict):
            for k, v in items.items():
                lines.append(("text", f"{k}: {v}", body_font))
        else:
            for item in items:
                lines.append(("text", str(item), body_font))

    row_entries: list[str] = []
    if row_items:
        if isinstance(row_items, dict):
            row_entries = [f"{k}: {v}" for k, v in row_items.items()]
        else:
            row_entries = [str(x) for x in row_items]

    bar_entries: list[tuple[str, float, str]] = []
    if bars:
        for label, spec in bars.items():
            pct, col = _parse_bar_spec(spec, fg_color)
            bar_entries.append((str(label), pct, col))

    note_entries: list[str] = []
    if notes:
        if isinstance(notes, list):
            note_entries = [str(n) for n in notes]
        else:
            note_entries = [str(notes)]

    estimated_h = pad_y * 2 + len(lines) * 34
    if row_entries:
        estimated_h += 54
    if bar_entries:
        estimated_h += len(bar_entries) * 36 + 12
    if note_entries:
        estimated_h += len(note_entries) * 26 + 12

    height = max(min_height, estimated_h)
    img = Image.new("RGB", (width, height), color=bg_color)
    draw = ImageDraw.Draw(img)
    draw.rectangle([4, 4, width - 5, height - 5], outline=border_color, width=2)

    y = pad_y

    def aligned_x(text_w: int) -> int:
        if align == "center":
            return max(pad_x, (width - text_w) // 2)
        if align == "right":
            return max(pad_x, width - pad_x - text_w)
        return pad_x

    for kind, content, font in lines:
        bbox = draw.textbbox((0, 0), content, font=font)
        tw = bbox[2] - bbox[0]
        th = bbox[3] - bbox[1]
        color = active_title_color if kind == "title" else fg_color
        draw.text((aligned_x(tw), y), content, fill=color, font=font)
        y += th + line_gap

    if row_entries:
        y += 4
        gap = 10
        avail_w = width - pad_x * 2 - gap * (len(row_entries) - 1)
        box_w = max(60, avail_w // len(row_entries))
        box_h = 34
        total_row_w = box_w * len(row_entries) + gap * (len(row_entries) - 1)
        start_x = aligned_x(total_row_w)
        for idx, entry in enumerate(row_entries):
            bx = start_x + idx * (box_w + gap)
            draw.rectangle([bx, y, bx + box_w, y + box_h], outline=border_color, width=1)
            bbox = draw.textbbox((0, 0), entry, font=small_font)
            tw = bbox[2] - bbox[0]
            th = bbox[3] - bbox[1]
            tx = bx + max(4, (box_w - tw) // 2)
            ty = y + max(4, (box_h - th) // 2)
            draw.text((tx, ty), entry, fill=fg_color, font=small_font)
        y += box_h + line_gap + 4

    if bar_entries:
        y += 4
        bar_h = 18
        for label, pct, col in bar_entries:
            label_text = f"{label}: {int(pct)}%"
            bbox = draw.textbbox((0, 0), label_text, font=small_font)
            tw = bbox[2] - bbox[0]
            th = bbox[3] - bbox[1]
            draw.text((pad_x, y), label_text, fill=fg_color, font=small_font)
            y += th + 4
            bar_w = width - pad_x * 2
            draw.rectangle([pad_x, y, pad_x + bar_w, y + bar_h], fill=bar_bg_color, outline=border_color)
            fill_w = int(bar_w * (pct / 100.0))
            if fill_w > 0:
                draw.rectangle([pad_x, y, pad_x + fill_w, y + bar_h], fill=col)
            y += bar_h + line_gap

    for note in note_entries:
        bbox = draw.textbbox((0, 0), note, font=small_font)
        tw = bbox[2] - bbox[0]
        th = bbox[3] - bbox[1]
        draw.text((aligned_x(tw), y), note, fill=fg_color, font=small_font)
        y += th + 6

    img.save(dest)
    return dest


@dataclass
class UserSession:
    chat_id: int
    user_id: int
    loop: asyncio.AbstractEventLoop
    bot: TgBot
    paths: WorkspacePaths
    script_file: Path
    button_columns: int = 1
    clear_buttons_on_click: bool = True
    last_message_id: int | None = None
    last_card: LiveCard | None = None
    pending_future: asyncio.Future | None = None
    pending_button_msg_id: int | None = None
    script_globals: dict[str, Any] = field(default_factory=dict)
    stop_requested: bool = False

    def resolve_response(self, value: Any) -> None:
        if self.pending_future and not self.pending_future.done():
            self.loop.call_soon_threadsafe(self.pending_future.set_result, value)


class ScriptStopped(Exception):
    pass


class BotRuntime:
    def __init__(
        self,
        token: str,
        script_file: str | Path = "script.py",
        button_columns: int = 1,
        clear_buttons_on_click: bool = True,
        base_dir: str | Path | None = None,
    ) -> None:
        self.token = token
        self.paths = WorkspacePaths.from_root(base_dir or Path.cwd())
        self.paths.ensure_all()
        self.script_file = self._resolve_script_path(script_file)
        self.button_columns = button_columns
        self.clear_buttons_on_click = clear_buttons_on_click
        self.sessions: dict[int, UserSession] = {}
        self._tls = threading.local()
        self.self_heal_workspace()


    def self_heal_workspace(self) -> list[str]:
        """Ensure required workspace folders exist and recover from minor runtime state issues."""
        actions: list[str] = []
        for folder, label in [
            (self.paths.saves_dir, "saves"),
            (self.paths.media_dir, "content/media"),
            (self.paths.documents_dir, "content/documents"),
        ]:
            if not folder.exists():
                folder.mkdir(parents=True, exist_ok=True)
                actions.append(f"recreated:{label}")
        return actions

    def _recover_corrupt_json(self, target: Path, raw_text: str, default: Any) -> Any:
        """Backup corrupted JSON file instead of silently losing it and return fallback default."""
        try:
            corrupt_dir = self.paths.saves_dir / "_corrupt_backups"
            corrupt_dir.mkdir(parents=True, exist_ok=True)
            backup_name = f"{target.name}.corrupt.bak"
            (corrupt_dir / backup_name).write_text(raw_text, encoding="utf-8")
        except Exception:
            pass
        return default

    def _resolve_script_path(self, script_path: str | Path) -> Path:
        p = Path(script_path)
        if p.is_absolute():
            return p.resolve()
        candidate_root = (self.paths.root_dir / p).resolve()
        if candidate_root.exists():
            return candidate_root
        candidate_docs = self.paths.resolve_content_path(p, for_write=False)
        if candidate_docs.exists():
            return candidate_docs
        return candidate_root

    def set_current_session(self, session: UserSession | None) -> None:
        self._tls.session = session

    def get_session(self) -> UserSession:
        session = getattr(self._tls, "session", None)
        if session is None:
            raise RuntimeError("No active user session in current execution context")
        return session

    def _run_coro(self, coro: Any, session: UserSession, timeout: float | None = None) -> Any:
        future = asyncio.run_coroutine_threadsafe(coro, session.loop)
        return future.result(timeout=timeout)

    def send_text_sync(
        self,
        text: str,
        parse_mode: str | None = None,
        reply_markup: InlineKeyboardMarkup | None = None,
        new: bool = True,
    ) -> LiveMessage:
        session = self.get_session()
        if session.stop_requested:
            raise ScriptStopped()

        async def _op() -> int:
            if not new and session.last_message_id is not None:
                try:
                    await session.bot.edit_message_text(
                        chat_id=session.chat_id,
                        message_id=session.last_message_id,
                        text=text,
                        parse_mode=parse_mode,
                        reply_markup=reply_markup,
                    )
                    return session.last_message_id
                except Exception:
                    pass
            msg = await session.bot.send_message(
                chat_id=session.chat_id,
                text=text,
                parse_mode=parse_mode,
                reply_markup=reply_markup,
            )
            session.last_message_id = msg.message_id
            return msg.message_id

        msg_id = self._run_coro(_op(), session)
        return LiveMessage(chat_id=session.chat_id, message_id=msg_id, runtime=self)

    def edit_message_sync(
        self,
        chat_id: int,
        message_id: int,
        text: str,
        parse_mode: str | None = None,
        reply_markup: InlineKeyboardMarkup | None = None,
    ) -> None:
        session = self.get_session()

        async def _op() -> None:
            await session.bot.edit_message_text(
                chat_id=chat_id,
                message_id=message_id,
                text=text,
                parse_mode=parse_mode,
                reply_markup=reply_markup,
            )

        self._run_coro(_op(), session)

    def edit_photo_sync(
        self,
        chat_id: int,
        message_id: int,
        photo_path: Path,
        caption: str | None = None,
    ) -> None:
        session = self.get_session()

        async def _op() -> None:
            from telegram import InputMediaPhoto

            with open(photo_path, "rb") as fh:
                media = InputMediaPhoto(media=fh, caption=caption)
                await session.bot.edit_message_media(
                    chat_id=chat_id,
                    message_id=message_id,
                    media=media,
                )

        self._run_coro(_op(), session)

    def send_photo_sync(self, file_path: str | Path, caption: str | None = None) -> int:
        session = self.get_session()
        raw_path = Path(file_path)
        if raw_path.is_absolute() and raw_path.exists():
            resolved = raw_path.resolve()
        else:
            try:
                resolved = self.paths.resolve_content_path(file_path, for_write=False)
            except ValueError:
                resolved = self.paths.resolve_save_path(file_path, for_write=False)
            if not resolved.exists():
                candidate = (self.paths.root_dir / raw_path).resolve()
                if candidate.exists():
                    resolved = candidate

        async def _op() -> int:
            with open(resolved, "rb") as fh:
                msg = await session.bot.send_photo(
                    chat_id=session.chat_id,
                    photo=fh,
                    caption=caption,
                )
            session.last_message_id = msg.message_id
            return msg.message_id

        return self._run_coro(_op(), session)

    def send_document_sync(self, file_path: str | Path, caption: str | None = None) -> int:
        session = self.get_session()
        resolved = self.paths.resolve_content_path(file_path, for_write=False)
        if not resolved.exists():
            resolved = self.paths.resolve_save_path(file_path, for_write=False)
        if not resolved.exists():
            resolved = Path(file_path)

        async def _op() -> int:
            with open(resolved, "rb") as fh:
                msg = await session.bot.send_document(
                    chat_id=session.chat_id,
                    document=fh,
                    caption=caption,
                )
            session.last_message_id = msg.message_id
            return msg.message_id

        return self._run_coro(_op(), session)

    def send_audio_sync(self, file_path: str | Path, caption: str | None = None) -> int:
        session = self.get_session()
        raw_path = Path(file_path)
        if raw_path.is_absolute() and raw_path.exists():
            resolved = raw_path.resolve()
        else:
            try:
                resolved = self.paths.resolve_content_path(file_path, for_write=False)
            except ValueError:
                resolved = self.paths.resolve_save_path(file_path, for_write=False)
            if not resolved.exists():
                candidate = (self.paths.root_dir / raw_path).resolve()
                if candidate.exists():
                    resolved = candidate

        async def _op() -> int:
            with open(resolved, "rb") as fh:
                msg = await session.bot.send_audio(
                    chat_id=session.chat_id,
                    audio=fh,
                    caption=caption,
                )
            session.last_message_id = msg.message_id
            return msg.message_id

        return self._run_coro(_op(), session)

    def send_card_sync(
        self,
        title: str = "",
        items: dict[str, Any] | list[Any] | None = None,
        row_items: dict[str, Any] | list[Any] | None = None,
        bars: dict[str, Any] | None = None,
        notes: str | list[str] | None = None,
        align: str = "left",
        bg_color: str = "#000000",
        fg_color: str = "#FFFFFF",
        title_color: str | None = None,
        border_color: str = "#666666",
        bar_bg_color: str = "#222222",
        width: int = 640,
        min_height: int = 200,
        caption: str | None = None,
        new: bool = True,
        filename: str = "card.png",
    ) -> LiveCard:
        session = self.get_session()
        out_path = self.paths.resolve_content_path(filename, for_write=True)
        render_card(
            output_path=out_path,
            title=title,
            items=items,
            row_items=row_items,
            bars=bars,
            notes=notes,
            align=align,
            bg_color=bg_color,
            fg_color=fg_color,
            title_color=title_color,
            border_color=border_color,
            bar_bg_color=bar_bg_color,
            width=width,
            min_height=min_height,
        )

        async def _op() -> tuple[int, Path]:
            if not new and session.last_card is not None:
                try:
                    from telegram import InputMediaPhoto

                    with open(out_path, "rb") as fh:
                        media = InputMediaPhoto(media=fh, caption=caption)
                        await session.bot.edit_message_media(
                            chat_id=session.chat_id,
                            message_id=session.last_card.message_id,
                            media=media,
                        )
                    return session.last_card.message_id, out_path
                except Exception:
                    pass
            with open(out_path, "rb") as fh:
                msg = await session.bot.send_photo(
                    chat_id=session.chat_id,
                    photo=fh,
                    caption=caption,
                )
            session.last_message_id = msg.message_id
            return msg.message_id, out_path

        msg_id, saved_path = self._run_coro(_op(), session)
        card = LiveCard(
            chat_id=session.chat_id,
            message_id=msg_id,
            filename=filename,
            runtime=self,
            last_image_path=saved_path,
        )
        session.last_card = card
        return card

    def input_sync(
        self,
        prompt: str = "",
        b: Iterable[str] | None = None,
        columns: int | None = None,
        row_width: int | None = None,
        timeout: float | None = None,
        new: bool = True,
    ) -> str:
        session = self.get_session()
        if session.stop_requested:
            raise ScriptStopped()

        buttons = list(b) if b is not None else []
        cols = row_width or columns or session.button_columns or 1
        cols = max(1, int(cols))

        markup: InlineKeyboardMarkup | None = None
        if buttons:
            rows: list[list[InlineKeyboardButton]] = []
            for i in range(0, len(buttons), cols):
                chunk = buttons[i : i + cols]
                rows.append([InlineKeyboardButton(text=str(label), callback_data=str(label)) for label in chunk])
            markup = InlineKeyboardMarkup(rows)

        async def _setup() -> asyncio.Future:
            fut: asyncio.Future = session.loop.create_future()
            session.pending_future = fut
            if not new and session.last_message_id is not None:
                try:
                    await session.bot.edit_message_text(
                        chat_id=session.chat_id,
                        message_id=session.last_message_id,
                        text=prompt or "Очікую відповідь:",
                        reply_markup=markup,
                    )
                    session.pending_button_msg_id = session.last_message_id if markup else None
                    return fut
                except Exception:
                    pass
            msg = await session.bot.send_message(
                chat_id=session.chat_id,
                text=prompt or "Очікую відповідь:",
                reply_markup=markup,
            )
            session.last_message_id = msg.message_id
            session.pending_button_msg_id = msg.message_id if markup else None
            return fut

        fut = self._run_coro(_setup(), session)
        done_event = threading.Event()
        holder: dict[str, Any] = {}

        def _on_done(completed_fut: asyncio.Future) -> None:
            if completed_fut.cancelled():
                holder["exc"] = TimeoutError("Input cancelled")
            elif completed_fut.exception() is not None:
                holder["exc"] = completed_fut.exception()
            else:
                holder["value"] = completed_fut.result()
            done_event.set()

        session.loop.call_soon_threadsafe(fut.add_done_callback, _on_done)
        try:
            if not done_event.wait(timeout=timeout):
                raise TimeoutError("Input timed out")
            if "exc" in holder:
                raise holder["exc"]
            result = holder.get("value", "")
        except TimeoutError as exc:
            async def _clear_on_timeout() -> None:
                if session.pending_future is fut:
                    session.pending_future = None
                if session.clear_buttons_on_click and session.pending_button_msg_id is not None:
                    try:
                        await session.bot.edit_message_reply_markup(
                            chat_id=session.chat_id,
                            message_id=session.pending_button_msg_id,
                            reply_markup=None,
                        )
                    except Exception:
                        pass
                    session.pending_button_msg_id = None

            self._run_coro(_clear_on_timeout(), session)
            raise TimeoutError("Input timed out") from exc

        async def _cleanup() -> None:
            if session.pending_future is fut:
                session.pending_future = None
            if session.clear_buttons_on_click and session.pending_button_msg_id is not None:
                try:
                    await session.bot.edit_message_reply_markup(
                        chat_id=session.chat_id,
                        message_id=session.pending_button_msg_id,
                        reply_markup=None,
                    )
                except Exception:
                    pass
                session.pending_button_msg_id = None

        self._run_coro(_cleanup(), session)
        return str(result)

    def build_globals(self, session: UserSession) -> dict[str, Any]:
        def _print(
            *args: Any,
            sep: str = " ",
            end: str = "\n",
            parse_mode: str | None = None,
            new: bool = True,
        ) -> LiveMessage:
            text = sep.join(str(a) for a in args)
            if end and end != "\n":
                text += end
            return self.send_text_sync(text=text, parse_mode=parse_mode, new=new)

        def _input(
            prompt: str = "",
            b: Iterable[str] | None = None,
            columns: int | None = None,
            row_width: int | None = None,
            timeout: float | None = None,
            new: bool = True,
        ) -> str:
            return self.input_sync(
                prompt=prompt,
                b=b,
                columns=columns,
                row_width=row_width,
                timeout=timeout,
                new=new,
            )

        def _edit_message(
            target: int | LiveMessage,
            text: str,
            parse_mode: str | None = None,
            reply_markup: InlineKeyboardMarkup | None = None,
        ) -> LiveMessage:
            sess = self.get_session()
            if isinstance(target, LiveMessage):
                chat_id = target.chat_id
                msg_id = target.message_id
            else:
                chat_id = sess.chat_id
                msg_id = int(target)
            self.edit_message_sync(
                chat_id=chat_id,
                message_id=msg_id,
                text=text,
                parse_mode=parse_mode,
                reply_markup=reply_markup,
            )
            return LiveMessage(chat_id=chat_id, message_id=msg_id, runtime=self)

        def _ui_card(
            title: str = "",
            items: dict[str, Any] | list[Any] | None = None,
            row_items: dict[str, Any] | list[Any] | None = None,
            bars: dict[str, Any] | None = None,
            notes: str | list[str] | None = None,
            align: str = "left",
            bg_color: str = "#000000",
            fg_color: str = "#FFFFFF",
            title_color: str | None = None,
            border_color: str = "#666666",
            bar_bg_color: str = "#222222",
            width: int = 640,
            min_height: int = 200,
            caption: str | None = None,
            new: bool = True,
            filename: str = "card.png",
        ) -> LiveCard:
            return self.send_card_sync(
                title=title,
                items=items,
                row_items=row_items,
                bars=bars,
                notes=notes,
                align=align,
                bg_color=bg_color,
                fg_color=fg_color,
                title_color=title_color,
                border_color=border_color,
                bar_bg_color=bar_bg_color,
                width=width,
                min_height=min_height,
                caption=caption,
                new=new,
                filename=filename,
            )

        def _render_card(
            output_path: str | Path,
            title: str = "",
            items: dict[str, Any] | list[Any] | None = None,
            row_items: dict[str, Any] | list[Any] | None = None,
            bars: dict[str, Any] | None = None,
            notes: str | list[str] | None = None,
            align: str = "left",
            bg_color: str = "#000000",
            fg_color: str = "#FFFFFF",
            title_color: str | None = None,
            border_color: str = "#666666",
            bar_bg_color: str = "#222222",
            width: int = 640,
            min_height: int = 200,
        ) -> Path:
            return render_card(
                output_path=output_path,
                title=title,
                items=items,
                row_items=row_items,
                bars=bars,
                notes=notes,
                align=align,
                bg_color=bg_color,
                fg_color=fg_color,
                title_color=title_color,
                border_color=border_color,
                bar_bg_color=bar_bg_color,
                width=width,
                min_height=min_height,
            )

        def _resolve_save_path(filename: str | Path, for_write: bool = False) -> Path:
            return self.paths.resolve_save_path(filename, for_write=for_write)

        def _save_state(filename: str | Path, data: Any) -> Path:
            target = self.paths.resolve_save_path(filename, for_write=True)
            if isinstance(data, (dict, list)):
                target.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
            else:
                target.write_text(str(data), encoding="utf-8")
            return target

        def _load_state(filename: str | Path, default: Any = None, as_json: bool | None = None) -> Any:
            target = self.paths.resolve_save_path(filename, for_write=False)
            if not target.exists():
                return default
            raw = target.read_text(encoding="utf-8")
            use_json = _detect_json_mode(target, as_json)
            if use_json:
                try:
                    return json.loads(raw)
                except json.JSONDecodeError:
                    return self._recover_corrupt_json(target, raw, default)
            return raw

        def _create_file(
            path: str | Path,
            content: Any = "",
            overwrite: bool = True,
        ) -> Path:
            target = self.paths.resolve_content_path(path, for_write=True)
            if target.exists() and not overwrite:
                raise FileExistsError(f"File already exists: {target}")
            if isinstance(content, (bytes, bytearray)):
                target.write_bytes(bytes(content))
            elif isinstance(content, (dict, list)):
                target.write_text(json.dumps(content, ensure_ascii=False, indent=2), encoding="utf-8")
            else:
                target.write_text(str(content), encoding="utf-8")
            return target

        def _write_file(path: str | Path, content: Any = "") -> Path:
            return _create_file(path, content=content, overwrite=True)

        def _append_file(path: str | Path, content: Any = "") -> Path:
            target = self.paths.resolve_content_path(path, for_write=True)
            if isinstance(content, (bytes, bytearray)):
                with open(target, "ab") as fh:
                    fh.write(bytes(content))
            else:
                with open(target, "a", encoding="utf-8") as fh:
                    fh.write(str(content))
            return target

        def _read_file(
            path: str | Path,
            default: Any = None,
            as_json: bool | None = None,
        ) -> Any:
            target = self.paths.resolve_content_path(path, for_write=False)
            if not target.exists():
                return default
            use_json = _detect_json_mode(target, as_json)
            if use_json:
                raw = target.read_text(encoding="utf-8")
                try:
                    return json.loads(raw)
                except json.JSONDecodeError:
                    return self._recover_corrupt_json(target, raw, default)
            return target.read_text(encoding="utf-8")

        def _edit_file(
            path: str | Path,
            replace: tuple[str, str] | None = None,
            new_content: Any | None = None,
            updates: dict[str, Any] | None = None,
        ) -> Path:
            target = self.paths.resolve_content_path(path, for_write=False)
            if not target.exists():
                raise FileNotFoundError(f"File not found: {target}")

            if updates is not None and _detect_json_mode(target, True):
                data = _read_file(target, default={}, as_json=True)
                if not isinstance(data, dict):
                    data = {}
                data.update(updates)
                return _write_file(target, data)

            if new_content is not None:
                return _write_file(target, new_content)

            if replace is not None:
                old_str, new_str = replace
                text = target.read_text(encoding="utf-8")
                updated = text.replace(old_str, new_str)
                return _write_file(target, updated)

            return target

        def _file_exists(path: str | Path) -> bool:
            target = self.paths.resolve_content_path(path, for_write=False)
            return target.exists()

        def _list_files(folder: str | Path = "content/documents") -> list[str]:
            return self.paths.list_files(folder)

        def _send_photo(file_path: str | Path, caption: str | None = None) -> int:
            return self.send_photo_sync(file_path, caption=caption)

        def _send_document(file_path: str | Path, caption: str | None = None) -> int:
            return self.send_document_sync(file_path, caption=caption)

        def _send_audio(file_path: str | Path, caption: str | None = None) -> int:
            return self.send_audio_sync(file_path, caption=caption)

        def _continue_script(next_script: str | Path) -> Any:
            sess = self.get_session()
            resolved_next = self._resolve_script_path(next_script)
            if not resolved_next.exists():
                raise FileNotFoundError(f"Script not found: {resolved_next}")
            return self._execute_script_file(resolved_next, sess)

        env: dict[str, Any] = {
            "__name__": "__main__",
            "__file__": str(session.script_file),
            "print": _print,
            "input": _input,
            "edit_message": _edit_message,
            "ui_card": _ui_card,
            "render_card": _render_card,
            "LiveMessage": LiveMessage,
            "LiveCard": LiveCard,
            "resolve_save_path": _resolve_save_path,
            "save_state": _save_state,
            "load_state": _load_state,
            "create_file": _create_file,
            "write_file": _write_file,
            "append_file": _append_file,
            "read_file": _read_file,
            "edit_file": _edit_file,
            "file_exists": _file_exists,
            "list_files": _list_files,
            "send_photo": _send_photo,
            "send_document": _send_document,
            "send_audio": _send_audio,
            "continue_script": _continue_script,
            "self_heal": self.self_heal_workspace,
        }
        return env

    def _execute_script_file(self, script_path: Path, session: UserSession) -> dict[str, Any]:
        prev_script = session.script_file
        session.script_file = script_path
        code_text = script_path.read_text(encoding="utf-8")
        compiled = compile(code_text, str(script_path), "exec")
        try:
            exec(compiled, session.script_globals)
        finally:
            session.script_file = prev_script
        return session.script_globals

    def _run_session_thread(self, session: UserSession) -> None:
        self.set_current_session(session)
        session.script_globals = self.build_globals(session)
        try:
            self._execute_script_file(self.script_file, session)
        except ScriptStopped:
            pass
        except Exception as exc:
            try:
                self.send_text_sync(f"Помилка сценарію: {exc}", new=True)
            except Exception:
                pass
        finally:
            self.set_current_session(None)

    async def start_session(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        chat = update.effective_chat
        user = update.effective_user
        if chat is None or user is None:
            return

        old = self.sessions.get(chat.id)
        if old is not None:
            old.stop_requested = True
            old.resolve_response("")

        loop = asyncio.get_running_loop()
        session = UserSession(
            chat_id=chat.id,
            user_id=user.id,
            loop=loop,
            bot=context.bot,
            paths=self.paths,
            script_file=self.script_file,
            button_columns=self.button_columns,
            clear_buttons_on_click=self.clear_buttons_on_click,
        )
        self.sessions[chat.id] = session
        worker = threading.Thread(target=self._run_session_thread, args=(session,), daemon=True)
        worker.start()

    async def stop_session(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        chat = update.effective_chat
        if chat is None:
            return
        session = self.sessions.get(chat.id)
        if session is not None:
            session.stop_requested = True
            session.resolve_response("")

    async def _on_callback(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        query = update.callback_query
        if query is None or query.message is None:
            return
        await query.answer()
        chat_id = query.message.chat_id
        session = self.sessions.get(chat_id)
        if session is not None:
            session.resolve_response(query.data or "")

    async def _on_text(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        msg = update.effective_message
        chat = update.effective_chat
        if msg is None or chat is None or not msg.text:
            return
        session = self.sessions.get(chat.id)
        if session is not None:
            session.resolve_response(msg.text)

    def run(self) -> None:
        app = Application.builder().token(self.token).build()
        app.add_handler(CommandHandler("start", self.start_session))
        app.add_handler(CommandHandler("stop", self.stop_session))
        app.add_handler(CallbackQueryHandler(self._on_callback))
        app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, self._on_text))
        app.run_polling()


class Bot(BotRuntime):
    pass
