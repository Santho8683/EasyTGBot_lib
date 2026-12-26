from easytgbot_lib import Bot

TOKEN = ""
SCRIPT_FILE = "script.py"


def main() -> None:
    bot = Bot(
        token=TOKEN,
        script_file=SCRIPT_FILE,
    )
    bot.run()


if __name__ == "__main__":
    main()
