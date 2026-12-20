# S8-05 · #76 DD-07 K8s Operator 配置写入适配器（生产化）

基线 main edebdd7。依据：ADR 登记 §12 批准的 DD-07 语义（e41fdb5）+ D09 Accepted（部署 K8s/Operator，§11）+ 目标环境为本机 Kiri k3s 单节点（v1.37.1，kubectl --context kiri）。

## 批准语义（实现规格）

1. 平台不直接写配置对象：提交 CR `PromConfigWrite`（spec: cluster_id/content/sha256 候选摘要），Operator 持写权落 ConfigMap。
2. Operator 写后**回读实际对象**计算摘要，更新 CR status（state=APPLIED/MISMATCH + applied_sha256 + resourceVersion）。
3. 平台适配器轮询 CR status：applied_sha256 == spec sha256 → 成功；MISMATCH/超时 → **UNKNOWN 阻断发布**（不冒充成功）。
4. 开发 Compose 文件适配器（FileAdapter）不变；本适配器经部署设置选择启用。

## 范围与非目标

- 交付：CRD YAML、Operator 控制器（deploy/k8s/）、RBAC+Deployment YAML、平台 `K8sOperatorAdapter`（与 FileAdapter 同协议面：read_rules_bytes/rules_hash/read_rules_fence/cas_rules/read_active/write_active/stage_live/restore_live）、单元测试（伪造 K8s 后端）+ k3s 集成验证脚本与实测证据（docs/acceptance/k8s-operator-验证-2026-12-20.md）。
- 非目标：不替换 4 处 FileAdapter 实例化的默认选择（settings 增 `prom_config_backend: file|k8s`，默认 file，生产行为不变）；真实供应商外发；多节点集群高可用；Helm 打包。

## 技术要点

1. 零新依赖：K8s REST 用既有 httpx2 + SA token（in-cluster 路径）或 kubeconfig 解析（本地 k3s），不引 kubernetes 官方客户端（供应链最小化）。
2. CRD `opspulse.io_promconfigwrites.yaml` v1；Operator 为 headless python 控制器（deploy/k8s/operator.py，Deployment + RBAC yaml）。
3. 语义映射：fence = ConfigMap 注记 `opspulse.io/fence`（int）；hash = 注记 `opspulse.io/sha256`；cas_rules 先比 fence/hash 再提交 CR；CR 未达 APPLIED 或超时 → AppError(503,"UNKNOWN")。
4. 测试：单元用伪造 K8s 后端类（字典态）覆盖 CAS 命中/FENCE 拒绝/CAS 拒绝/UNKNOWN 阻断/MISMATCH；k3s 实测脚本（可选 pytest 标记 `k8s`，默认跳过）+ 手工验证证据落 acceptance。

## 步骤

Plan → 测试先行（单元）→ 实现（CRD/operator/adapter）→ k3s 实测（CRD apply、operator run、提交写入、篡改 ConfigMap 模拟 MISMATCH、UNKNOWN 阻断）→ 独立评审 → PR → CI → 授权合并 → 证据与 README/DEVELOPMENT 同步。

## 验收

- [ ] 单元测试全绿；k3s 实测全链（含 MISMATCH→UNKNOWN 阻断）留证。
- [ ] FileAdapter 路径回归不变（默认 backend=file）。
- [ ] CI 三 job 通过；Issue 保持开放挂 #25/#7；生产实测 DD-T03 留 #34。

## 复核记录

- 实现由独立编码代理完成（12 文件 +1548/-14，未越计划范围）；本代理逐文件亲验：lint/192 文件全绿、test_k8s_adapter 19 例与回归 38 例全绿、k3s 残留 CR 与集群状态核对一致。
- **独立评审（PR #78 head 32d24d7）结论 changes_requested**：红线 2/3/5/8 PASS（默认行为零变化/并发幂等/兼容/证据真实性——集群 CR 独立核对吻合）；无 P0。
- **P1-1 整改**：UNKNOWN 状态映射断链（release_service:664 只识别 UNKNOWN_BLOCKED，k8s 后端 MISMATCH/超时→FAILED 语义倒退）——抽 `_intake_is_unknown` 接缝归一并加单元测试。
- **P1-2 整改**：K8sOperatorAdapter 默认 verify_tls=False（Bearer token 走不校验信道）——Settings 增 `k8s_verify_tls: bool = True` 工厂透传，与 operator 默认对齐。
- **P2 整改**：①errors 注册 UNKNOWN 文案；②UNKNOWN 三源补测（APPLIED 摘要不符/FENCE_DRIFT/MISSING）+ 真实传输故障 SERVICE_UNAVAILABLE（不可达端口，非伪造层）；③cas_rules hash 注记权威边界注释；④RBAC 移除未用 watch；⑤operator _temp_pem 退出清理；⑥acceptance 证据文档 + README/DEVELOPMENT 同步；⑦`python -P` 与 E501 收尾。
- **声明修正**：编码报告"真实适配器端到端"无法从集群残留复验——acceptance 文件如实修正为待复验，当前证据=verify 脚本全链 + 单元 24 例。
- 整改后复跑：test_k8s_adapter 24 例（19+5）+ default_recipients 11 例全绿；make lint 全绿。遗留：resourceVersion CAS（接线主配置链前必须）、 Operator CR GC、真实适配器直连 e2e 复验——均已记录 acceptance/计划。
