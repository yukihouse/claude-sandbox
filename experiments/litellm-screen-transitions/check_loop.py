"""API キーなしで ask() のループを確かめる。

LiteLLM の mock_tool_calls / mock_response で「1回目はツール呼び出し、2回目は文章」を返させ、
ツールの結果が tool メッセージとして2回目の呼び出しに渡ることを確認する。
"""

import json

import litellm

import ask

real_completion = litellm.completion
seen: list[list[dict]] = []


def scripted(**kwargs):
    seen.append(kwargs["messages"])
    if len(seen) == 1:
        kwargs["mock_tool_calls"] = [
            {
                "id": "call_1",
                "type": "function",
                "function": {
                    "name": "find_transitions",
                    "arguments": json.dumps({"from_screen": "ログイン画面"}, ensure_ascii=False),
                },
            }
        ]
    else:
        kwargs["mock_response"] = "（モックの回答）"
    return real_completion(**kwargs)


litellm.completion = scripted
answer = ask.ask("ログイン画面からどこに行ける？")

print("answer:", answer)
print("LLM calls:", len(seen))
tool_msg = seen[1][-1]
print("2nd call last message role:", tool_msg["role"], "/ tool_call_id:", tool_msg["tool_call_id"])
print("tool content:", tool_msg["content"])
assert answer == "（モックの回答）"
assert len(seen) == 2 and tool_msg["role"] == "tool"
assert "ホーム画面" in tool_msg["content"]
print("OK")
