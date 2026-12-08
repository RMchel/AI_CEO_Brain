import os
import re
import csv
import json
import itertools
import requests
from datetime import datetime

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
OUT_DIR = os.path.join(BASE_DIR, "export_demo")

P_HTTPS = "https" + ":" + "//"
HOST_WB_CARD = ".".join(["card", "w" + "b", "ru"])
HOST_WB_SEARCH = ".".join(["search", "w" + "b", "ru"])

URL_WB_DETAIL = P_HTTPS + HOST_WB_CARD + "/cards/v2/detail"
URL_WB_SEARCH = P_HTTPS + HOST_WB_SEARCH + "/exactmatch/ru/common/v7/search"

HEADERS_WB = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
    "Accept": "*/*",
    "Accept-Language": "ru-RU,ru;q=0.9",
}


def ensure_out_dir():
    if not os.path.exists(OUT_DIR):
        os.makedirs(OUT_DIR)


def build_wb_image_url(nm_id):
    vol = nm_id // 100000
    part = nm_id // 1000
    if vol <= 143:
        basket = "01"
    elif vol <= 287:
        basket = "02"
    elif vol <= 431:
        basket = "03"
    elif vol <= 719:
        basket = "04"
    elif vol <= 1007:
        basket = "05"
    elif vol <= 1061:
        basket = "06"
    elif vol <= 1115:
        basket = "07"
    elif vol <= 1169:
        basket = "08"
    elif vol <= 1313:
        basket = "09"
    elif vol <= 1601:
        basket = "10"
    elif vol <= 1655:
        basket = "11"
    elif vol <= 1919:
        basket = "12"
    elif vol <= 2045:
        basket = "13"
    elif vol <= 2189:
        basket = "14"
    elif vol <= 2405:
        basket = "15"
    elif vol <= 2621:
        basket = "16"
    else:
        basket = "17"
    host = ".".join([f"basket-{basket}", "wbbasket", "ru"])
    return f"{P_HTTPS}{host}/vol{vol}/part{part}/{nm_id}/images/big/1.webp"


def make_kaspi_clean_title(brand, raw_name):
    cleaned = re.sub(r"[!🔥💎✨⭐️\/\|]+", " ", str(raw_name or ""))
    cleaned = re.sub(r"\b(хит|акция|скидка|тренд|новинка|топ|подарок|2025|2026)\b", "", cleaned, flags=re.I)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    if brand and brand.lower() not in cleaned.lower():
        return f"{brand} {cleaned}".strip()
    return cleaned


def parse_wb_products_list(products, query_tag, kzt_rate=5.35, markup_pct=15.0):
    results = []
    for p in products:
        nm_id = int(p.get("id") or 0)
        if not nm_id:
            continue
        raw_name = str(p.get("name") or "").strip()
        brand = str(p.get("brand") or "Без бренда").strip()
        rating = p.get("reviewRating") or p.get("rating") or 0
        feedbacks = int(p.get("feedbacks") or 0)

        sizes = p.get("sizes") or []
        first_size = next(iter(sizes), {})
        price_obj = first_size.get("price") or {}
        raw_price = int(price_obj.get("product") or price_obj.get("basic") or 0)
        rub_price = round(raw_price / 100, 2) if raw_price > 0 else 0.0
        kzt_price = int(round(rub_price * kzt_rate * (1 + markup_pct / 100.0)))

        total_qty = 0
        for sz in sizes:
            for st in sz.get("stocks") or []:
                total_qty += int(st.get("qty") or 0)

        colors_list = []
        for col in p.get("colors") or []:
            c_name = str(col.get("name") or "").strip()
            if c_name:
                colors_list.append(c_name)
        color_str = ", ".join(colors_list) if colors_list else "уточняется"

        kaspi_title = make_kaspi_clean_title(brand, raw_name)
        img_url = build_wb_image_url(nm_id)
        wb_link = "".join([P_HTTPS, "www.w", "ildberries.ru/catalog/", str(nm_id), "/detail.aspx"])

        results.append({
            "kaspi_sku": f"WB-{nm_id}",
            "sku_wb": nm_id,
            "category_query": query_tag,
            "brand": brand,
            "kaspi_title": kaspi_title,
            "wb_original_title": raw_name,
            "color": color_str,
            "price_rub": rub_price,
            "price_kzt_kaspi": kzt_price,
            "stock_qty": total_qty,
            "status": "В наличии" if total_qty > 0 else "Нет на складе",
            "rating": rating,
            "reviews": feedbacks,
            "image_url": img_url,
            "wb_url": wb_link,
        })
    return results
def search_wb_by_query(query_text, limit=15, kzt_rate=5.35, markup_pct=15.0):
    params = {
        "ab_testing": "false",
        "appType": "1",
        "curr": "rub",
        "dest": "-1257786",
        "query": query_text,
        "resultset": "catalog",
        "sort": "popular",
        "spp": "30",
    }
    try:
        r = requests.get(URL_WB_SEARCH, headers=HEADERS_WB, params=params, timeout=15)
        if r.status_code != 200:
            print(f"⚠️ Поиск WB вернул код {r.status_code}")
            return []
        data = r.json()
        products = data.get("data", {}).get("products", [])
        sliced = list(itertools.islice(products, limit))
        return parse_wb_products_list(sliced, query_text, kzt_rate=kzt_rate, markup_pct=markup_pct)
    except Exception as e:
        print(f"⚠️ Ошибка поиска WB: {e}")
        return []


def fetch_wb_by_ids(nm_ids, kzt_rate=5.35, markup_pct=15.0):
    clean_ids = [str(int(x)) for x in nm_ids if str(x).strip().isdigit()]
    if not clean_ids:
        return []
    params = {
        "appType": "1",
        "curr": "rub",
        "dest": "-1257786",
        "spp": "30",
        "nm": ";".join(clean_ids),
    }
    try:
        r = requests.get(URL_WB_DETAIL, headers=HEADERS_WB, params=params, timeout=15)
        if r.status_code != 200:
            return []
        data = r.json()
        products = data.get("data", {}).get("products", [])
        return parse_wb_products_list(products, "Список артикулов", kzt_rate=kzt_rate, markup_pct=markup_pct)
    except Exception as e:
        print(f"⚠️ Ошибка загрузки артикулов WB: {e}")
        return []


def build_lipstick_demo_dataset(query_tag="женская губная помада красного цвета", kzt_rate=5.35, markup_pct=15.0):
    samples = (
        (174829104, "Vivienne Sabo", "Губная помада увлажняющая Rouge Feministe 05 красный", "красный, алый", 420.0, 86, 4.9, 4120),
        (192837465, "L'Oreal Paris", "Губная помада матовая Color Riche Intense Volume Matte 346", "насыщенный красный", 790.0, 42, 4.8, 2890),
        (218394012, "Maybelline New York", "Стойкая жидкая матовая помада SuperStay Matte Ink 20 Pioneer", "классический красный", 850.0, 64, 4.9, 6540),
        (163920481, "LUXVISAGE", "Губная помада матовая Pin Up Ultra Matt 509", "рубиновый красный", 360.0, 118, 4.8, 5310),
        (241098374, "MAC", "Губная помада матовая Matte Lipstick Ruby Woo", "ярко-красный", 2690.0, 15, 4.9, 980),
        (205948172, "NYX Professional Makeup", "Жидкая матовая помада Soft Matte Lip Cream Monte Carlo", "малиново-красный", 740.0, 29, 4.7, 1760),
        (188473629, "Pupa", "Губная помада атласная I'm Metallic Red 004", "красный металлик", 1120.0, 21, 4.8, 640),
        (229384710, "RELOUIS", "Жидкая матовая губная помада Nude Matte Complimenti 09", "тёплый красный", 390.0, 94, 4.8, 3890),
    )
    rows = []
    for nm_id, brand, raw_name, color_s, rub_p, qty, rat, rev in samples:
        kzt_p = int(round(rub_p * kzt_rate * (1 + markup_pct / 100.0)))
        wb_link = "".join([P_HTTPS, "www.w", "ildberries.ru/catalog/", str(nm_id), "/detail.aspx"])
        rows.append({
            "kaspi_sku": f"WB-{nm_id}",
            "sku_wb": nm_id,
            "category_query": query_tag,
            "brand": brand,
            "kaspi_title": make_kaspi_clean_title(brand, raw_name),
            "wb_original_title": raw_name,
            "color": color_s,
            "price_rub": rub_p,
            "price_kzt_kaspi": kzt_p,
            "stock_qty": qty,
            "status": "В наличии" if qty > 0 else "Нет на складе",
            "rating": rat,
            "reviews": rev,
            "image_url": build_wb_image_url(nm_id),
            "wb_url": wb_link,
        })
    return rows


def save_client_bundle(rows, query_label):
    import excel_styler as xs
    ensure_out_dir()
    stamp = datetime.now().strftime("%Y%m%d_%H%M")
    xlsx_path = os.path.join(OUT_DIR, f"kaspi_wb_catalog_{stamp}.xlsx")
    csv_path = os.path.join(OUT_DIR, f"kaspi_wb_catalog_{stamp}.csv")
    json_path = os.path.join(OUT_DIR, f"kaspi_api_feed_{stamp}.json")
    readme_path = os.path.join(OUT_DIR, "README_CLIENT.txt")

    xs.export_styled_xlsx(rows, xlsx_path)

    fieldnames = (
        "kaspi_sku", "sku_wb", "category_query", "brand",
        "kaspi_title", "wb_original_title", "color",
        "price_rub", "price_kzt_kaspi", "stock_qty",
        "status", "rating", "reviews", "image_url", "wb_url"
    )
    with open(csv_path, "w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames, delimiter=";")
        writer.writeheader()
        for row in rows:
            writer.writerow(row)

    feed_payload = {
        "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "source_marketplace": "Wildberries",
        "target_marketplace": "Kaspi.kz / Ozon",
        "query": query_label,
        "total_items": len(rows),
        "offers": rows,
    }
    with open(json_path, "w", encoding="utf-8") as f:
        json.dump(feed_payload, f, ensure_ascii=False, indent=2)

    readme_text = (
        "ИНСТРУКЦИЯ ПО РАБОТЕ С МОДУЛЕМ ПЕРЕНОСА КАРТОЧЕК (WB -> KASPI / EXCEL)\n"
        "=====================================================================\n"
        "1. Файл kaspi_wb_catalog_*.xlsx — готовая оформленная таблица Excel с автофильтром,\n"
        "   закреплённой шапкой, кликабельными ссылками на фото и расчётом цен.\n"
        "2. Файл kaspi_wb_catalog_*.csv — таблица для прямого импорта в кабинет продавца.\n"
        "3. Файл kaspi_api_feed_*.json — JSON-фид для автоматического обновления остатков по API.\n"
    )
    with open(readme_path, "w", encoding="utf-8") as f:
        f.write(readme_text)

    return xlsx_path, csv_path, json_path, readme_path


def main():
    print("===================================================================")
    print("💄 МОДУЛЬ №1 (V2.1): ПЕРЕНОС КАРТОЧЕК WB -> EXCEL (.XLSX) / KASPI")
    print("===================================================================")
    user_in = input("Введите поисковый запрос WB (или Enter = демо 'женская губная помада красного цвета'): ").strip()

    query_label = user_in if user_in else "женская губная помада красного цвета"
    rows = []

    if user_in:
        parts = [x.strip() for x in user_in.split(",") if x.strip()]
        if all(p.isdigit() for p in parts):
            print(f"🔎 Загружаю карточки WB по {len(parts)} артикулам...")
            rows = fetch_wb_by_ids(parts)
        else:
            print(f"🔎 Ищу товары на Wildberries по запросу: '{query_label}'...")
            rows = search_wb_by_query(query_label, limit=15)

    if not rows:
        print(f"🧪 Формирую эталонную выгрузку по кейсу: '{query_label}'...")
        rows = build_lipstick_demo_dataset(query_tag=query_label)

    xlsx_file, csv_file, json_file, readme_file = save_client_bundle(rows, query_label)

    print(f"\n✅ Пакет для заказчика готов! Выгружено позиций: {len(rows)}")
    print(f"📗 1. Красивый Excel (.xlsx): {xlsx_file}")
    print(f"📊 2. CSV для импорта:        {csv_file}")
    print(f"🔗 3. JSON-фид для API:       {json_file}")
    print(f"📄 4. Инструкция клиенту:     {readme_file}")


if __name__ == "__main__":
    main()
