# Minikubeの監視環境

研究用Minikubeに、PrometheusとGrafanaを追加する手順。既存の `ndn` 名前空間のPodを、kubeletの `/metrics/cadvisor` から監視する。監視スタックは `monitoring` 名前空間に追加する。チャートはPrometheus Operator用のCRDやRBACも作成する。

元の環境に合わせて、リリース名を `ndn-monitor`、チャートを `kube-prometheus-stack` **96.2.1** に固定する。`values.yaml` では、Spyが各Nodeのホストポート9100で動かしているnode-exporterに加えて、チャートが別のnode-exporterを起動しないようにしている。Alertmanagerもチャートの既定設定で入り、Slack連携は別途設定する。この構成には監視データ用の永続ボリュームがないため、Podを作り直すと履歴やUIで追加した設定が失われ得る。

## 1. WindowsからWSLのHelmに接続設定を渡す

Windows側で、既存のMinikubeと研究環境が起動していることを確認する。WSL版のHelmを使う場合は、次をPowerShellで実行する。

```powershell
kubectl --context minikube get nodes
kubectl --context minikube -n ndn get pods

$minikubeConfig = kubectl --context minikube config view --minify --flatten --raw
if ($LASTEXITCODE -ne 0 -or -not $minikubeConfig) {
    throw 'Minikubeの接続設定を取得できませんでした'
}
$minikubeConfig | wsl -d Ubuntu -- bash -lc 'umask 077; mkdir -p ~/.kube && cat > ~/.kube/minikube-windows.yaml && chmod 600 ~/.kube/minikube-windows.yaml'
```

`--flatten` で証明書などを設定ファイルに埋め込む。認証情報を含むため、ファイルはWSLのホームに置き、Gitには追加しない。Minikubeの再起動後にAPIのアドレスやポートが変わったら、もう一度同期する。

## 2. Helmでインストールする

`k8s-manifest` のルートから `wsl -d Ubuntu` を開き、Ubuntuのシェルで実行する。`--create-namespace` は `monitoring` がない場合だけ作成する。

```bash
export KUBECONFIG="$HOME/.kube/minikube-windows.yaml"
helm version --short
helm list --kube-context minikube --namespace monitoring

helm repo add prometheus-community https://prometheus-community.github.io/helm-charts
helm repo update prometheus-community

helm upgrade --install ndn-monitor prometheus-community/kube-prometheus-stack \
  --version 96.2.1 \
  --kube-context minikube \
  --namespace monitoring --create-namespace \
  --values monitoring/minikube/values.yaml \
  --wait --timeout 10m
```

## 3. Grafanaで確認する

WindowsのPowerShellで状態を確認し、Grafanaへポート転送する。このターミナルを開いたまま、ブラウザで [http://localhost:3000](http://localhost:3000) を開く。

```powershell
kubectl --context minikube -n monitoring get pods,svc
kubectl --context minikube -n monitoring port-forward svc/ndn-monitor-grafana 3000:80
```

既定のユーザー名は `admin`。初回パスワードは、別のPowerShellでGrafanaのSecretから確認する。パスワードは共有ログやGitに残さない。

```powershell
$encoded = kubectl --context minikube -n monitoring get secret ndn-monitor-grafana -o 'jsonpath={.data.admin-password}'
if ($LASTEXITCODE -eq 0 -and $encoded) {
    [Text.Encoding]::UTF8.GetString([Convert]::FromBase64String($encoded))
}
```

**Explore → Prometheus → Code** で次を実行すると、Managerコンテナのメモリworking setをMiBで確認できる。

```promql
container_memory_working_set_bytes{namespace="ndn", container="manager", metrics_path="/metrics/cadvisor"} / 1024^2
```

Function Podが稼働していれば、`POD_NAME` を実際のPod名に置き換えて、`function` と `sidecar` の2系列を表示できる。

```promql
container_memory_working_set_bytes{namespace="ndn", pod="POD_NAME", container=~"function|sidecar", metrics_path="/metrics/cadvisor"} / 1024^2
```

CPUを平均使用コア数で見る場合は、同じPodに対して次を実行する。

```promql
rate(container_cpu_usage_seconds_total{namespace="ndn", pod="POD_NAME", container=~"function|sidecar", metrics_path="/metrics/cadvisor"}[2m])
```
