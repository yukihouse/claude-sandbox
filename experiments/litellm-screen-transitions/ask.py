"""LiteLLM の tool calling で、SQLite の画面遷移 DB を引いて質問に答える。

    uv run python ask.py "ログイン画面からどこに行ける？"
    LLM_MODEL=openai/gpt-5 uv run python ask.py "..."   # モデルは LiteLLM の名前で指定
"""

import json
import os
import sqlite3
import sys
from pathlib import Path

import litellm

DB_PATH = Path(os.getenv("TRANSITIONS_DB", Path(__file__).with_name("transitions.db")))
MODEL = os.getenv("LLM_MODEL", "anthropic/claude-sonnet-5-5")
MAX_TURNS = 5


def _query(sql: str, params: tuple = ()) -> list[dict]:
    # 読み取り専用で開く（LLM 経由でも DB は書き換わらない）
    conn = sqlite3.connect(f"{DB_PATH.resolve().as_uri()}?mode=ro", uri=True)
    try:
        conn.row_factory = sqlite3.Row
        return [dict(r) for r in conn.execute(sql, params)]
    finally:
        conn.close()


def list_screens() -> list[str]:
    rows = _query("SELECT from_screen AS s FROM transitions UNION SELECT to_screen FROM transitions")
    return sorted(r["s"] for r in rows)


def find_transitions(from_screen: str) -> list[dict]:
    return _query(
        "SELECT to_screen, trigger, condition FROM transitions WHERE from_screen = ? ORDER BY id",
        (from_screen,),
    )


TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "list_screens",
            "description": "DB にある画面名の一覧を返す。ユーザーの言う画面名が正確でないときに使う。",
            "parameters": {"type": "object", "properties": {}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "find_transitions",
            "description": "指定した遷移元画面からの遷移先・トリガー・条件を返す。",
            "parameters": {
                "type": "object",
                "properties": {"from_screen": {"type": "string", "description": "正確な画面名"}},
                "required": ["from_screen"],
            },
        },
    },
]
FUNCS = {"list_screens": list_screens, "find_transitions": find_transitions}

SYSTEM = (
    "あなたは画面遷移仕様のアシスタントです。必ずツールで DB を確認してから答え、"
    "DB にない遷移を推測で答えないでください。遷移先ごとにトリガーと条件を示してください。"
)


def run_tool(name: str, arguments: str | None) -> str:
    try:
        result = FUNCS[name](**json.loads(arguments or "{}"))
    except Exception as e:  # LLM が変な引数を渡しても落とさず、エラーを返して直させる
        result = {"error": f"{type(e).__name__}: {e}"}
    return json.dumps(result, ensure_ascii=False)


def ask(question: str, **completion_kwargs) -> str:
    messages = [{"role": "system", "content": SYSTEM}, {"role": "user", "content": question}]
    for _ in range(MAX_TURNS):
        resp = litellm.completion(model=MODEL, messages=messages, tools=TOOLS, **completion_kwargs)
        msg = resp.choices[0].message
        if not msg.tool_calls:
            return msg.content
        messages.append(msg.model_dump())
        for call in msg.tool_calls:
            print(f"[tool] {call.function.name}({call.function.arguments})", file=sys.stderr)
            messages.append(
                {
                    "role": "tool",
                    "tool_call_id": call.id,
                    "content": run_tool(call.function.name, call.function.arguments),
                }
            )
    return "回答を確定できませんでした。"


if __name__ == "__main__":
    print(ask(" ".join(sys.argv[1:]) or "ログイン画面からはどこに遷移できる？条件も教えて"))
