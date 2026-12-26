import easytgbot_lib
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
bot = easytgbot_lib.Bot(
    token="",
    script_file=str(BASE_DIR / "script.py"),
)
bot.run()
