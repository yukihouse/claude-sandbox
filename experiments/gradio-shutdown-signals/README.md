# gradio-shutdown-signals

ボタン押下に紐付けた時間のかかる処理（`TemporaryDirectory` 内のファイルに書き込み続ける）の
実行中に、Gradio アプリを Ctrl+C / `kill` / `kill -9` で止めると、その処理がどう終わるかを確かめる。

- `app.py`: 検証用アプリ。handler 全体を `try / except BaseException / finally` で囲み、
  メインスレッドには届いたシグナルを記録する処理（元のハンドラはそのまま呼ぶ）と `atexit` を仕込む。
  ログは毎回 flush + fsync するので SIGKILL でも直前まで残る。
- `GRADIO_GRACEFUL=1` で起動すると、メインスレッドで SIGINT / SIGTERM を受けて終了処理を行う版になる（下の「対策」）。
- `drive.py`: アプリを起動し、`gradio_client` でボタンを押し、書き込みが約2秒進んだところで
  シグナルを送って、終了後の一時ディレクトリの有無とログを表示する。

## 実行

```bash
uv run python drive.py <sync|async> <sigint|sigint2|sigterm|sigkill> <port> [graceful]
# 例: uv run python drive.py sync sigint 7861            ログは logs/ に出る
#     uv run python drive.py sync sigterm 7862 graceful   対策版
```

`sigint` は端末の Ctrl+C と同じくプロセスグループに SIGINT を送る。`sigint2` は0.1秒後にもう一度送る。

## 結果（Gradio 6.33.0, uvicorn 0.56.0, Python 3.13, Linux）

| 止め方 | handler | 止まるまで | handler の except/finally | 一時ディレクトリ |
|---|---|---|---|---|
| Ctrl+C 1回 | 同期 / async | 約5.5秒後に終了（exit 0） | 実行されない | 消える |
| Ctrl+C 2回 | 同期 / async | 2回目ですぐ終了 | 実行されない | 消える |
| `kill`（SIGTERM） | 同期 / async | 即座に終了 | 実行されない | 残る（書きかけのまま） |
| `kill -9`（SIGKILL） | 同期 / async | 即座に終了 | 実行されない | 残る（書きかけのまま） |

## 理由

1. handler はメインスレッドで動かない（同期は AnyIO のワーカースレッド、async は uvicorn の
   スレッドで、どちらも daemon）。Python のシグナルはメインスレッドにしか届かないので、
   handler 内の `except` では何も捕まえられない。
2. Ctrl+C の `KeyboardInterrupt` はメインスレッドの `Blocks.block_thread()` で捕まり、
   サーバーのスレッドを最大5秒待つ（`Server.close()` の `thread.join(timeout=5)`）。
   その間 handler は動き続け、async でもキャンセルされない。5秒後にプロセスが終わり、
   daemon スレッドの handler はその場で止まる。
3. 一時ディレクトリが消えるのは `with` の後片付けではなく、Python の終了処理で
   `TemporaryDirectory` の `weakref.finalize` が走るため（`PYTHONWARNINGS=always` で
   `ResourceWarning: Implicitly cleaning up <TemporaryDirectory ...>` が出る）。
   handler が書き込み中でも消される。
4. Gradio は uvicorn のシグナル処理を無効にしている（`Server.install_signal_handlers` が空）ので、
   SIGTERM は OS 既定の動作で即終了し、`atexit` も後片付けも走らない。

## 対策: メインスレッドでシグナルを受けて終了処理する（`graceful`）

Gradio 本体には手を入れず、アプリ側だけで次のようにする（`app.py` の `GRACEFUL` 部分）。

1. `demo.launch(prevent_thread_lock=True)` で起動し、メインスレッドは自前のループで待つ。
2. メインスレッドで SIGINT / SIGTERM のハンドラを登録し、受けたら `threading.Event`（`STOP`）を立てるだけにする。
3. handler は書き込みのたびに `STOP` を確認し、立っていれば `gr.Error` を投げて抜ける。
   `with TemporaryDirectory()` と `finally` がそのまま後片付けをする。
4. メインスレッドは、実行中の handler 数が0になるのを待って（上限30秒）から `demo.close()` する。
5. 2回目のシグナルは待たずに `KeyboardInterrupt` でメインを抜ける（従来の2回 Ctrl+C と同じ挙動）。

| 止め方 | handler | 止まるまで | handler の except/finally | 一時ディレクトリ |
|---|---|---|---|---|
| Ctrl+C 1回 | 同期 / async | 約1秒（exit 0） | 実行される（`gr.Error`） | `with` で削除 |
| `kill`（SIGTERM） | 同期 / async | 約1秒（exit 0） | 実行される（`gr.Error`） | `with` で削除 |
| Ctrl+C 2回（0.1秒間隔） | 同期 / async | 約0.7秒 | 実行されない | 終了処理（`weakref.finalize`）で削除 |
| `kill -9`（SIGKILL） | 同期 / async | 即座 | 実行されない | 残る（防げない） |

- 1回目のシグナルから handler が抜けるまでは、確認の間隔（ここでは0.25秒）以内。
  確認を挟めない長いブロッキング処理（1回の巨大な書き込みや外部コマンド待ち）の途中では抜けられないので、
  その処理が終わるまで待つことになる。
- 終了時には handler のスレッドが残っていない（`atexit` 時点のスレッドはメインのみ）。
- 呼び出し側（`gradio_client`）はエラーで終わる。今回の環境では `gr.Error` のメッセージではなく
  `KeyError: 'unexpected_error'` になった（サーバーが直後に閉じるためと思われるが未調査）。
- SIGKILL は捕まえられないので、残った一時ディレクトリは次回起動時に掃除するなど別の手当てが要る。
