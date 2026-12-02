# メモリ負荷と配置先の比較

`kubectl` がクラスタに接続できる環境で、Python 3 と PyYAML（`python3 -m pip install PyYAML`）を用意し、リポジトリのルートから実行する。

以下の手順を、`--target` のメモリ量を変えて繰り返す（例：4、5、4.5、3GiB）。

1. 負荷を開始し、各ノードの空きメモリが目標付近になるまでログを確認する。

   ```sh
   python3 benchmark/memory-placement/benchmark.py start --nodes kube2 kube3 kube4 kube5 --target 4.5
   kubectl -n ndn logs -l benchmark=memory-placement --all-containers --prefix --tail=5
   ```

2. 目標付近に達してから7秒待ち、関数を登録して配置先を確認する。

   ```sh
   python3 benchmark/memory-placement/benchmark.py register --memory low --function-name benchmark_memory_low --node kube4
   python3 benchmark/memory-placement/benchmark.py register --memory high --function-name benchmark_memory_high --node kube4
   kubectl -n ndn logs deployment/manager-deployment --since=10m | grep 'Selected node'
   kubectl -n ndn get pods -o wide
   ```

   2回目以降は、各 `register` コマンドに `--delete-first` を付けて再登録する。条件ごとに登録順を入れ替える。

3. 負荷を停止し、メモリの回復とノードの状態を確認する。

   ```sh
   python3 benchmark/memory-placement/benchmark.py stop
   kubectl get nodes
   ```

4. 次のメモリ量で手順1から繰り返す。すべての条件が終わったら登録用 Job を削除する。

   ```sh
   kubectl -n ndn delete jobs -l benchmark=memory-placement-register
   ```

負荷 Job の自動停止期限は既定で15分。`--deadline` で秒数、`--max-alloc` で各 Pod のメモリ確保上限（MiB）を変更できる。登録した関数は実験終了後も残る。
