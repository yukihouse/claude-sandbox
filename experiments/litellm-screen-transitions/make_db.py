"""サンプルの画面遷移 DB（transitions.db）を作り直す。"""

import sqlite3
from pathlib import Path

DB_PATH = Path(__file__).with_name("transitions.db")

ROWS = [
    ("ログイン画面", "ホーム画面", "ログインボタン押下", "認証成功時"),
    ("ログイン画面", "ログイン画面", "ログインボタン押下", "認証失敗時（エラーメッセージ表示）"),
    ("ログイン画面", "パスワード再設定画面", "「パスワードを忘れた」リンク押下", None),
    ("ホーム画面", "商品一覧画面", "商品メニュー押下", None),
    ("ホーム画面", "マイページ画面", "アイコン押下", "ログイン済み"),
    ("ホーム画面", "ログイン画面", "ログアウト押下", None),
    ("商品一覧画面", "商品詳細画面", "商品カード押下", None),
    ("商品詳細画面", "カート画面", "カートに追加ボタン押下", "在庫あり"),
    ("カート画面", "購入確認画面", "購入手続きへボタン押下", "カートが空でない"),
    ("購入確認画面", "購入完了画面", "注文確定ボタン押下", "決済成功時"),
]

if __name__ == "__main__":
    DB_PATH.unlink(missing_ok=True)
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute(
            "CREATE TABLE transitions ("
            "id INTEGER PRIMARY KEY, from_screen TEXT NOT NULL, to_screen TEXT NOT NULL, "
            "trigger TEXT, condition TEXT)"
        )
        conn.executemany(
            "INSERT INTO transitions (from_screen, to_screen, trigger, condition) VALUES (?, ?, ?, ?)",
            ROWS,
        )
    print(f"{DB_PATH.name}: {len(ROWS)} rows")
