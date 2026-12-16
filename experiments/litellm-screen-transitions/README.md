# litellm-screen-transitions

遷移元画面・遷移先画面・トリガー・条件を持つ SQLite の DB を、LiteLLM 経由の LLM が
tool calling で引いて、「ある画面からどこへ遷移できるか」に答えられるかを確かめる。

LLM には SQL を書かせず、決まった2つの関数だけを呼ばせる（DB は読み取り専用で開く）。

- `list_screens()`: 画面名の一覧（ユーザーの言う画面名があいまいなときの名寄せ用）
- `find_transitions(from_screen)`: 遷移先・トリガー・条件

## ファイル

- `make_db.py`: サンプル DB `transitions.db`（ログイン→ホーム→商品…の10遷移）を作り直す。
- `ask.py`: 本体。LiteLLM の `completion(tools=...)` でツール呼び出しのループを回す。
  モデルは `LLM_MODEL`（既定 `anthropic/claude-sonnet-5-5`）、DB は `TRANSITIONS_DB` で差し替えられる。
- `check_loop.py`: API キーなしでループを確かめる。LiteLLM の `mock_tool_calls` / `mock_response` で
  「1回目はツール呼び出し、2回目は文章」を返させる。

テーブル:

```sql
CREATE TABLE transitions (
  id INTEGER PRIMARY KEY, from_screen TEXT NOT NULL, to_screen TEXT NOT NULL,
  trigger TEXT, condition TEXT
);
```

## 実行

```bash
uv run python make_db.py
uv run python check_loop.py                       # API キー不要
export ANTHROPIC_API_KEY=...                       # 使うモデルのキー
uv run python ask.py "ログイン画面からどこに行ける？条件も教えて"
LLM_MODEL=openai/<model> uv run python ask.py "..."  # 他社モデルも同じコードで動く
```

## 結果（LiteLLM 1.113.5, Python 3.13, Linux）

- DB 検索: `list_screens()` は9画面、`find_transitions("ログイン画面")` は3件（ホーム画面 / 認証成功時、
  ログイン画面 / 認証失敗時、パスワード再設定画面 / 条件なし）。存在しない画面は `[]`。
  LLM が不正な引数を渡しても例外にせず `{"error": "TypeError: ..."}` を返す。
- ループ（`check_loop.py`）: OK。LLM 呼び出しは2回、2回目の最後のメッセージが
  `role: tool`、`tool_call_id: call_1` で、中身が上の3件の JSON になっている。

```
[tool] find_transitions({"from_screen": "ログイン画面"})
answer: （モックの回答）
LLM calls: 2
2nd call last message role: tool / tool_call_id: call_1
tool content: [{"to_screen": "ホーム画面", "trigger": "ログインボタン押下", "condition": "認証成功時"}, ...]
OK
```

- **未確認**: 実際の LLM での実行。この検証環境に API キーがないため、モデルが本当に
  `list_screens` で名寄せしてから `find_transitions` を呼ぶか、回答の質は確かめていない。
  手元で `ask.py` を実行したら、その出力をここに追記する。

## 結論

この規模（ツール2つ・DB 1つ）なら、エージェント用フレームワークなしで LiteLLM だけで十分に書ける
（`ask.py` の本体は約100行）。ツールや分岐が増えたら LangGraph などを、Claude Desktop / Claude Code
から使いたくなったら MCP サーバー化を検討する。
