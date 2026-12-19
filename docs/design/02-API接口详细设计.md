# 02 API 接口详细设计

> V1.0 候选契约，基线 main @ f6329d7142ce8724443978d207f96bc53a4453dd。REST/JSON，FastAPI/Pydantic + OpenAPI 3.1；尚未实现。本文给出接口操作、请求字段、响应模型、授权及失败语义；S0起按Sprint生成并验证机器可读OpenAPI，不把此文档当作已生成或可调用的服务接口。

## 1. 公共协议

路径统一 /api/v1（健康探针除外）。HTTPS；同域Session Cookie + CSRF（详见07）。时间 RFC3339 UTC，ID UUID字符串，枚举大写；用户显示中文由前端转换。所有请求 schema 严格校验，未知字段默认拒绝（AM扩展字段除外）；长度/范围候选见各领域。服务端产生 request_id，响应 X-Request-ID。普通成功 200，创建 201，异步任务202，删除/退出204。响应不包裹无意义 success=true。列表 {items,total,page,page_size,as_of,business_timezone}；默认20最大100，按唯一稳定排序；raw游标 {items,next_cursor,as_of}，游标含时间/id、筛选摘要并签名，不能绕过权限。报表同一次请求数据库一致快照，as_of为观察时间而非历史快照令牌。

写请求 expected_version（动作/POST JSON）或 If-Match（PATCH/DELETE/PUT，值为资源version）；缺失要求的前置条件428，冲突409且仅返回已授权的最新对象版本。POST人工、发布、维护、重放、重试支持/要求 Idempotency-Key（下表I）；键绑定actor+operation+规范请求摘要，重复同请求返回原结果，异摘要409，服务端保存最小响应，24h候选；业务永久唯一键独立于HTTP幂等有效期。异步响应 JobAccepted={job_id,status,status_url,object_id?}，GET /jobs/{id} 查授权任务状态，轮询不得改变状态。所有对象以scope+动作校验，未知/不可见404；显式越权范围403；调用者身份从session，不接受任意actor_id。

~~~json
{"code":"VERSION_CONFLICT","message":"事件已更新，请刷新后重试","request_id":"6d83a650-fac2-4b73-a069-ad74fe3d0a99","details":{"current_version":4}}
~~~

| HTTP | code示例 | 处理 |
|---|---|---|
| 400/422 | MALFORMED_JSON / VALIDATION_ERROR / CROSS_SCOPE_ASSOCIATION | 字段级 errors[{field,reason}]，保留表单 |
| 401 | AUTH_REQUIRED / INVALID_CREDENTIAL | 登录或机器凭证拒绝 |
| 403 | FORBIDDEN / CSRF_INVALID | 不泄漏无权对象 |
| 404 | NOT_FOUND | 不区分不存在与不可见 |
| 409 | VERSION_CONFLICT / INVALID_STATE / PREVIEW_EXPIRED / CONFIG_DRIFT / IDEMPOTENCY_CONFLICT | 刷新/重预览/核验，不自动覆盖 |
| 413/428/429 | PAYLOAD_TOO_LARGE / PRECONDITION_REQUIRED / RATE_LIMITED | 明确限制、Retry-After（适用） |
| 502/503/504 | UPSTREAM_ERROR / SERVICE_UNAVAILABLE / UPSTREAM_TIMEOUT | 真实故障，不返回假成功；指标部分失败有状态 |

## 2. 请求响应模型字典

记法：?可空或可选（具体必填按操作）；ID UUID；S字符串；T时间；B布尔；N整数；L列表；Map字符串键值；字段名称统一 snake_case。所有输出仅授权字段；不返回明文凭证、密码、token摘要。各模型的领域字段、状态枚举与01一致。

| 模型 | 核心字段 |
|---|---|
| Principal | user_id,display_name,role_codes[],grants[{permission,scope_id}],global_permissions[],landing_route,auth_epoch,csrf_token（会话初始化/登录专用） |
| User/Role | id,username,display_name,enabled,version,role_ids[]；Role(id,code,name,permission_codes[],scope_ids[],version) |
| Resource | id,scope_id,name,type,ip?,owner_id?,environment,enabled,version,health{status,observed_at,freshness,reason,last_good_metrics} |
| ResourceWrite | scope_id,name,type,ip?,owner_id?,environment,enabled；PATCH不允许直接迁移scope |
| ResourceGroup | id,scope_id,name,resource_ids[],version |
| Integration | id,kind,logical_source_id?,name,endpoint,credential_ref?（脱敏）,adapter_type?,config_epoch,ready_epoch?,status,checks[],version |
| IntegrationWrite | name,endpoint,credential_ref?,logical_source_id?（Prom创建）,adapter_type?,config_locator_ref?,scope_ids[]；AM另机器凭证轮换专用操作 |
| CheckResult | epoch,step,ok,error_code?,detail?,checked_at,observed_state? |
| Target | id,resource_id,scope_id,prom_id,job,instance,selector,critical,scrape_interval_seconds,enabled,version |
| MetricSeries | resource_id,metric,unit,series[{labels,points[[timestamp,value|null]]}],observed_at,freshness,error_code?,last_good? |
| Rule | id,scope_id,name,stable_alertname,latest_version,desired_version_id?,applied_versions[{prom_id,version_id?}],version |
| RuleDraft | scope_id,name,target_prom_ids[],resource_ids[]/selector,mode THRESHOLD/PROMQL,metric?,operator?,threshold?,expr?,for_seconds,severity,labels,annotations,aggregation_label?,enabled |
| RulePreview | canonical_expr,matched_resource_count,matched_target_count,samples[],sample_state,normalized_diff,warnings[],preview_hash,expires_at,config_revisions[] |
| Release/TargetResult | id,kind,state,created_at,targets[{prom_id,desired_revision,applied_revision?,artifact_hash,previous_revision?,state,error_code?,verified_at?}] |
| Alert | id,scope_id,source_type,title,resource_id?,node_ids[],severity,created_severity,lifecycle_status,notification_muted,source_residual,owner_id?,assignee_id?,created_at,claimed_at?,resolved_at?,closed_at?,last_firing_at?,repeat_count,close_reason?,version |
| AlertDetail | Alert + description?,members[],annotations,rule_snapshot?（immutable version_id,expr,for_seconds,labels）,mapping_state,source_check_state |
| Member | id,source_key,fingerprint_or_identity,starts_at,source_state,last_received_at,resolved_at?,rule_version_id?（授权后） |
| Timeline | event_id,seq,action,actor_type,actor_display?,occurred_at,metadata（脱敏） |
| ManualInput | title 1..256,severity,resource_id?,node_ids[],description? 0..4096；至少资源/节点之一、同域 |
| Notification | id,event_id,stage,channel_kind,recipient_display,status,scheduled_at,attempt_count,last_error?,provider_ref_masked?,sent_at? |
| Contact/OncallGroup/Channel | id,scope_id?,user_id?,name,endpoint_refs?,enabled,version；组members[{contact_id,duty_role}]；渠道kind,credential_ref_masked,verified_epoch,config_epoch |
| Policy | id,scope_id?（默认null）,enabled,version,active_version,stage_routes[],recovery_enabled,validation_status |
| NotificationWindow | id,scope_id,starts_at,ends_at,matchers,enabled,version（仅通知，不含AM状态） |
| MaintenanceWindow | id,scope_id,starts_at,ends_at,matcher,state,targets[{am_id,silence_id?,desired_state,applied_state,error_code?}],version |
| Topology | id,scope_id,name,version,nodes[{id,name,type,health,layout,resource_ids[],version}],edges[{id,from_node_id,to_node_id,affected,version}] |
| Summary | as_of,business_timezone,resource_total,health_rate|null,health_counts,active_total,muted_active,actionable_active,pending_archive,closed_source_active,trend[],risk_resources[],latest_alerts[] |
| Report | window_start,window_end,as_of,timezone,created_count,closed_throughput,cohort_closed,completion_rate|null,raw_firing_count,new_event_raw_count,compression_rate|null,raw_pending,raw_dead_letter,settled,avg_response_seconds|null,high_severity_rate|null,avg_recovery_seconds|null,recovery{avg_seconds|null,sample_count},close_reasons[{reason,count}],breakdowns[] |
| Audit | id,actor_display?,actor_type,action,object_type,object_id?,scope_id?,result,request_id,occurred_at,before?,after?（脱敏） |
| Job | id,type,object_id,status,attempt,available_at,started_at?,finished_at?,error_code?,detail?,version |

比例API使用0～1十进制数或null，前端显示百分比；整数计数为非负数，未统计/无样本不得返回假零。raw压缩率 pending/dead_letter 分桶另列，未结算需明显提示且允许重新计算；历史接收归属不随重新绑定更改。

## 3. 逐操作路由表

表内请求字段省略路径参数；Q=查询参数；V=版本前置；I=幂等键；R/W表示具体权限见07；表中分号分隔的方法共享路径但分别鉴权、校验；返回数组均采用分页模型（明确整体图/摘要除外）。配置管理权限需对象范围和全局委派权；普通用户无raw权限。

| 方法及路径（相对 /api/v1） | 请求 | 成功响应 | 权限 / 关键失败 |
|---|---|---|---|
| GET /auth/csrf | 无 | 200 {csrf_token} | 登录前短时会话、Origin |
| POST /auth/login | username,password,csrf_token | 200 Principal+Set-Cookie | 401通用错误/429 |
| POST /auth/logout | CSRF | 204 | 会话撤销 |
| GET /auth/me | 无 | 200 Principal | 401 |
| GET; POST /admin/users | Q search,enabled；username,display_name,password,role_ids[] | 200 page<User>；201 User | user.manage；重复409 |
| GET; PATCH /admin/users/{id} | V display_name,enabled? | 200 User | user.manage；禁止提权 |
| PUT /admin/users/{id}/roles | V role_ids[] | 200 User | role.manage+grantable；auth_epoch变更 |
| POST /admin/users/{id}/disable | V reason | 200 User | user.manage；禁用撤销会话 |
| GET; POST /admin/roles | Q search；code,name,permission_codes[],scope_ids[] | 200 page<Role>；201 Role | role.manage；系统角色保护 |
| GET; PATCH /admin/roles/{id} | V name,permission_codes[] | 200 Role | role.manage；越权403 |
| PUT /admin/roles/{id}/scopes | V scope_ids[] | 200 Role | role.manage；原子重授范围 |
| GET; POST /admin/scopes | Q search；code,name | 200 page<Scope>；201 Scope | role.manage+全局委派；不暴露隔离域给普通角色 |
| PATCH /admin/scopes/{id} | V name,enabled | 200 Scope | role.manage+全局委派；禁止禁用仍有活动引用的scope，隔离域不可改 |
| GET; POST /resources | Q scope_id,search,status,environment,group_id；ResourceWrite | 200 page<Resource>；201 Resource | resource.read/manage；映射冲突409 |
| GET; PATCH; DELETE /resources/{id} | V ResourceWrite部分字段；V | 200 Resource；204 | resource.read/manage；活动引用409 |
| GET; POST /resource-groups | Q scope_id,search；scope_id,name,resource_ids[] | 200 page<ResourceGroup>；201 ResourceGroup | resource.read/manage；同域约束 |
| GET; PATCH; DELETE /resource-groups/{id} | V name,resource_ids[]；V | 200 ResourceGroup；204 | resource.read/manage；引用409 |
| GET /resources/{id}/metrics | Q metric,start?,end?,step?,mode=instant/range | 200 MetricSeries | resource.read；模板、预算；超限422 |
| GET; POST /integrations/prometheus | Q scope_id,status；IntegrationWrite | 200 page<Integration>；201 Integration | integration.manage |
| GET; POST /integrations/alertmanager | 同上，AM字段 | 200 page<Integration>；201 Integration | integration.manage |
| GET; PATCH /integrations/{kind}/{id} | kind只允许prometheus/alertmanager；V IntegrationWrite部分字段 | 200 Integration | integration.manage；epoch++ |
| POST /integrations/{kind}/{id}/check | expected_epoch,step=connectivity | 200 CheckResult或202 JobAccepted | integration.manage；不修改目标 |
| POST /integrations/alertmanager/{id}/rotate-token | V overlap_seconds,reason | 200 {token_once,expires_old_at} | 专项全局权限；一次返回、不日志 |
| GET; POST /integrations/prometheus/{id}/targets | Q scope_id；Target去id/version | 200 page<Target>；201 Target | integration.manage；唯一映射409 |
| PATCH; DELETE /integrations/prometheus/{id}/targets/{target_id} | V Target部分字段；V | 200 Target；204 | integration.manage；epoch失效 |
| PUT /integrations/prometheus/{id}/alertmanagers | V am_ids[] | 200 Integration | integration.manage；全部授权 |
| POST /integrations/prometheus/{id}/mapping-preview | expected_epoch,selector,resource_ids[] | 200 {matches,conflicts,preview_hash} | integration.manage；冲突禁止发布 |
| POST /integrations/prometheus/{id}/validate | expected_epoch | 200 CheckResult | integration.manage |
| POST /integrations/prometheus/{id}/publish | I expected_epoch,expected_revision,preview_hash | 202 JobAccepted | integration.manage+release.manage |
| GET /integrations/alertmanager/{id}/config-template | 无 | 200 {yaml_template,required_refs,warnings} | integration.manage；秘密仅占位 |
| POST /integrations/alertmanager/{id}/test | I expected_epoch,prom_id,target_id | 202 JobAccepted | integration.manage；沙箱测试标识 |
| POST /integrations/alertmanager/{am_id}/webhook | Bearer；AM v4 payload | 202 {batch_id,accepted_count,truncated_count} | webhook.ingest；401/413/422/503 |
| GET /integrations/unbound | Q source_key,reason,cursor | 200 cursor<UnboundItem> | raw.unbound.read |
| POST /integrations/unbound/{id}/bind | I V resource_id,source_id,reason | 202 JobAccepted | unbound.bind；历史归属不变 |
| GET; POST /rules | Q scope_id,enabled,search；RuleDraft | 200 page<Rule>；201 Rule | rule.manage；创建草稿 |
| GET; PATCH /rules/{id} | V RuleDraft部分字段 | 200 Rule | rule.manage；新不可变版本 |
| GET /rules/{id}/versions/{version_id} | 无 | 200 RuleVersion | rule.manage；历史快照 |
| POST /rules/preview | RuleDraft | 200 RulePreview | rule.manage；NO_DATA warning |
| POST /rules/{id}/validate | version_id,preview_hash | 200 CheckResult | rule.manage |
| POST /rules/{id}/publish | I V version_id,preview_hash,expected_config_revisions[] | 202 JobAccepted | rule.manage+release.manage |
| GET /releases | Q scope_id,state,prom_id,page | 200 page<Release> | release.manage |
| GET /releases/{id} | 无 | 200 Release | release.manage；全目标授权 |
| POST /releases/{id}/retry | I V prom_ids[],expected_revisions[],reason | 202 JobAccepted | release.manage；UNKNOWN先核验 |
| POST /releases/{id}/rollback | I V prom_ids[],expected_revisions[],reason | 202 JobAccepted | release.manage；新release |
| GET /alerts | Q scope_id,search,severity,lifecycle,muted,residual,resource_id,node_id,created_from/to,closed_from/to,quick_filter | 200 page<Alert> | alert.read；统一过滤 |
| GET /alerts/{id} | 无 | 200 AlertDetail | alert.read |
| GET /alerts/{id}/timeline | Q page,page_size | 200 page<Timeline> | alert.read；seq稳定 |
| GET /alerts/{id}/members | Q page,page_size | 200 page<Member> | alert.read；标签脱敏 |
| GET /alerts/{id}/notifications | Q page,page_size | 200 page<Notification> | alert.read；敏感接收人脱敏 |
| POST /alerts/manual | I ManualInput | 201 AlertDetail | alert.manual；跨域/无目标422 |
| POST /alerts/{id}/claim | V expected_version | 200 Alert | alert.claim；冲突409 |
| POST /alerts/{id}/recover | V expected_version,description? | 200 Alert | alert.recover；源仍活动409 |
| POST /alerts/{id}/close | V expected_version,reason,description? | 200 Alert | alert.close；活动说明必填 |
| POST /alerts/{id}/notes | V expected_version,text | 201 Timeline | alert.note |
| POST /alerts/{id}/assign | V expected_version,assignee_id,reason? | 200 Alert | alert.assign；非认领 |
| POST /alerts/{id}/handover | V expected_version,owner_id,reason | 200 Alert | alert.handover；保留claimed_at |
| POST /alerts/{id}/source-check | I expected_version | 202 JobAccepted | source.check；无数据不恢复 |
| GET; POST /contacts | Q scope_id,search；scope_id,user_id,endpoint_refs,enabled | 200 page<Contact>；201 Contact | contact.manage |
| GET; PATCH; DELETE /contacts/{id} | V 可变字段；V | 200 Contact；204 | contact.manage；引用409 |
| GET; POST /oncall-groups | Q scope_id；scope_id,name | 200 page<OncallGroup>；201 OncallGroup | contact.manage |
| GET; PATCH; DELETE /oncall-groups/{id} | V name；V | 200 OncallGroup；204 | contact.manage |
| PUT /oncall-groups/{id}/members | V members[{contact_id,duty_role}] | 200 OncallGroup | contact.manage；全量替换同域 |
| GET; POST /channels | Q kind,enabled；kind,name,credential_ref,endpoint_ref,enabled | 200 page<Channel>；201 Channel | channel.manage |
| GET; PATCH; DELETE /channels/{id} | V 可变字段；V | 200 Channel；204 | channel.manage；配置epoch失效 |
| POST /channels/{kind}/test | I expected_epoch,test_contact_id | 202 JobAccepted | channel.manage；标TEST；kind 不存在 404，epoch 不符 409 |
| GET; POST /notification-policies | Q scope_id；scope_id?,stage_routes[],recovery_enabled,enabled=false | 200 page<Policy>；201 Policy | policy.manage；默认全局授权 |
| GET; PATCH; DELETE /notification-policies/{id} | V stage_routes,recovery_enabled,enabled；V | 200 Policy；204 | policy.manage；启用前预检 |
| POST /notification-policies/{id}/validate | V expected_version | 200 CheckResult | policy.manage；冲突/缺渠道 |
| GET /notification-jobs | Q scope_id,event_id,status,stage | 200 page<Notification> | notification.retry/reconcile授权 |
| POST /notification-jobs/{id}/retry | I V reason | 202 JobAccepted | notification.retry；SENT禁止 |
| POST /notification-jobs/{id}/reconcile | I V outcome,evidence_ref,reason | 200 Notification | notification.reconcile；UNKNOWN专用 |
| GET; POST /notification-windows | Q scope_id,active；I scope_id,starts_at,ends_at,matchers | 200 page<NotificationWindow>；201 NotificationWindow | policy.manage；同域、合法时段 |
| GET; PATCH; DELETE /notification-windows/{id} | V starts_at,ends_at,matchers,enabled；V | 200 NotificationWindow；204 | policy.manage；删除为停用并对账区间 |
| GET /inbox | Q unread,page,page_size | 200 {items,total,unread_count,...page} | inbox.read；本人 |
| PATCH /inbox/{id}/read | read=true | 200 {id,read_at} | inbox.mark_read；天然幂等 |
| GET; POST /maintenance-windows | Q scope_id,state；I preview_hash,scope_id,starts_at,ends_at,matcher,am_ids[] | 200 page<MaintenanceWindow>；202 JobAccepted | maintenance.manage |
| POST /maintenance-windows/preview | scope_id,starts_at,ends_at,resource_ids[]/group_id | 200 {matcher,am_ids,resource_count,warnings,preview_hash,expires_at} | maintenance.manage |
| GET /maintenance-windows/{id} | 无 | 200 MaintenanceWindow | maintenance.manage |
| POST /maintenance-windows/{id}/retry | I V am_ids[],reason | 202 JobAccepted | maintenance.manage |
| POST /maintenance-windows/{id}/end | I V reason | 202 JobAccepted | maintenance.manage |
| GET; POST /topologies | Q scope_id；scope_id,name | 200 page<TopologySummary>；201 Topology | topology.read/manage |
| GET; PATCH; DELETE /topologies/{id} | V name；V | 200 Topology；204 | topology.read/manage |
| GET; POST /topologies/{id}/nodes | Q page；name,type,layout | 200 page<Node>；201 Node | topology.read/manage |
| GET; PATCH; DELETE /topologies/{id}/nodes/{node_id} | V name,type,layout；V | 200 Node；204 | topology.read/manage；活动引用409 |
| GET; POST /topologies/{id}/edges | Q page；from_node_id,to_node_id | 200 page<Edge>；201 Edge | topology.read/manage；同图同域 |
| PATCH; DELETE /topologies/{id}/edges/{edge_id} | V from_node_id,to_node_id；V | 200 Edge；204 | topology.manage |
| PUT /topologies/{id}/nodes/{node_id}/resources | V resource_ids[] | 200 Node | topology.manage；复合域校验 |
| GET /dashboard/summary | Q scope_id | 200 Summary | dashboard.read |
| GET /reports/alerts | Q scope_id,start,end,severity,resource_id,group_by | 200 Report | report.read；预算及范围 |
| GET /reports/alerts/drilldown | Q scope_id,start,end,metric,filters,reason,page | 200 page<Alert> | report.read+alert.read；同口径 |
| GET /reports/raw-deliveries | Q scope_id,start,end,bucket,cursor | 200 cursor<RawSummary> | raw.read；receipt_scope鉴权 |
| GET /jobs/{id} | 无 | 200 Job | 按原任务动作及scope验证 |
| GET /admin/health | Q integration_id? | 200 {queue_lag,dead_letters,integrations,notification_failures,drift,worker_heartbeat} | health.read |
| GET /admin/dead-letters | Q type,scope_id,cursor | 200 cursor<DeadLetter> | job.replay范围 |
| POST /admin/dead-letters/{id}/replay | I V reason | 202 JobAccepted | job.replay；沿用raw_id |
| GET; PATCH /admin/settings | V settings patch | 200 {settings,version,evaluation,retention,channel_secrets} | settings.manage；禁止明文秘密 |
| GET /admin/settings/impact | Q low_health_threshold,retention_days（缺省取当前值） | 200 {low_health,retention} | settings.manage；影响预览只读 |
| GET /admin/audit-logs | Q scope_id,actor,action,object,request_id,result,start,end,page | 200 page<Audit> | audit.read；脱敏 |
| GET /admin/logs | Q component,level,request_id,start,end,cursor | 200 cursor<LogEntry> | health.read；脱敏 |

GET /health/live、/health/ready 在业务前缀之外，最小响应；ready DB或schema故障503；/metrics运维私网访问。新增辅助路径（csrf/scopes/job查询/通知窗口/token轮换/版本详情等）是总体设计接口的实现细化，不新增FR；其权限/生命周期按领域评审。

## 4. 核心交互示例与一致性

~~~jsonc
// POST /alerts/{id}/claim
{"expected_version":3}
// 200 (节选)
{"id":"6d83a650-fac2-4b73-a069-ad74fe3d0a99","lifecycle_status":"PROCESSING","owner_id":"e41cb20b-c2e2-4f23-ac0e-65b4b6210192","claimed_at":"2026-12-17T02:05:00Z","version":4}
~~~

~~~jsonc
// POST /alerts/manual (Idempotency-Key required)
{"title":"入口网关巡检异常","severity":"P2","resource_id":null,"node_ids":["e41cb20b-c2e2-4f23-ac0e-65b4b6210192"],"description":"模拟场景"}
~~~

~~~jsonc
// GET /dashboard/summary (节选，构造数据)
{"as_of":"2026-12-17T02:10:00Z","business_timezone":"Asia/Shanghai","resource_total":4,"health_rate":0.5,"active_total":1,"muted_active":0,"actionable_active":1,"pending_archive":1,"closed_source_active":0}
~~~

~~~
quick_filter=active       => lifecycle IN (FIRING,PROCESSING)
quick_filter=muted        => active AND notification_muted
quick_filter=actionable   => active AND NOT notification_muted
quick_filter=pending      => lifecycle=RECOVERED
quick_filter=residual     => lifecycle=CLOSED AND EXISTS current ACTIVE member
~~~

快捷筛选与显式参数冲突422，不产生不一致总数。工作台跳告警/资源页使用相同scope、筛选参数；跨请求数据变化可提示刷新，不承诺任意历史重放。历史规则版本按成员快照返回；未找到可信版本返回null及reason。AM v4示例与事务规则详见03。接口测试覆盖schema、错误、认证、CSRF、越权、分页、版本冲突、幂等、异步状态和真实外部依赖；OpenAPI机器文件/生成TS类型与契约测试为S0～各Sprint交付门槛（当前仅详细文字契约，不声称已生成）。
