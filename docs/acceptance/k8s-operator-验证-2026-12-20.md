# DD-07 Operator 适配器验证证据（S8-05，本机 Kiri k3s）

> 状态：实现级验证证据（单节点 k3s v1.37.1，Kiri 运行时）。生产集群实测（DD-T03 生产版）留 #34；RTO ≤ 30min 批准值适用性随生产落地复测。

## 环境

- Kiri k3s 单节点（kubectl --context kiri，API 127.0.0.1:6443）；CRD/RBAC 经 `kubectl apply --dry-run=client` 与集群实际应用验证。
- 验证脚本：`deploy/k8s/verify_k3s.sh`（可重复执行；支持 KUBECTL_BIN/K8S_CONTEXT 覆盖）。
- Operator 以本地进程运行（kubeconfig 解析认证），平台适配器经 kubectl proxy 访问 API。

## 实测结果（2026-12-20）

| 场景 | 结果 |
|---|---|
| 合法 CR 提交 → Operator 写 CM → 回读重算摘要 | APPLIED，CM 注记 fence=1、sha 注记 == 回读重算值 |
| spec 摘要篡改（badsha CR） | MISMATCH（message=spec hash mismatch），不碰 ConfigMap |
| fence 注记漂移（patch 非法值 + 重置 PENDING） | MISMATCH（fence annotation corrupt）→ 恢复注记后 Operator 收敛回 APPLIED fence=2 |
| 二次合法发布 | fence 1→2 递增正确 |

- 集群留证：CR `promconfigwrite-dd07-verify`（APPLIED）/ `promconfigwrite-dd07-verify-badsha`（MISMATCH）；CM 注记 sha 与 data.rules 重算独立核对一致。
- 单元侧：test_k8s_adapter 24 例（含 UNKNOWN 五源：MISMATCH/TIMEOUT/APPLIED 摘要不符/FENCE_DRIFT/MISSING 与传输故障 SERVICE_UNAVAILABLE）全绿。

## 证据声明修正（诚实记录）

- 编码报告曾称"真实适配器端到端（K8sOperatorAdapter 实例直连）含过期 fence/哈希不符负例"——该声明**无法从集群残留复验**（集群 CR 均为 verify 脚本的 kubectl 提交形态，非适配器命名 CR）。修正：真实适配器直连端到端**待复验**（需 kubectl proxy + 适配器实例运行脚本，步骤见 verify_k3s.sh 模式 A 说明）；当前可复验证据 = verify 脚本全链 + 单元 24 例。后续窗口补跑并回填本文件。

## 遗留

- k8s backend 下主配置发布链（publish_integration）受控 503，不在 DD-07 协议面。
- stage_live/restore_live/write_active 直写 CM 需平台侧 CM 权限，RBAC 只覆盖 Operator。
- k8s_token 环境变量明文，生产接 secret 引用；verify 脚本不进 CI。
