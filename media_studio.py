import os
import time
import base64
import requests
import sanity_guard as sg
from api_telemetry import log_llm_call

SLASH = chr(47)
TG_API = "https:" + SLASH + SLASH + "api.telegram.org" + SLASH + "bot"
TG_FILE = "https:" + SLASH + SLASH + "api.telegram.org" + SLASH + "file" + SLASH + "bot"
PROXY_V1 = "https:" + SLASH + SLASH + "api.proxyapi.ru" + SLASH + "openai" + SLASH + "v1"
SOCKS = {"http": "socks5h:" + SLASH + SLASH + "127.0.0.1:10808", "https": "socks5h:" + SLASH + SLASH + "127.0.0.1:10808"}


def download_tg_file(file_id):
    token, _, _ = sg.load_keys()
    r = requests.get(f"{TG_API}{token}/getFile", params={"file_id": file_id}, proxies=SOCKS, timeout=(15, 35)).json()
    file_path = (r.get("result") or {}).get("file_path")
    if not file_path:
        return None, ""
    raw = requests.get(f"{TG_FILE}{token}/{file_path}", proxies=SOCKS, timeout=(15, 45))
    return (raw.content if raw.status_code == 200 else None), file_path


def analyze_photo(file_id, caption=""):
    t0 = time.time()
    try:
        img_bytes, fpath = download_tg_file(file_id)
        if not img_bytes:
            return "⚠️ Не удалось скачать фото с серверов Telegram (проверь SOCKS5 прокси)."
        _, _, api_key = sg.load_keys()
        b64 = base64.b64encode(img_bytes).decode("utf-8")
        ext = "png" if fpath.lower().endswith(".png") else "jpeg"
        prompt = caption.strip() if caption.strip() else ("1) Если это биржевой график/стакан — назови тикер, таймфрейм, структуру тренда, ключевые уровни, аномалии объёма и сценарий движения. ""2) Если это документ, чек, таблица или код — дословно извлеки весь текст (OCR) и сделай краткое резюме. ""3) Если это фото человека, кадр из фильма, предмет или техника — точно опознай (имя, персонаж, фильм, модель) и объясни контекст.")
        mdl = "google/gemini-3-flash-preview"
        payload = {
            "model": mdl,
            "messages": [{"role": "user", "content": [
                {"type": "text", "text": prompt},
                {"type": "image_url", "image_url": {"url": f"data:image/{ext};base64,{b64}", "detail": "high"}}
            ]}],
            "max_tokens": 1200
        }
        res = requests.post("".join(["https://", "api", ".", "proxyapi", ".", "ru", "/v1/chat/completions"]), headers={"Authorization": f"Bearer {api_key}"}, json=payload, timeout=(10, 35))
        lat = time.time() - t0
        if res.status_code != 200:
            log_llm_call(mdl, prompt, "", lat, ok=False)
            return f"⚠️ Ошибка Vision API ({res.status_code}): {res.text[:200]}"
        data = res.json()
        ans_txt = data["choices"][0]["message"]["content"].strip()
        log_llm_call(mdl, prompt, ans_txt, lat, ok=bool(ans_txt))
        return ans_txt

    except Exception as e:
        return f"⚠️ Сбой распознавания фото: {str(e)[:200]}"

def transcribe_voice(file_id):
    try:
        audio_bytes, fpath = download_tg_file(file_id)
        if not audio_bytes:
            return ""
        _, _, api_key = sg.load_keys()
        fname = os.path.basename(fpath) or "voice.ogg"
        for mdl in ("gpt-4o-mini-transcribe", "whisper-1"):
            try:
                files = {"file": (fname, audio_bytes, "audio/ogg")}
                r = requests.post(f"{PROXY_V1}/audio/transcriptions", headers={"Authorization": f"Bearer {api_key}"}, data={"model": mdl}, files=files, timeout=(10, 30))
                if r.status_code == 200:
                    return r.json().get("text", "").strip()
            except Exception:
                continue
    except Exception:
        pass
    return ""


def generate_and_send_image(chat_id, prompt_text):
    token, _, api_key = sg.load_keys()
    img_bytes = None
    used_model = ""
    for mdl in ("gpt-image-2.6-flare", "gpt-image-2"):
        try:
            r = requests.post(
                f"{PROXY_V1}/images/generations",
                headers={"Authorization": f"Bearer {api_key}"},
                json={"model": mdl, "prompt": prompt_text, "n": 1, "size": "1024x1024"},
                timeout=(10, 65),
            )
            if r.status_code == 200:
                item = r.json()["data"][0]
                if item.get("b64_json"):
                    img_bytes = base64.b64decode(item["b64_json"])
                elif item.get("url"):
                    img_bytes = requests.get(item["url"], timeout=30).content
                used_model = mdl
                break
        except Exception:
            continue
    if not img_bytes:
        return False, "⚠️ Не удалось сгенерировать изображение через ProxyAPI."
    files = {"photo": ("render.png", img_bytes, "image/png")}
    data = {"chat_id": chat_id, "caption": f"🎨 {prompt_text[:180]} ({used_model})"}
    tg_res = requests.post(f"{TG_API}{token}/sendPhoto", data=data, files=files, proxies=SOCKS, timeout=30)
    return (tg_res.status_code == 200), used_model
