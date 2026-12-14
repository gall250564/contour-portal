"""Точка входа для Docker.

Учебный server.py слушает только 127.0.0.1, а Docker публикует порт через
сетевой интерфейс контейнера. Этот wrapper подменяет только адрес привязки
на 0.0.0.0; проверки Host/Origin и адрес http://127.0.0.1:8775 остаются
прежними, потому что наружу порт опубликован только на 127.0.0.1.
"""
import sys
from pathlib import Path

import server


class DockerPortalServer(server.PortalServer):
    def __init__(self, address, db, web):
        _, port = address
        super().__init__(("0.0.0.0", port), db, web)


def main():
    db = Path(__file__).resolve().parent / "runtime" / "portal.sqlite3"
    if not db.exists() and not sys.stdin.isatty():
        print("База данных ещё не создана. Один раз выполните в терминале:")
        print("  docker compose run --rm -it portal")
        print("Введите учебный пароль дважды, дождитесь запуска сервера и нажмите Ctrl+C.")
        print("Затем запустите: docker compose up -d")
        raise SystemExit(1)
    server.PortalServer = DockerPortalServer
    server.main()


if __name__ == "__main__":
    main()
