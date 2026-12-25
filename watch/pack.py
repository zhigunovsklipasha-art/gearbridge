#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Сборка .wgt для приложения «Мост» (Gear S3, Tizen 4.0).

Что делает:
  1. Генерирует icons/icon.png (чистый PNG-энкодер на zlib+struct, без PIL),
     если иконки ещё нет (или если передан флаг --icon).
  2. Пытается собрать пакет через CLI Tizen Studio (`tizen package`), если
     команда `tizen` есть в PATH.
  3. Иначе собирает .wgt вручную: ZIP-архив со структурой пакета Tizen
     (metadata + config.xml + index.html + css/ + js/ + icons/).
  4. Печатает путь к готовому .wgt и его размер.

Запуск:  python pack.py            — обычная сборка
         python pack.py --icon     — пересоздать иконку и пересобрать
"""

import os
import struct
import subprocess
import sys
import zipfile
import zlib

APP_DIR = os.path.dirname(os.path.abspath(__file__))
PKG_ID = "ru.pasha.gearbridge"
PKG_VERSION = "1.0"
APP_NAME = "Мост"
PROFILE = "wearable"
TARGET = "wearable-4.0"

BUILD_DIR = os.path.join(APP_DIR, "build")
ICON_PATH = os.path.join(APP_DIR, "icons", "icon.png")
WGT_PATH = os.path.join(BUILD_DIR, "gearbridge-%s.wgt" % PKG_VERSION)

# Файлы, которые обязаны попасть внутрь .wgt
WGT_CONTENT = [
    "config.xml",
    "index.html",
    "css/app.css",
    "js/app.js",
    "icons/icon.png",
]

# Содержимое служебного файла metadata в корне .wgt
METADATA = "\n".join([
    "Name=%s" % APP_NAME,
    "Package=%s" % PKG_ID,
    "Version=%s" % PKG_VERSION,
    "Profile=%s" % PROFILE,
    "Icon=icons/icon.png",
    "Description=Мост между умными часами и телефоном",
    "",
])


# --------------------------------------------------------------------------
# Иконка: свой PNG-энкодер (zlib + struct), без внешних библиотек
# --------------------------------------------------------------------------

def _png_chunk(tag, data):
    crc = zlib.crc32(tag + data) & 0xFFFFFFFF
    return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", crc)


def _round_rect_contains(x, y, size, radius):
    """Точка внутри скруглённого квадрата со стороной size."""
    if x < 0 or y < 0 or x > size or y > size:
        return False
    dx = 0.0
    dy = 0.0
    if x < radius:
        dx = radius - x
    elif x > size - radius:
        dx = x - (size - radius)
    if y < radius:
        dy = radius - y
    elif y > size - radius:
        dy = y - (size - radius)
    return dx * dx + dy * dy <= radius * radius


def _icon_pixel(x, y, size):
    """Цвет одного пикселя иконки: тёмный фон, синий круг, белый мост."""
    s = float(size)
    if not _round_rect_contains(x, y, s, s * 0.16):
        return (0, 0, 0, 0)

    bg = (11, 15, 20, 255)
    blue = (33, 110, 200, 255)
    white = (232, 238, 245, 255)

    cx = s / 2.0
    cy = s / 2.0
    radius = s * 0.40
    if (x - cx) ** 2 + (y - cy) ** 2 > radius * radius:
        return bg

    # настил моста
    if 0.600 * s <= y <= 0.648 * s and abs(x - cx) <= 0.300 * s:
        return white

    # две опоры
    for sign in (-1.0, 1.0):
        if abs(x - (cx + sign * 0.200 * s)) <= 0.013 * s and 0.360 * s <= y <= 0.600 * s:
            return white

    # несущий трос (дуга)
    arc_rx = 0.300 * s
    arc_ry = 0.560 * s
    arc_cy = 0.920 * s
    ex = (x - cx) / arc_rx
    ey = (y - arc_cy) / arc_ry
    d = (ex * ex + ey * ey) ** 0.5
    if abs(d - 1.0) < 0.07 and y <= 0.600 * s:
        return white

    return blue


def write_icon(path, size=192):
    """Записывает PNG-файл иконки (RGBA, 8 бит на канал)."""
    raw = bytearray()
    for y in range(size):
        raw.append(0)  # тип фильтра: None
        for x in range(size):
            r, g, b, a = _icon_pixel(x, y, size)
            raw += bytes((r, g, b, a))

    header = struct.pack(">IIBBBBB", size, size, 8, 6, 0, 0, 0)
    png = b"\x89PNG\r\n\x1a\n"
    png += _png_chunk(b"IHDR", header)
    png += _png_chunk(b"IDAT", zlib.compress(bytes(raw), 9))
    png += _png_chunk(b"IEND", b"")

    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as handle:
        handle.write(png)
    return len(png)


# --------------------------------------------------------------------------
# Сборка пакета
# --------------------------------------------------------------------------

def find_security_profile():
    """Ищет файл профиля подписи (.p12) рядом с проектом."""
    candidates = []
    for root, dirs, files in os.walk(APP_DIR):
        if "build" in dirs:
            dirs.remove("build")
        for name in files:
            if name.endswith(".p12"):
                candidates.append(os.path.join(root, name))
    return candidates[0] if candidates else None


def try_tizen_cli():
    """Пытается собрать .wgt через CLI Tizen Studio. True — пакет получен."""
    if shutil_which("tizen") is None:
        return None

    profile = find_security_profile()
    out_dir = os.path.join(BUILD_DIR, "tizen-cli")
    os.makedirs(out_dir, exist_ok=True)

    attempts = []
    if profile:
        attempts.append([
            "tizen", "package", "--type", "wgt", "--target", TARGET,
            "--sign", profile, "--output", out_dir, APP_DIR,
        ])
        attempts.append([
            "tizen", "package", "-t", "wgt", "-t", TARGET,
            "-s", profile, "-o", out_dir, APP_DIR,
        ])
    else:
        attempts.append([
            "tizen", "package", "--type", "wgt", "--target", TARGET,
            "--output", out_dir, APP_DIR,
        ])
        attempts.append([
            "tizen", "package", "-t", "wgt", "-t", TARGET,
            "-o", out_dir, APP_DIR,
        ])

    for cmd in attempts:
        try:
            proc = subprocess.run(
                cmd,
                cwd=APP_DIR,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                timeout=180,
            )
        except Exception as exc:  # noqa: BLE001 — CLI может отсутствовать или упасть
            print("  tizen CLI не отработал: %s" % exc)
            continue

        output = proc.stdout.decode("utf-8", "replace").strip()
        if output:
            print("  tizen CLI: " + output.replace("\n", "\n  "))

        for name in sorted(os.listdir(out_dir)):
            if name.lower().endswith(".wgt"):
                built = os.path.join(out_dir, name)
                with open(built, "rb") as src, open(WGT_PATH, "wb") as dst:
                    dst.write(src.read())
                return WGT_PATH
    return None


def shutil_which(name):
    """Простой поиск исполняемого файла в PATH (без shutil, чтобы не тянуть лишнее)."""
    path = os.environ.get("PATH", "")
    exts = [".EXE", ".CMD", ".BAT", ""] if os.name == "nt" else [""]
    for folder in path.split(os.pathsep):
        if not folder:
            continue
        for ext in exts:
            candidate = os.path.join(folder, name + ext)
            if os.path.isfile(candidate):
                return candidate
    return None


def build_zip():
    """Собирает .wgt вручную (структура пакета Tizen)."""
    os.makedirs(BUILD_DIR, exist_ok=True)
    if os.path.exists(WGT_PATH):
        os.remove(WGT_PATH)

    with zipfile.ZipFile(WGT_PATH, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("metadata", METADATA.encode("utf-8"))
        for rel in WGT_CONTENT:
            source = os.path.join(APP_DIR, rel.replace("/", os.sep))
            archive.write(source, rel)
    return WGT_PATH


def check_sources():
    missing = []
    for rel in WGT_CONTENT:
        source = os.path.join(APP_DIR, rel.replace("/", os.sep))
        if not os.path.isfile(source):
            missing.append(rel)
    return missing


def main():
    force_icon = "--icon" in sys.argv

    if force_icon or not os.path.isfile(ICON_PATH):
        size = write_icon(ICON_PATH)
        print("Иконка создана: %s (%d байт)" % (ICON_PATH, size))
    else:
        print("Иконка уже есть: %s" % ICON_PATH)

    missing = check_sources()
    if missing:
        print("ОШИБКА: не хватает файлов: %s" % ", ".join(missing))
        return 1

    print("Пробую CLI Tizen Studio...")
    result = try_tizen_cli()
    if result:
        print("Пакет собран через tizen CLI.")
    else:
        print("tizen CLI недоступен — собираю .wgt вручную (ZIP).")
        result = build_zip()

    size = os.path.getsize(result)
    print("")
    print("Готово.")
    print("  Файл:      %s" % result)
    print("  Размер:    %d байт (%.1f КБ)" % (size, size / 1024.0))
    print("  Установка: sdb install \"%s\"" % result)
    return 0


if __name__ == "__main__":
    sys.exit(main())
