from easytgbot_lib import Bot

bot = Bot(
    token="",
    script_file="script2.py",
    button_columns=1,
    clear_buttons_on_click=True,
)
bot.run()
