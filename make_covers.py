import os
import base64
import requests
import sanity_guard as sg

os.makedirs("covers", exist_ok=True)
_, _, api_key = sg.load_keys()
URL_IMG = "".join(["https://", "api.proxyapi.ru", "/v1/images/generations"])
HEADERS = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}


def draw_art(filename, prompt):
    out_path = os.path.join("covers", filename)
    print(f"🎨 Генерация 3D-обложки {filename} (подождите ~15 сек)...")
    for model in ("gpt-image-1.5", "gpt-image-2.6-flare"):
        try:
            payload = {"model": model, "prompt": prompt, "size": "1536x1024", "quality": "medium"}
            r = requests.post(URL_IMG, headers=HEADERS, json=payload, timeout=90)
            if r.status_code == 200:
                first = next(iter(r.json().get("data", [])), {})
                b64 = first.get("b64_json")
                if b64:
                    with open(out_path, "wb") as f:
                        f.write(base64.b64decode(b64))
                    print(f"✅ Готово ({model}): {out_path}")
                    return
            print(f"   [{model} HTTP {r.status_code}]: {r.text[:140]}")
        except Exception as e:
            print(f"   [{model} ERR]: {e}")


if __name__ == "__main__":
    draw_art("art_header_pc.png", "Cinema-grade 3D abstract technology banner for an AI and Python automation studio, smooth flowing glassmorphism ribbons in deep midnight blue, glowing sapphire and emerald light waves, luxury minimalist tech aesthetic, dark empty space on the left for profile photo, no text, 8k octane render")
    draw_art("art_cover_wb.png", "Premium 3D product render of e-commerce analytics and price monitoring, sleek frosted glass cards with rising emerald and purple neon growth bars on a rich dark obsidian background, Apple keynote presentation style, no text, 8k")
    draw_art("art_cover_bot.png", "Luxury 3D illustration of an intelligent AI Telegram assistant, glowing translucent crystal paper plane surrounded by smooth orbiting golden and cyan light spheres, soft studio rim lighting on deep navy background, minimalist modern fintech design, no text, 8k")
