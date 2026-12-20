#!/usr/bin/env bash
# DD-07 k3s 真实集成验证脚本。不在 CI 内运行；目标环境为本机 k3s（如 K8S_CONTEXT=kiri）。
#
# 用法:
#   cd /path/to/OpsPulse_monitor && K8S_CONTEXT=kiri bash deploy/k8s/verify_k3s.sh
#   （K8S_CONTEXT 缺省使用 kubectl 当前 context；NAMESPACE 缺省 opspulse；
#     宿主机无 kubectl 时可用 KUBECTL_BIN=/path/to/kubectl 指定二进制路径）
#
# 本地验证方式二选一，本脚本选 A：
#   A) 本地进程跑 operator.py，经 kubectl proxy（回环地址、免 token）访问 API —— 默认；
#   B) 集群内 Deployment（operator-deploy.yaml + in-cluster SA token）—— 需要构建镜像，
#      本脚本不构建镜像，不采用；如需手工验证可自行加载镜像后 apply。
#
# 流程: apply CRD/RBAC -> 起 proxy 与本地 operator -> 提交 CR ->
#       断言 ConfigMap 注记/内容与 CR status -> 篡改注记模拟外部漂移触发 MISMATCH -> 恢复收敛。
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
NS="${NAMESPACE:-opspulse}"
PROXY_PORT="${PROXY_PORT:-18001}"
CLUSTER_ID="${CLUSTER_ID:-00000000-0000-4000-8000-00000000dd07}"
CR_MAIN="promconfigwrite-dd07-verify"
CR_BAD="promconfigwrite-dd07-verify-badsha"
CM_NAME="opspulse-config-${CLUSTER_ID}"
POLL_TRIES="${POLL_TRIES:-30}"

KUBECTL_BIN="${KUBECTL_BIN:-kubectl}"
KUBECTL=("$KUBECTL_BIN")
if [[ -n "${K8S_CONTEXT:-}" ]]; then
  KUBECTL+=("--context" "$K8S_CONTEXT")
fi

PROXY_PID=""
OPERATOR_PID=""
CONTENT_FILE=""
BAD_FILE=""
cleanup() {
  [[ -n "$OPERATOR_PID" ]] && kill "$OPERATOR_PID" 2>/dev/null || true
  [[ -n "$PROXY_PID" ]] && kill "$PROXY_PID" 2>/dev/null || true
  [[ -n "$CONTENT_FILE" ]] && rm -f "$CONTENT_FILE"
  [[ -n "$BAD_FILE" ]] && rm -f "$BAD_FILE"
  echo "--- operator.log 尾部 ---"
  tail -5 /tmp/opspulse-k8s-operator.log 2>/dev/null || true
}
trap cleanup EXIT

step() { printf '\n=== %s ===\n' "$*"; }
fail() { echo "FAIL: $*" >&2; exit 1; }

sha256_of() {
  if command -v sha256sum >/dev/null 2>&1; then
    sha256sum "$1" | cut -d' ' -f1
  else
    shasum -a 256 "$1" | cut -d' ' -f1
  fi
}

cr_state() {
  "${KUBECTL[@]}" get promconfigwrite "$1" -n "$NS" -o jsonpath='{.status.state}' 2>/dev/null || true
}

await_state() {
  local name="$1" want="$2" tries=0
  while (( tries < POLL_TRIES )); do
    if [[ "$(cr_state "$name")" == "$want" ]]; then
      echo "$name -> $want"
      return 0
    fi
    sleep 2
    tries=$((tries + 1))
  done
  return 1
}

step "0/7 前置检查"
command -v "$KUBECTL_BIN" >/dev/null 2>&1 || fail "缺少 kubectl（可用 KUBECTL_BIN 指定二进制路径）"
command -v python3 >/dev/null 2>&1 || fail "缺少 python3（用于断言）"
"${KUBECTL[@]}" cluster-info >/dev/null || fail "kubectl 无法访问集群"
( cd "$ROOT/backend" && uv run python -c "import httpx2" ) || fail "backend venv 缺少 httpx2（uv sync --extra dev）"

step "1/7 namespace / CRD / RBAC"
"${KUBECTL[@]}" get namespace "$NS" >/dev/null 2>&1 || "${KUBECTL[@]}" create namespace "$NS"
"${KUBECTL[@]}" apply -f "$ROOT/deploy/k8s/crd-promconfigwrite.yaml"
"${KUBECTL[@]}" apply -f "$ROOT/deploy/k8s/rbac.yaml"

step "2/7 清理既有验证资源（保证脚本可重复执行）"
"${KUBECTL[@]}" delete promconfigwrite "$CR_MAIN" "$CR_BAD" -n "$NS" --ignore-not-found
"${KUBECTL[@]}" delete configmap "$CM_NAME" -n "$NS" --ignore-not-found

step "3/7 启动 kubectl proxy 与本地 operator（方式 A）"
"${KUBECTL[@]}" proxy --port="$PROXY_PORT" >/tmp/opspulse-k8s-proxy.log 2>&1 &
PROXY_PID=$!
for _ in $(seq 1 20); do
  "${KUBECTL[@]}" --server "http://127.0.0.1:$PROXY_PORT" version >/dev/null 2>&1 && break
  sleep 0.5
done
( cd "$ROOT/backend" && \
  K8S_API_SERVER="http://127.0.0.1:$PROXY_PORT" NAMESPACE="$NS" \
  uv run python -P "$ROOT/deploy/k8s/operator.py" ) >/tmp/opspulse-k8s-operator.log 2>&1 &
OPERATOR_PID=$!
sleep 1

step "4/7 提交合法 CR 并等待 APPLIED"
CONTENT_FILE="$(mktemp)"
BAD_FILE="$(mktemp)"
printf 'groups:\n- name: opspulse_dd07_verify\n  rules:\n  - alert: OpDD07Canary\n    expr: vector(1)\n' > "$CONTENT_FILE"
CONTENT_SHA="$(sha256_of "$CONTENT_FILE")"
{
  echo "apiVersion: opspulse.io/v1"
  echo "kind: PromConfigWrite"
  echo "metadata:"
  echo "  name: $CR_MAIN"
  echo "  namespace: $NS"
  echo "spec:"
  echo "  clusterId: $CLUSTER_ID"
  echo "  sha256: $CONTENT_SHA"
  echo "  content: |"
  sed 's/^/    /' "$CONTENT_FILE"
} | "${KUBECTL[@]}" apply -f -
await_state "$CR_MAIN" "APPLIED" || fail "CR 未在时限内 APPLIED（operator.log 见脚本尾部）"

step "5/7 断言 ConfigMap 与 CR status"
ACTUAL_SHA="$("${KUBECTL[@]}" get promconfigwrite "$CR_MAIN" -n "$NS" -o jsonpath='{.status.appliedSha256}')"
[[ "$ACTUAL_SHA" == "$CONTENT_SHA" ]] || fail "appliedSha256=$ACTUAL_SHA 期望 $CONTENT_SHA"
"${KUBECTL[@]}" get configmap "$CM_NAME" -n "$NS" -o json > /tmp/opspulse-dd07-cm.json
python3 - "$CONTENT_FILE" <<'PY'
import hashlib
import json
import sys

expected = open(sys.argv[1], encoding="utf-8").read()
with open("/tmp/opspulse-dd07-cm.json", encoding="utf-8") as handle:
    cm = json.load(handle)
data = cm.get("data", {})
assert data.get("rules") == expected, "ConfigMap data.rules 与提交内容不一致"
annotations = cm.get("metadata", {}).get("annotations", {})
assert annotations.get("opspulse.io/fence") == "1", f"fence 注记异常: {annotations}"
digest = hashlib.sha256(expected.encode("utf-8")).hexdigest()
assert annotations.get("opspulse.io/sha256") == digest, "sha256 注记异常"
print("ConfigMap data/注记断言通过")
PY

step "6/7 负例一：spec 摘要不符 -> MISMATCH"
printf 'groups:\n- name: tampered\n  rules: []\n' > "$BAD_FILE"
{
  echo "apiVersion: opspulse.io/v1"
  echo "kind: PromConfigWrite"
  echo "metadata:"
  echo "  name: $CR_BAD"
  echo "  namespace: $NS"
  echo "spec:"
  echo "  clusterId: $CLUSTER_ID"
  echo "  sha256: $CONTENT_SHA"
  echo "  content: |"
  sed 's/^/    /' "$BAD_FILE"
} | "${KUBECTL[@]}" apply -f -
await_state "$CR_BAD" "MISMATCH" || fail "坏摘要 CR 未产生 MISMATCH"
BAD_MESSAGE="$("${KUBECTL[@]}" get promconfigwrite "$CR_BAD" -n "$NS" -o jsonpath='{.status.message}')"
[[ "$BAD_MESSAGE" == "spec hash mismatch" ]] || fail "MISMATCH message=$BAD_MESSAGE"
echo "负例一通过：$CR_BAD -> MISMATCH ($BAD_MESSAGE)"

step "7/7 负例二：篡改 fence 注记模拟外部漂移 -> MISMATCH，随后恢复收敛"
"${KUBECTL[@]}" patch configmap "$CM_NAME" -n "$NS" --type=merge \
  -p '{"metadata":{"annotations":{"opspulse.io/fence":"drift"}}}'
"${KUBECTL[@]}" patch promconfigwrite "$CR_MAIN" -n "$NS" --subresource=status --type=merge \
  -p '{"status":{"state":"PENDING"}}'
await_state "$CR_MAIN" "MISMATCH" || fail "注记漂移未触发 MISMATCH"
DRIFT_MESSAGE="$("${KUBECTL[@]}" get promconfigwrite "$CR_MAIN" -n "$NS" -o jsonpath='{.status.message}')"
[[ "$DRIFT_MESSAGE" == "fence annotation corrupt" ]] || fail "漂移 message=$DRIFT_MESSAGE"
echo "负例二通过：外部漂移 -> MISMATCH ($DRIFT_MESSAGE)"
# 恢复：注记写回合法值后 Operator 重新收敛为 APPLIED，fence 在 1 的基础上递增到 2。
"${KUBECTL[@]}" patch configmap "$CM_NAME" -n "$NS" --type=merge \
  -p '{"metadata":{"annotations":{"opspulse.io/fence":"1"}}}'
"${KUBECTL[@]}" patch promconfigwrite "$CR_MAIN" -n "$NS" --subresource=status --type=merge \
  -p '{"status":{"state":"PENDING"}}'
await_state "$CR_MAIN" "APPLIED" || fail "恢复后未重新 APPLIED"
"${KUBECTL[@]}" get configmap "$CM_NAME" -n "$NS" -o json > /tmp/opspulse-dd07-cm.json
FINAL_FENCE="$(python3 -c \
  'import json; cm=json.load(open("/tmp/opspulse-dd07-cm.json")); print(cm["metadata"]["annotations"]["opspulse.io/fence"])')"
[[ "$FINAL_FENCE" == "2" ]] || fail "恢复后 fence=$FINAL_FENCE，期望 2"

echo
echo "=== DD-07 k3s 验证全部通过 ==="
echo "CR: $NS/$CR_MAIN(APPLIED, fence=2), $NS/$CR_BAD(MISMATCH 保留观察)"
echo "清理验证资源: kubectl -n $NS delete promconfigwrite $CR_MAIN $CR_BAD configmap $CM_NAME"
