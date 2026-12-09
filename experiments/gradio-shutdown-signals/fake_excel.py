"""Excel の代役: 渡されたディレクトリにファイルを作って開いたまま待ち続ける。

DispatchEx で起動した Excel と同じく、Python アプリの子として死なない
(別セッションで起動されるので、アプリが SIGKILL されても生き残る)。"""

import os
import sys
import time

with open(os.path.join(sys.argv[1], "~$book.xlsx"), "w") as f:  # Excel のロックファイルに見立てる
    f.write("locked\n")
    f.flush()
    while True:
        time.sleep(1)
