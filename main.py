#!/usr/bin/env python3
import logging
import os
import tempfile
import time
from pathlib import Path

import cloudinary
import cloudinary.uploader
import requests
import telebot
from dotenv import load_dotenv

load_dotenv()

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
log = logging.getLogger("telegram-instagram-publisher")

BOT_TOKEN = os.environ.get("BOT_TOKEN", "").strip()
IG_ACCESS_TOKEN = os.environ.get("IG_ACCESS_TOKEN", "").strip()
IG_USER_ID = os.environ.get("IG_USER_ID", "").strip()
GRAPH_VERSION = os.environ.get("GRAPH_VERSION", "v22.0").strip()
PUBLISH_TIMEOUT = int(os.environ.get("PUBLISH_TIMEOUT", "900"))

if not BOT_TOKEN:
    raise RuntimeError("BOT_TOKEN is required")
if not IG_ACCESS_TOKEN or not IG_USER_ID:
    raise RuntimeError("IG_ACCESS_TOKEN and IG_USER_ID are required")
if not os.environ.get("CLOUDINARY_URL"):
    raise RuntimeError("CLOUDINARY_URL is required to host media for Instagram")

cloudinary.config(secure=True)
bot = telebot.TeleBot(BOT_TOKEN, threaded=True, num_threads=4)


def graph_post(path: str, payload: dict) -> dict:
    response = requests.post(
        f"https://graph.facebook.com/{GRAPH_VERSION}/{path}",
        data={**payload, "access_token": IG_ACCESS_TOKEN},
        timeout=60,
    )
    data = response.json()
    if not response.ok or "error" in data:
        raise RuntimeError(data.get("error", {}).get("message", response.text))
    return data


def graph_get(path: str, params: dict) -> dict:
    response = requests.get(
        f"https://graph.facebook.com/{GRAPH_VERSION}/{path}",
        params={**params, "access_token": IG_ACCESS_TOKEN},
        timeout=60,
    )
    data = response.json()
    if not response.ok or "error" in data:
        raise RuntimeError(data.get("error", {}).get("message", response.text))
    return data


def upload_to_cloudinary(file_path: str, resource_type: str) -> str:
    result = cloudinary.uploader.upload(
        file_path,
        resource_type=resource_type,
        folder="telegram-instagram-publisher",
        overwrite=False,
    )
    return result["secure_url"]


def wait_for_video(container_id: str) -> None:
    deadline = time.monotonic() + PUBLISH_TIMEOUT
    while time.monotonic() < deadline:
        status = graph_get(container_id, {"fields": "status_code,status"})
        code = status.get("status_code")
        if code == "FINISHED":
            return
        if code in {"ERROR", "EXPIRED"}:
            raise RuntimeError(status.get("status") or f"Instagram container status: {code}")
        time.sleep(10)
    raise TimeoutError("Instagram video processing timed out")


def publish_photo(image_url: str, caption: str) -> str:
    container = graph_post(
        IG_USER_ID + "/media",
        {"image_url": image_url, "caption": caption[:2200]},
    )
    published = graph_post(
        IG_USER_ID + "/media_publish",
        {"creation_id": container["id"]},
    )
    return published["id"]


def publish_reel(video_url: str, caption: str) -> str:
    container = graph_post(
        IG_USER_ID + "/media",
        {
            "media_type": "REELS",
            "video_url": video_url,
            "caption": caption[:2200],
            "share_to_feed": "true",
        },
    )
    wait_for_video(container["id"])
    published = graph_post(
        IG_USER_ID + "/media_publish",
        {"creation_id": container["id"]},
    )
    return published["id"]


def download_telegram_file(file_id: str, suffix: str) -> str:
    info = bot.get_file(file_id)
    destination = Path(tempfile.mkstemp(prefix="tg_ig_", suffix=suffix)[1])
    with requests.get(
        f"https://api.telegram.org/file/bot{BOT_TOKEN}/{info.file_path}",
        stream=True,
        timeout=120,
    ) as response:
        response.raise_for_status()
        with destination.open("wb") as output:
            for chunk in response.iter_content(1024 * 1024):
                if chunk:
                    output.write(chunk)
    return str(destination)


def caption_for(message) -> str:
    return (message.caption or "").strip()


def handle_publish(message, file_id: str, suffix: str, resource_type: str, is_reel: bool) -> None:
    status = bot.reply_to(message, "Uploading media and publishing to Instagram...")
    path = None
    try:
        path = download_telegram_file(file_id, suffix)
        public_url = upload_to_cloudinary(path, resource_type)
        media_id = publish_reel(public_url, caption_for(message)) if is_reel else publish_photo(public_url, caption_for(message))
        bot.edit_message_text(
            f"Published successfully. Instagram media ID: {media_id}",
            message.chat.id,
            status.message_id,
        )
    except Exception as exc:
        log.exception("Publish failed")
        bot.edit_message_text(f"Publish failed: {exc}", message.chat.id, status.message_id)
    finally:
        if path:
            try:
                os.remove(path)
            except OSError:
                pass


@bot.message_handler(commands=["start", "help"])
def help_message(message):
    bot.reply_to(
        message,
        "Send a photo to publish it as an Instagram post.\n"
        "Send a video to publish it as a Reel.\n"
        "Use the Telegram caption as the Instagram caption.",
    )


@bot.message_handler(content_types=["photo"])
def photo_message(message):
    handle_publish(message, message.photo[-1].file_id, ".jpg", "image", False)


@bot.message_handler(content_types=["video"])
def video_message(message):
    handle_publish(message, message.video.file_id, ".mp4", "video", True)


@bot.message_handler(content_types=["document"])
def document_message(message):
    document = message.document
    mime = document.mime_type or ""
    if mime.startswith("video/"):
        handle_publish(message, document.file_id, ".mp4", "video", True)
    elif mime.startswith("image/"):
        handle_publish(message, document.file_id, ".jpg", "image", False)
    else:
        bot.reply_to(message, "Send an image or video file.")


if __name__ == "__main__":
    log.info("Telegram to Instagram publisher started")
    bot.infinity_polling(skip_pending=True, timeout=60, long_polling_timeout=60)
