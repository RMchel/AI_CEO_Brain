import os, base64, requests, sanity_guard as sg

os.makedirs("covers", exist_ok=True)
_, _, api_key = sg.load_keys()
URL_OR = "".join(["https://", "api.proxyapi.ru", "/v1/chat/completions"])
HEADERS = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}

def draw_art(filename, prompt):
    out_path = os.path.join("covers", filename)
    print(f"🎨 Генерация 3D-обложки {filename}...")
    for model in ("google/gemini-2.5-flash-image-preview", "openai/gpt-image-1.5", "openai/gpt-image-1"):
        try:
            payload = {
                "model": model,
                "messages": [{"role": "user", "content": prompt}],
                "modalities": ["image", "text"]
            }
            r = requests.post(URL_OR, headers=HEADERS, json=payload, timeout=90)
            if r.status_code == 200:
                first = next(iter(r.json().get("choices", [])), {})
                msg = first.get("message") or {}
                imgs = msg.get("images") or []
                first_img = next(iter(imgs), {})
                url_data = (first_img.get("image_url") or {}).get("url") or ""
                if url_data.startswith("data:image"):
                    b64 = url_data.split(",", 1).pop()
                    with open(out_path, "wb") as f:
                        f.write(base64.b64decode(b64))
                    print(f"✅ Готово ({model}): {out_path}")
                    return
                elif url_data.startswith("http"):
                    ir = requests.get(url_data, timeout=30)
                    if ir.status_code == 200:
                        with open(out_path, "wb") as f:
                            f.write(ir.content)
                        print(f"✅ Готово ({model}): {out_path}")
                        return
            else:
                print(f"   [{model} HTTP {r.status_code}]: {r.text[:140]}")
        except Exception as e:
            print(f"   [{model} ERR]: {e}")

draw_art("art_header_pc.png", "Cinema-grade 3D abstract technology banner for an AI and Python automation studio, smooth flowing glassmorphism ribbons in deep midnight blue, glowing sapphire and emerald light waves, minimalist luxury tech aesthetic, dark empty space on the left for profile photo, no text, no grid, 8k octane render")
draw_art("art_cover_wb.png", "Premium 3D product render of e-commerce analytics and price monitoring, sleek frosted glass cards with rising emerald and purple neon growth bars, floating golden discount tags and clean modern UI spheres on a rich dark obsidian background, Apple keynote presentation style, no text, no grid, 8k")
draw_art("art_cover_bot.png", "Luxury 3D illustration of an intelligent AI Telegram assistant, glowing translucent crystal paper plane surrounded by smooth orbiting golden and cyan light spheres, soft studio rim lighting on deep navy background, minimalist modern fintech design, no text, no grid, 8k")
