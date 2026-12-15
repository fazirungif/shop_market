def main() -> None:
    try:
        from app.interface import run
    except ImportError as error:
        print("Не удалось запустить интерфейс.")
        print("Установите зависимости командой: pip install -r requirements.txt")
        print("Нужен Python 3.10 или новее с библиотекой Tkinter.")
        print("В установщике с сайта python.org Tkinter уже включён.")
        print(error)
        raise SystemExit(1) from error
    run()


if __name__ == "__main__":
    main()