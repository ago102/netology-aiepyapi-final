"""Резервное копирование изображения CATAAS на Яндекс Диск."""

import json
import logging
from getpass import getpass
from pathlib import Path
from time import sleep
from urllib.parse import quote, urlsplit

import requests


class YandexDisk:
    """Клиент REST API Яндекс Диска."""

    base_url = "https://cloud-api.yandex.net/v1/disk"

    def __init__(self, token):
        self.headers = {"Authorization": f"OAuth {token}"}

    def request(self, method, endpoint, **params):
        return requests.request(
            method,
            f"{self.base_url}/{endpoint}",
            headers=self.headers,
            params=params,
            timeout=15,
        )

    def create_folder(self, path):
        response = self.request("PUT", "resources", path=path)
        if response.status_code == 409:
            response = self.request(
                "GET", "resources", path=path, fields="type"
            )
            response.raise_for_status()
            if response.json()["type"] != "dir":
                raise ValueError(f"Путь уже занят файлом: {path}")
        else:
            response.raise_for_status()

    def upload_from_url(self, source_url, path):
        response = self.request(
            "POST", "resources/upload", url=source_url, path=path
        )
        response.raise_for_status()
        operation = urlsplit(response.json()["href"]).path
        prefix = "/v1/disk/operations/"
        if not operation.startswith(prefix):
            raise ValueError("Яндекс Диск вернул неизвестный путь операции.")
        endpoint = operation.removeprefix("/v1/disk/")

        for _ in range(30):
            response = self.request("GET", endpoint)
            response.raise_for_status()
            status = response.json()["status"]
            if status == "success":
                return
            if status != "in-progress":
                raise ValueError(f"Загрузка завершилась со статусом {status}.")
            sleep(1)
        raise TimeoutError("Яндекс Диск не подтвердил загрузку.")

    def file_size(self, path):
        response = self.request("GET", "resources", path=path, fields="size")
        response.raise_for_status()
        return response.json()["size"]


def backup_cat(disk, group, caption, report_path):
    """Загружает изображение и сохраняет метаданные подтверждённой копии."""
    for value in (group, caption):
        if not value or value in {".", ".."} or any(
            char in value for char in '/\\\0'
        ):
            raise ValueError("Недопустимое название группы или надпись.")

    folder = f"disk:/{group}"
    filename = f"{caption}.jpg"
    path = f"{folder}/{filename}"
    source = f"https://cataas.com/cat/says/{quote(caption, safe='')}"

    logging.info("Подготавливаю папку %s", group)
    disk.create_folder(folder)
    logging.info("Отправляю изображение на Яндекс Диск")
    disk.upload_from_url(source, path)
    size = disk.file_size(path)
    report = [{"file_name": filename, "size": size}]
    report_path.write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    logging.info(
        "Загружено %s (%d байт), отчёт: %s", filename, size, report_path
    )


def main():
    logging.basicConfig(
        level=logging.INFO, format="%(levelname)s: %(message)s"
    )
    try:
        group = input("Название группы Нетологии: ").strip()
        caption = input("Текст на картинке: ").strip()
        token = getpass("OAuth-токен Яндекс Диска: ").strip()
        if not token:
            raise ValueError("Нужен OAuth-токен Яндекс Диска.")
        backup_cat(YandexDisk(token), group, caption, Path("result.json"))
    except requests.HTTPError as error:
        logging.error("Ответ сервера: HTTP %s.", error.response.status_code)
        return 1
    except (requests.RequestException, OSError, ValueError, KeyError) as error:
        logging.error("Резервное копирование не завершено: %s", error)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
