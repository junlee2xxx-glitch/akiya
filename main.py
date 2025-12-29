import os
import yaml
import sqlite3
import datetime
import requests
from generic_fetcher import fetch_data
import time

DISCORD_WEBHOOK_URL = "https://discordapp.com/api/webhooks/1454299416520556597/65ahCAnD4hv8GQjSXc66FIt5xyOZPcyj6M9vHfKxghkKPx0j7rywzsB8phHcq3ahqQXw"

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, "db/property.sqlite")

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

def send_discord_summary(new_items, total_checked):
    if "YOUR_DISCORD" in DISCORD_WEBHOOK_URL:
        return
    
    # ★変更点：0件でもメッセージを作る
    if not new_items:
        msg = f"🏁 **巡回終了**\n"
        msg += f"異常なし。新しい物件はありませんでした。\n"
        msg += f"(全 {total_checked} 箇所をチェック済み)"
        
        try:
            requests.post(DISCORD_WEBHOOK_URL, json={"content": msg})
            print("✅ Discordに「異常なし」レポートを送信しました")
        except:
            pass
        return

    # 新規がある場合
    new_items.sort(key=lambda x: x["price"])
    count = len(new_items)
    
    msg = f"🏁 **巡回レポート** (新規発見: {count}件)\n"
    msg += "------------------------\n"
    
    limit = 10
    for i, item in enumerate(new_items[:limit]):
        price_str = f"{item['price']:,}円" if item['price'] > 0 else "✨0円/無償"
        msg += f"{i+1}. **{price_str}** | {item['site']}\n"
        msg += f"   🔗 <{item['url']}>\n"
    
    if count > limit:
        msg += "------------------------\n"
        msg += f"※ 他 {count - limit} 件はエクセルへ\n"
    
    msg += "------------------------\n"
    
    try:
        requests.post(DISCORD_WEBHOOK_URL, json={"content": msg})
        print("✅ Discordにレポートを送信しました")
    except Exception as e:
        print(f"Discord Error: {e}")

def main():
    print(f"[{datetime.datetime.now()}] 巡回開始...")
    
    areas_conf, sites_conf = load_config()
    conn = init_db()
    cur = conn.cursor()
    
    all_new_items = []
    total_found_in_run = 0

    for target in areas_conf["targets"]:
        site_type = target["site_type"]
        if site_type not in sites_conf: continue
            
        print(f"Checking: {target['name']}")
        
        items = fetch_data(target, sites_conf[site_type])
        total_found_in_run += len(items)
        
        for item in items:
            cur.execute("SELECT price FROM properties WHERE id = ?", (item["id"],))
            row = cur.fetchone()
            today_str = datetime.date.today().isoformat()
            
            if row is None:
                # 新規登録
                cur.execute("INSERT INTO properties VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)", 
                            (item["id"], item["url"], item["price"], item["pref"], item["city"], item["site"], today_str, today_str, 0))
                all_new_items.append(item)
            else:
                # 既存更新
                cur.execute("UPDATE properties SET last_seen=? WHERE id=?", (today_str, item['id']))
        
        conn.commit()

    conn.close()
    
    print(f"巡回終了。新規物件: {len(all_new_items)}")
    
    # ★常に送信する
    send_discord_summary(all_new_items, len(areas_conf["targets"]))

if __name__ == "__main__":
    main()
