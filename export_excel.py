import sqlite3
import pandas as pd
import os
import datetime
from openpyxl.styles import Font, PatternFill, Border, Side, Alignment
from openpyxl.utils import get_column_letter

DB_PATH = r"C:\akiya\db\property.sqlite"
BASE_OUTPUT = r"C:\akiya\空き家リスト_完全版.xlsx"

# ==========================================
# 🎨 デザイン設定（視認性重視）
# ==========================================
# ヘッダー：淡いブルー背景に黒文字（見やすいビジネス標準色）
HEADER_FILL = PatternFill(start_color="BDD7EE", end_color="BDD7EE", fill_type="solid")
HEADER_FONT = Font(name="Meiryo UI", size=10, color="000000", bold=True)

# サブヘッダー（少し濃いブルー）
SUB_HEADER_FILL = PatternFill(start_color="9CC2E6", end_color="9CC2E6", fill_type="solid")

# 罫線
THIN_BORDER = Border(
    left=Side(style='thin', color="7F7F7F"),
    right=Side(style='thin', color="7F7F7F"),
    top=Side(style='thin', color="7F7F7F"),
    bottom=Side(style='thin', color="7F7F7F")
)

# シグナル色（ヒートマップ）
# 激安（赤背景・濃い赤文字）
SIGNAL_BUY_FILL = PatternFill(start_color="FFC7CE", end_color="FFC7CE", fill_type="solid")
SIGNAL_BUY_FONT = Font(name="Meiryo UI", color="9C0006", bold=True)

# 割安（黄色背景・濃いオレンジ文字）
SIGNAL_WATCH_FILL = PatternFill(start_color="FFEB9C", end_color="FFEB9C", fill_type="solid")
SIGNAL_WATCH_FONT = Font(name="Meiryo UI", color="9C5700")

# 0円（紫背景・濃い紫文字）
SIGNAL_ZERO_FILL = PatternFill(start_color="E1D5E7", end_color="E1D5E7", fill_type="solid")
SIGNAL_ZERO_FONT = Font(name="Meiryo UI", color="660066", bold=True)

# ゼブラストライプ（極薄いグレー）
ZEBRA_FILL = PatternFill(start_color="F9F9F9", end_color="F9F9F9", fill_type="solid")

def apply_pro_style(ws, freeze_pane="A2", auto_filter=True):
    # 1. ウィンドウ固定
    ws.freeze_panes = freeze_pane
    
    # 2. 全セルのフォント・罫線設定
    for row in ws.iter_rows():
        for cell in row:
            cell.font = Font(name="Meiryo UI", size=10)
            cell.border = THIN_BORDER
            cell.alignment = Alignment(vertical="center", wrap_text=False)

    # 3. 列幅の自動調整（結合セル対策済み）
    for i, col in enumerate(ws.columns, 1):
        max_length = 0
        column_letter = get_column_letter(i)
        
        for cell in col:
            try:
                # 結合セルの一部ならスキップ（エラー回避）
                if cell.coordinate in ws.merged_cells:
                    continue
                val_len = len(str(cell.value)) if cell.value else 0
                if val_len > max_length:
                    max_length = val_len
            except: pass
        
        # 少し余裕を持たせる
        adj_width = (max_length + 4) * 1.1
        if adj_width > 50: adj_width = 50 # 最大幅
        if adj_width < 10: adj_width = 10 # 最小幅
        ws.column_dimensions[column_letter].width = adj_width

    # 4. フィルター機能ON
    if auto_filter:
        # シートの使用範囲全体にフィルターをかける
        full_range = ws.calculate_dimension()
        ws.auto_filter.ref = full_range

def main():
    print("💾 データベース解析中...")
    conn = sqlite3.connect(DB_PATH)
    try:
        query = "SELECT * FROM properties ORDER BY first_seen DESC, price ASC"
        df = pd.read_sql(query, conn)
    finally:
        conn.close()

    if df.empty:
        print("データがありません。")
        return

    # ==========================================
    # 1. 物件リスト用データ作成
    # ==========================================
    df_list = df.copy()
    # 住所検索用の地図リンク用カラム
    df_list["地図"] = "📍地図"
    
    df_list = df_list.rename(columns={
        "pref": "都道府県", "city": "エリア", "price": "価格",
        "site": "情報元", "url": "物件URL", "first_seen": "発見日",
        "last_seen": "最終確認"
    })
    
    # 型変換
    df_list["価格"] = df_list["価格"].astype(int)
    df_list["発見日"] = pd.to_datetime(df_list["発見日"]).dt.date
    
    # 表示順序
    list_cols = ["発見日", "価格", "都道府県", "エリア", "地図", "情報元", "物件URL", "最終確認"]
    df_list = df_list[list_cols]

    # ==========================================
    # 2. コックピット（クロス集計）作成
    # ==========================================
    df_dash = df.copy()
    df_dash["発見日"] = pd.to_datetime(df_dash["first_seen"]).dt.date
    
    # 価格帯分け
    bins = [-1, 0, 1000000, 3000000, 5000000, 999999999]
    labels = ["✨0円/無償", "100万以下", "300万以下", "500万以下", "その他"]
    df_dash["価格帯"] = pd.cut(df_dash["price"], bins=bins, labels=labels)
    
    # クロス集計（日付 × 価格帯）
    pivot_price = df_dash.pivot_table(index="発見日", columns="価格帯", aggfunc="size", fill_value=0, observed=False)
    pivot_price["新規総数"] = pivot_price.sum(axis=1)
    
    # 並び替え（日付降順）
    cols = ["新規総数"] + labels
    pivot_price = pivot_price[cols].sort_index(ascending=False).reset_index()

    # エリアランキング（TOP10）
    area_rank = df_dash.groupby(["pref", "city"]).size().reset_index(name="件数")
    area_rank = area_rank.sort_values("件数", ascending=False).head(10)

    # ==========================================
    # 3. エクセル出力
    # ==========================================
    output_file = BASE_OUTPUT
    # ロック回避
    for i in range(10):
        try:
            with open(output_file, "a"): pass
            break
        except:
            output_file = BASE_OUTPUT.replace(".xlsx", f"_{i+1}.xlsx")

    print(f"Excelファイルを作成中... : {output_file}")

    with pd.ExcelWriter(output_file, engine='openpyxl') as writer:
        # データ書き込み
        pivot_price.to_excel(writer, index=False, sheet_name="市況コックピット", startrow=2) # 3行目からデータ
        area_rank.to_excel(writer, index=False, sheet_name="市況コックピット", startrow=2, startcol=9)
        df_list.to_excel(writer, index=False, sheet_name="物件リスト")

        wb = writer.book

        # ----------------------------------------
        # シート1：コックピット装飾
        # ----------------------------------------
        ws_dash = wb["市況コックピット"]
        
        # タイトル設置
        ws_dash["A1"] = "📅 日別・価格帯トレンド"
        ws_dash.merge_cells("A1:G1")
        ws_dash["J1"] = "🏆 激戦エリア TOP10"
        ws_dash.merge_cells("J1:L1")

        # タイトル行のスタイル
        for cell in [ws_dash["A1"], ws_dash["J1"]]:
            cell.fill = HEADER_FILL
            cell.font = HEADER_FONT
            cell.alignment = Alignment(horizontal="center", vertical="center")
            cell.border = THIN_BORDER

        # 2行目のカラム名（自動出力されていないため手動設定が必要な場合もあるが、pivotのheader=Trueなら出力される）
        # ここではpivot_tableのヘッダーが3行目(startrow=2の次)に来るため、そこを装飾
        
        # 3行目（項目名）の装飾
        header_row_idx = 3
        for row in ws_dash.iter_rows(min_row=header_row_idx, max_row=header_row_idx):
            for cell in row:
                if cell.value:
                    cell.fill = SUB_HEADER_FILL
                    cell.font = HEADER_FONT # 黒文字
                    cell.alignment = Alignment(horizontal="center")
                    cell.border = THIN_BORDER

        # スタイル適用（フィルターON）
        # ダッシュボードはデータ構造が複雑（結合あり）なのでフィルターはかけにくいが、
        # 日付列などで絞り込めるように範囲指定
        apply_pro_style(ws_dash, freeze_pane="A4", auto_filter=False) 
        # ※ダッシュボードのフィルターは構造上崩れやすいため、今回はリスト側を重視してOFF、もしくは範囲限定推奨
        # ここでは安全のためリストのみON、ダッシュボードは行固定のみとする

        # ----------------------------------------
        # シート2：物件リスト装飾（メイン）
        # ----------------------------------------
        ws_list = wb["物件リスト"]
        
        # ヘッダー装飾
        for cell in ws_list[1]:
            cell.fill = HEADER_FILL
            cell.font = HEADER_FONT
            cell.alignment = Alignment(horizontal="center")
            cell.border = THIN_BORDER

        # スタイル一括適用（ここでオートフィルターON）
        apply_pro_style(ws_list, freeze_pane="A2", auto_filter=True)

        col_map = {cell.value: i+1 for i, cell in enumerate(ws_list[1])}
        price_col = col_map.get("価格")
        url_col = col_map.get("物件URL")
        map_col = col_map.get("地図")
        pref_col = col_map.get("都道府県")
        city_col = col_map.get("エリア")

        # 行ごとの条件付き書式
        for row_idx, row in enumerate(ws_list.iter_rows(min_row=2), start=2):
            # ゼブラストライプ
            if row_idx % 2 == 0:
                for cell in row: cell.fill = ZEBRA_FILL
            
            # 価格シグナル
            if price_col:
                p_cell = row[price_col - 1]
                try:
                    val = int(str(p_cell.value))
                    p_cell.number_format = '#,##0"円"'
                    if val == 0:
                        p_cell.fill = SIGNAL_ZERO_FILL
                        p_cell.font = SIGNAL_ZERO_FONT
                        p_cell.value = "✨ 0円/無償"
                    elif val <= 2000000:
                        p_cell.fill = SIGNAL_BUY_FILL
                        p_cell.font = SIGNAL_BUY_FONT
                    elif val <= 5000000:
                        p_cell.fill = SIGNAL_WATCH_FILL
                        p_cell.font = SIGNAL_WATCH_FONT
                except: pass

            # 地図リンク生成（確実性アップ）
            if map_col and pref_col and city_col:
                m_cell = row[map_col - 1]
                # 検索クエリ：都道府県 + 市区町村
                q = f"{row[pref_col-1].value or ''} {row[city_col-1].value or ''}"
                m_cell.value = "📍地図"
                m_cell.hyperlink = f"http://maps.google.co.jp/maps?q={q}"
                m_cell.style = "Hyperlink"
                m_cell.font = Font(name="Meiryo UI", color="0000FF", underline="single")
                m_cell.alignment = Alignment(horizontal="center")

            # 物件URLリンク
            if url_col:
                u_cell = row[url_col - 1]
                if u_cell.value:
                    u_cell.hyperlink = u_cell.value
                    u_cell.style = "Hyperlink"
                    u_cell.font = Font(name="Meiryo UI", color="0000FF", underline="single")

    print("✅ アップデート完了！")
    print(f"保存先: {output_file}")
    
    # 自動で開く
    os.startfile(output_file)

if __name__ == "__main__":
    main()
