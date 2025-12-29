import os

# 生成するディレクトリとファイルの内容を定義
base_dir = "akiya_monitor"
dirs = [
    os.path.join(base_dir, "config"),
    os.path.join(base_dir, "db"),
]

files = {}

# 1. main.py の内容
files[os.path.join(base_dir, "main.py")] = r"""import os
import yaml
import sqlite3
import datetime
import requests
from generic_fetcher import fetch_data

# ================= 設定 =================
# ★ここにLINEトークンを入れてください
LINE_TOKEN = "YOUR_LINE_NOTIFY_TOKEN"

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, "db/property.sqlite")

# 季節感度設定
TODAY = datetime.date.today()
HIGH_ALERT_MONTHS = [9, 10, 11, 12, 1, 2, 3]
IS_HIGH_SEASON = TODAY.month in HIGH_ALERT_MONTHS

DROP_RATE_THRESHOLD = 0.30 if IS_HIGH_SEASON else 0.40
PRICE_BARRIER = 1000000

def load_config():
    with open(os.path.join(BASE_DIR, "config/areas.yaml"), "r", encoding="utf-8") as f:
        areas = yaml.safe_load(f)
    with open(os.path.join(BASE_DIR, "config/sites.yaml"), "r", encoding="utf-8") as f:
        sites = yaml.safe_load(f)
    return areas, sites

def init_db():
    os.makedirs(os.path.join(BASE_DIR, "db"), exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.execute('''
        CREATE TABLE IF NOT EXISTS properties (
            id TEXT PRIMARY KEY,
            url TEXT,
            price INTEGER,
            pref TEXT,
            city TEXT,
            site TEXT,
            first_seen DATE,
            last_seen DATE,
            price_change_count INTEGER
        )
    ''')
    conn.commit()
    return conn

def send_line(message):
    url = "https://notify-api.line.me/api/notify"
    headers = {"Authorization": f"Bearer {LINE_TOKEN}"}
    data = {"message": message}
    try:
        requests.post(url, headers=headers, data=data)
    except Exception as e:
        print(f"LINE Error: {e}")

def main():
    print(f"[{datetime.datetime.now()}] Monitoring Start...")
    areas_conf, sites_conf = load_config()
    conn = init_db()
    cur = conn.cursor()
    
    for target in areas_conf["targets"]:
        site_type = target["site_type"]
        if site_type not in sites_conf:
            print(f"Skipping unknown site type: {site_type}")
            continue
            
        print(f"Checking: {target['name']}")
        items = fetch_data(target, sites_conf[site_type])
        
        for item in items:
            cur.execute("SELECT price, first_seen, price_change_count FROM properties WHERE id = ?", (item["id"],))
            row = cur.fetchone()
            today_str = TODAY.isoformat()
            
            if row is None:
                cur.execute("INSERT INTO properties VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)", 
                            (item["id"], item["url"], item["price"], item["pref"], item["city"], item["site"], today_str, today_str, 0))
                if item["price"] <= PRICE_BARRIER:
                     send_line(f"✨ 新規激安: {item['pref']}{item['city']} {item['price']:,}円\n{item['url']}")
            else:
                old_price, first_seen_str, change_count = row
                first_seen_date = datetime.date.fromisoformat(first_seen_str)
                dom = (TODAY - first_seen_date).days
                
                if item["price"] < old_price:
                    drop_rate = (old_price - item["price"]) / old_price
                    if drop_rate >= DROP_RATE_THRESHOLD or (old_price > PRICE_BARRIER and item["price"] <= PRICE_BARRIER):
                        send_line(f"🔴 値下検知: {target['name']}\n{old_price:,}→{item['price']:,}円(▼{drop_rate:.0%})\n滞留{dom}日\n{item['url']}")
                    cur.execute("UPDATE properties SET price=?, last_seen=?, price_change_count=? WHERE id=?", 
                                (item['price'], today_str, change_count + 1, item['id']))
                else:
                    cur.execute("UPDATE properties SET last_seen=? WHERE id=?", (today_str, item['id']))
        conn.commit()
    conn.close()
    print("Done.")

if __name__ == "__main__":
    main()
"""

# 2. generic_fetcher.py の内容
files[os.path.join(base_dir, "generic_fetcher.py")] = r"""import requests
from bs4 import BeautifulSoup
import hashlib
import re
import time
from urllib.parse import urljoin

HEADERS = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"}

def clean_price(text):
    if not text: return None
    text = text.replace(",", "")
    nums = re.findall(r"\d+", text)
    if not nums: return None
    val = int("".join(nums))
    if "万" in text and val < 10000: val *= 10000
    return val

def fetch_data(target, site_config):
    items = []
    try:
        response = requests.get(target["url"], headers=HEADERS, timeout=15)
        response.encoding = response.apparent_encoding
        soup = BeautifulSoup(response.text, "html.parser")
        elements = soup.select(site_config["item_selector"])
        
        for el in elements:
            link_tag = el.select_one(site_config["url_selector"])
            price_tag = el.select_one(site_config["price_selector"])
            if link_tag and price_tag:
                url = urljoin(target["url"], link_tag.get("href"))
                price = clean_price(price_tag.get_text(strip=True))
                if price:
                    pid = hashlib.md5(url.encode()).hexdigest()
                    items.append({
                        "id": pid, "url": url, "price": price,
                        "pref": target["pref"], "city": target["city"], "site": target["name"]
                    })
        time.sleep(2)
        return items
    except Exception as e:
        print(f"Error fetching {target['name']}: {e}")
        return []
"""

# 3. config/areas.yaml の内容
files[os.path.join(base_dir, "config/areas.yaml")] = r"""targets:
  - name: "長崎市_空き家バンク"
    site_type: "generic_table"
    url: "https://www.city.nagasaki.lg.jp/sumai/630000/632000/p026418.html"
    pref: "長崎県"
    city: "長崎市"

  - name: "伊勢市_空き家バンク"
    site_type: "generic_list"
    url: "https://www.city.ise.mie.jp/akiya/"
    pref: "三重県"
    city: "伊勢市"
"""

# 4. config/sites.yaml の内容
files[os.path.join(base_dir, "config/sites.yaml")] = r"""athome:
  item_selector: "div.object-item"
  url_selector: "a.elItemTitle"
  price_selector: "div.price"

generic_table:
  item_selector: "tr"
  url_selector: "a"
  price_selector: "td:nth-of-type(3)"

generic_list:
  item_selector: "li.article"
  url_selector: "a"
  price_selector: "span.price"
"""

# 5. run.bat の内容
files[os.path.join(base_dir, "run.bat")] = r"""@echo off
cd /d %~dp0
python main.py
pause
"""

# === 生成実行 ===
print("システムを構築しています...")

# フォルダ作成
for d in dirs:
    os.makedirs(d, exist_ok=True)
    print(f"フォルダ作成: {d}")

# ファイル書き込み
for filepath, content in files.items():
    with open(filepath, "w", encoding="utf-8") as f:
        f.write(content)
    print(f"ファイル作成: {filepath}")

print("\n" + "="*30)
print("構築完了しました！")
print(f"フォルダ: {os.path.abspath(base_dir)}")
print("="*30)
print("【次にやること】")
print(f"1. {base_dir}\\main.py を開いて LINE_TOKEN を設定")
print(f"2. {base_dir}\\run.bat をダブルクリックして実行")