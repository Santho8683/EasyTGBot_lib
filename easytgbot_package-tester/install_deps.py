import subprocess
import sys

PACKAGES = [
    "pyTelegramBotAPI",
    "Pillow",
]


def main() -> None:
    cmd = [sys.executable, "-m", "pip", "install", "--upgrade", *PACKAGES]
    print("Запускаю:", " ".join(cmd))
    result = subprocess.run(cmd)
    if result.returncode == 0:
        print("Готово! Усі залежності встановлено.")
    else:
        print(f"Помилка встановлення (код виходу: {result.returncode}).")
        sys.exit(result.returncode)


if __name__ == "__main__":
    main()
    