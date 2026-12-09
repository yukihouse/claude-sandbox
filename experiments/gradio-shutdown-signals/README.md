# gradio-shutdown-signals

ボタン押下に紐付けた時間のかかる処理（`TemporaryDirectory` 内のファイルに書き込み続ける）の
実行中に、Gradio アプリを Ctrl+C / `kill` / `kill -9` で止めると、その処理がどう終わるかを確かめる。

- `app.py`: 検証用アプリ。handler 全体を `try / except BaseException / finally` で囲み、
  メインスレッドには届いたシグナルを記録する処理（元のハンドラはそのまま呼ぶ）と `atexit` を仕込む。
  ログは毎回 flush + fsync するので SIGKILL でも直前まで残る。
- `GRADIO_GRACEFUL=1` で起動すると、メインスレッドで SIGINT / SIGTERM を受けて終了処理を行う版になる（下の「対策」）。
- `GRADIO_CLEANUP=1` で起動すると、起動時に前回の残りを掃除する（下の「SIGKILL 対策」）。
- `excel_job.py`: Windows 専用。Excel をジョブオブジェクトに入れ、Python と一緒に終了させる（未検証）。
- `stale_cleanup.py`: 起動時の掃除の本体。`fake_excel.py` は Excel の代役。`check_cleanup.py` は掃除の安全面の確認。
- `drive.py`: アプリを起動し、`gradio_client` でボタンを押し、書き込みが約2秒進んだところで
  シグナルを送って、終了後の一時ディレクトリの有無とログを表示する。

## 実行

```bash
uv run python drive.py <sync|async> <sigint|sigint2|sigterm|sigkill|sigkill_restart> <port> [graceful] [cleanup]
# 例: uv run python drive.py sync sigint 7861            ログは logs/ に出る
#     uv run python drive.py sync sigterm 7862 graceful   対策版
#     uv run python drive.py sync sigkill_restart 7863 cleanup   SIGKILL -> 再起動で掃除
uv run python check_cleanup.py   # 掃除の安全面 (Gradio なし)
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
- SIGKILL は捕まえられないので、残った一時ディレクトリは次回起動時に掃除する（次節）。

## SIGKILL 対策: 起動時の掃除（`cleanup`）

Excel のように、一時ディレクトリ内のファイルを開いたまま親より長生きするプロセスがあると、
Windows では単純に消すと `PermissionError` になる。そこで、そのプロセスを止めてから消す。
ただし PID は再利用されるので、PID だけを見て止めると無関係のプロセスを止めかねない。

`stale_cleanup.py` の手順:

1. handler は一時ディレクトリを作ったらすぐ `.owner.json` に持ち主（自分）の pid・起動時刻・名前を書く。
   Excel などを起動したら、その pid・起動時刻・名前も追記する（`register_child`）。
2. 起動時に `grsig_*` を走査し、持ち主の pid が生きていて起動時刻も一致するもの（別インスタンスが使用中）には触らない。
3. 持ち主が居ないものは、記録した子プロセスのうち pid・起動時刻・名前がすべて一致するものだけを止める。
4. 記録の前に強制終了された場合に備え、ディレクトリ内のファイルを開いている許可リスト内のプロセス
   （`EXCEL.EXE` と、この検証用の `fake_excel.py`）も止める。
5. 削除する。`PermissionError` なら0.5秒待って最大10回再試行し、それでも駄目なら次回起動に回す。

結果（Linux。Excel の代わりに、別セッションで起動して `~$book.xlsx` を開いたままにする `fake_excel.py` を使用）:

| シナリオ | 結果 |
|---|---|
| `sigkill_restart cleanup`（同期 / async） | SIGKILL 直後は一時ディレクトリも代役も残る。再起動時に代役を止めて削除（約2秒） |
| `sigterm cleanup graceful` | handler が代役を止めてから `with` で削除（従来どおり） |
| `check_cleanup.py` | 持ち主が生きている: 残す / 記録した子: 止めて削除 / PID 再利用（起動時刻が違う）: 止めずに削除 / 記録漏れの子: 開いているファイルから見つけて止めて削除 / `.owner.json` なし: 残す、の5件すべて期待どおり |

注意:

- Windows（本物の Excel、`PermissionError`、`psutil` の `open_files` が Excel のファイルを見られるか）は未検証。
  Linux では開いているファイルも消せるので、ロック待ちの再試行は通っていない。
- `.owner.json` を書く前に強制終了されたディレクトリは、持ち主が判断できないので残す。
  必要なら「一定時間以上前に作られたものは消す」などの規則を足す。
- Excel を Windows のジョブオブジェクト（`JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE`）に入れておけば、
  親の強制終了と同時に Excel も止まるので、起動時の掃除は削除だけで済む。両方を組み合わせるのがよい（次節）。

## Windows: Excel をジョブオブジェクトに入れる（`excel_job.py`、未検証）

Windows と Excel のある環境で動かしていない。実装だけ置いてある。

- `KILL_ON_JOB_CLOSE` を付けたジョブを、プロセス全体で1つ作ってモジュール変数で持ち続ける。
  Python プロセスがどう終わっても（`taskkill /F` でも）OS がハンドルを閉じ、ジョブ内の Excel が終了させられる。
- `DispatchEx` で起動した Excel は Python の子プロセスではないので、pid を調べて自分でジョブに入れる。
- `excel_app(tmpdir)` は、Excel の pid を `.owner.json` に記録してからジョブに入れる。
  その間に強制終了されて Excel が残っても、起動時の掃除（`stale_cleanup`）が止める。
- 正常に抜けるときは `xl.Quit()` を呼ぶ（ジョブ任せだと強制終了になり、未保存の内容が失われる）。
- COM オブジェクトは作ったスレッドでしか使えない。Gradio の同期 handler はどのワーカースレッドで動くか
  呼び出しごとに変わるので、`with excel_app(...)` は1回の handler 呼び出しの中で完結させる。
- ジョブのハンドルは継承しない設定（セキュリティ属性 `None`）。継承した子プロセスが生きている間はジョブが閉じない。
