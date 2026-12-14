"""Точка входа для Docker и облачных площадок.

Учебный server.py слушает только 127.0.0.1, а Docker публикует порт через
сетевой интерфейс контейнера. Этот wrapper подменяет только адрес привязки
на 0.0.0.0; проверки Host/Origin и адрес http://127.0.0.1:8775 остаются
прежними, потому что наружу порт опубликован только на 127.0.0.1.

В облаке включается PORTAL_PUBLIC=1: запросы разрешаются только с того же
хоста (Origin должен совпадать с Host/X-Forwarded-Host), а база при первом
запуске создаётся из PORTAL_INIT_PASSWORD без интерактивного ввода.
"""
import json
import os
import sys
from pathlib import Path
from urllib.parse import urlsplit

import server

PUBLIC_MODES = {"1", "true", "yes", "on"}


class DockerPortalServer(server.PortalServer):
    def __init__(self, address, db, web):
        _, port = address
        super().__init__(("0.0.0.0", port), db, web)
        self.public_mode = os.environ.get("PORTAL_PUBLIC", "").strip().lower() in PUBLIC_MODES


class PublicHandler(server.Handler):
    """Режим публичного HTTPS-домена (App Platform, обратный прокси)."""

    def check_host(self):
        if getattr(self.server, "public_mode", False):
            return
        super().check_host()

    def json_body(self):
        if not getattr(self.server, "public_mode", False):
            return super().json_body()
        origin = self.headers.get("Origin", "")
        hosts = {
            value.lower()
            for value in (
                self.headers.get("Host", ""),
                self.headers.get("X-Forwarded-Host", ""),
            )
            if value
        }
        parsed = urlsplit(origin)
        if not hosts or parsed.scheme not in ("http", "https") or parsed.netloc.lower() not in hosts:
            raise server.ApiError(403, "Запрос разрешён только со страницы этого портала.")
        if self.headers.get("Content-Type", "").split(";")[0].strip() != "application/json":
            raise server.ApiError(415, "Нужен запрос в формате JSON.")
        try:
            size = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            raise server.ApiError(400, "Не удалось прочитать длину запроса.")
        if not 0 < size <= 16384:
            if 16384 < size <= 65536:
                self.rfile.read(size)
            raise server.ApiError(413, "Запрос пустой или слишком большой.")
        try:
            data = json.loads(self.rfile.read(size))
        except (ValueError, UnicodeError):
            raise server.ApiError(400, "Не удалось прочитать JSON.")
        if not isinstance(data, dict):
            raise server.ApiError(400, "Нужен JSON-объект.")
        return data

    def new_session(self, con, row):
        cookie = super().new_session(con, row)
        proto = self.headers.get("X-Forwarded-Proto", "").split(",")[0].strip().lower()
        origin = self.headers.get("Origin", "")
        if getattr(self.server, "public_mode", False) and (
            proto == "https" or origin.startswith("https://")
        ):
            cookie += "; Secure"
        return cookie


def prepare_database(db):
    """Создаёт базу в облаке из PORTAL_INIT_PASSWORD или просит интерактивный ввод."""
    password = os.environ.pop("PORTAL_INIT_PASSWORD", "")
    if db.exists():
        return
    if password:
        try:
            server.initialize(db, password)
        except ValueError as error:
            print(str(error))
            raise SystemExit(1)
        finally:
            del password
        return
    if not sys.stdin.isatty():
        print("База данных ещё не создана. Один раз выполните в терминале:")
        print("  docker compose run --rm -it portal")
        print("Или задайте переменную PORTAL_INIT_PASSWORD (от 10 символов) для облака.")
        print("Введите учебный пароль дважды, дождитесь запуска сервера и нажмите Ctrl+C.")
        print("Затем запустите: docker compose up -d")
        raise SystemExit(1)


def main():
    db = Path(__file__).resolve().parent / "runtime" / "portal.sqlite3"
    prepare_database(db)
    if os.environ.get("PORTAL_PUBLIC", "").strip().lower() in PUBLIC_MODES:
        server.Handler = PublicHandler
    server.PortalServer = DockerPortalServer
    server.main()


if __name__ == "__main__":
    main()
