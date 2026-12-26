from pathlib import Path
from easytgbot_lib import Bot

BASE_DIR = Path(__file__).resolve().parent

bot = Bot(
    token="",
    script_file=str(BASE_DIR / "script.py"),
)
bot.run()