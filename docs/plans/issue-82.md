# Issue #82 实施计划：前端界面基线对齐（S9-01）

Issue：[#82](https://github.com/hutong236/OpsPulse_monitor/issues/82)。分支：`issue/82-frontend-ui-baseline`（基线 `main` @ `f1d0765303aa51f81a8a7f607e7dc83006baa707`）。PR 正文只使用 `Refs #82`。

本文在编码前落盘。评审与实测记录在实现并重新运行之后回填，不预写通过结果。

## 1. 目标

把 PRD §11、FRS §2.1–2.2/§4.11 与详细设计 06 已规定但前端未落实的界面契约落地，视觉与交互参照 `prototype/index.html`（仅限设计 06 §4 列举的侧栏/顶栏/抽屉/状态文本形态），并闭环 2026-12-20 两轮界面评审的结论：令牌与组件样式层、侧栏布局、确认弹窗与 dialog 焦点管理、分页补齐与统一、URL 状态回写、按 business_timezone 渲染时间、表单 name/autocomplete、表格滚动容器、高风险操作二次确认、告警详情抽屉、人工登记弹窗、告警页状态页签、接入页向导化。

## 2. FR 映射

| 项 | 归属 |
|---|---|
| 主 FR | 无。S9-01 不占 FR，63 项主归属不变 |
| FR-TECH-02 | 不修改路由表；布局重构不改变 §2.1 导航一一对应的事实 |
| 各页面 FR | 不改变任何页面已交付的业务行为语义；仅补齐 UI 契约（确认、分页、状态反馈） |

不调整 `docs/ISSUE_MAP.md` 的 63 项主归属，只在跨阶段联验说明行追加 #82 不计独立 FR。

## 3. 范围

- `frontend/src/styles/`：拆分 `tokens.css`、`base.css`、`components.css`。
- `frontend/index.html`：color-scheme、theme-color。
- `frontend/src/app/AppLayout.vue`：侧栏 + 白色顶栏。
- `frontend/src/views/`、`frontend/src/components/`：状态组件与入口页清理。
- PR2 新增：`components/ConfirmDialog.vue`、`DetailDrawer.vue`、`PaginationBar.vue`、`ToastHost.vue`、`LoadingState.vue`、`StateTag.vue`；`composables/useConfirm.ts`、`useListQuery.ts`、`useUnsavedChanges.ts`、`useAction.ts`；`lib/format.ts`；`stores/ui.ts`。
- PR2/PR3 接入 `frontend/src/domains/` 各页面与 `frontend/tests/`。
- `prototype/index.html`：仅第 2 行 CSS 令牌值（独立提交）。
- 文档：`docs/design/06-前端工程详细设计.md`（视觉参照声明 + 令牌对照表 + 二次确认规则）、`docs/PLAN.md`、`BACKLOG.md`、`docs/ISSUE_MAP.md`、`DEVELOPMENT.md`、`prototype/README.md`、`docs/PROJECT_STATUS.md`。

## 4. 非目标

不改 backend/、API 契约、迁移、错误码。不新增 `/settings/releases` 页面。不做暗色模式、国际化、组件库、图表库、E2E 框架。不迁移原型的身份切换、模拟时钟、模拟器、虚构数据入口。不发送真实通知。不关闭任何 Issue，不宣称任何 FR 验收通过。

## 5. 依据与关键事实

- PRD :557 左侧导航；:559 详情抽屉；:558 强对比色符合无障碍对比度；:560 空/错/无权限文案；:561 刷新 loading 防重复。
- FRS :52 详情抽屉支持 event_id 深链接；:63 分页默认 20 最大 100；§2.2 返回保留搜索分页；§4.11 直接关闭必填原因+说明、审计按人/时间/对象/request_id/结果查询。
- 设计 06 :17–18 组件清单（ConfirmDialog、StateTag、DetailDrawer 等已规划）；:33–34 页面契约（AlertTabs、IntegrationWizard）；:50–52 状态/表单/导航契约；:56 dialog aria-modal、焦点循环、Escape、返回触发按钮。
- 后端已支持、前端未用：分页（users/roles/scopes、integrations、members/timeline/notes）、审计 `request_id` 筛选、接入 `checks[]`/`config_state`。
- 测试契约：`data-*` 选择器与链接 href 被逐字断言；19 条路由路径与顺序被 `identity-ui`/`router.test` 精确断言；`boundaries.test.ts` 禁词与 password 文件白名单。
- 原型令牌核算：49 组中 15 组不达标（14 个需修正令牌 + 焦点环浅色面），修正值已逐项验证达标。

## 6. 步骤

1. PR1 基础层：原型令牌修正 → tokens/base/components 三层样式 → index.html 入口 → AppLayout 侧栏布局 → 视图顺带清理 → layout.test.ts → 全量门禁。
2. PR2 共享组件与全局缺口：六个组件、四个 composable、format 库；接入二次确认、告警详情抽屉、人工登记弹窗、分页、URL 回写、时间格式、表单属性、表格容器 → 全量门禁。
3. PR3 逐页对齐：工作台数字卡、告警页页签、接入向导化，其余页面套用基线；12 个未逐行评审页面补做指南评审 → 全量门禁 + 浏览器走查。

PR2 若差异超过约 1500 行，先停下商量是否再拆分。

## 7. 测试

- 每阶段：`npm run lint && npm run typecheck && npm test && npm run build && npm run check:dist`。
- 新增测试：layout、confirm-dialog、detail-drawer、pagination、list-query、format。
- 现有 24 个测试文件中受影响者同步更新；`data-*` 与 href 契约保留。
- 浏览器验证：UAT 预览（API :8000，`npx vite preview` :4173），1440/1280/390 三档，对比度脚本核验文本 ≥4.5:1、控件边界与焦点环 ≥3:1；合成数据验证翻页与返回保留筛选。

## 8. 风险与回退

| 风险 | 控制 |
|---|---|
| 测试大面积失效 | 保留 data-* 与 href；每阶段先跑全量测试 |
| 抽屉改变路由行为 | 保留路由名与路径；子路由 meta 继承用测试验证 |
| CSP 无 unsafe-inline | 新样式一律走 class；现有 :style 经 CSSOM 写入预期不受影响，无法实测则如实标注 |
| 接入向导依赖真实服务 | mock checks[] 单元测试；真实联验视沙箱可用性，不可用则标注未执行 |
| 原型令牌改动破坏 17 项用例 | CI 只断言文案与 DOM；独立提交可单独回退 |

三个 PR 均纯前端，按相反顺序 `git revert` 即可回退。

## 9. 验收

- 三个 PR 各自 CI 全绿且评审合并。
- 原型令牌提交后 prototype-ux 工作流通过。
- 浏览器走查记录（含对比度脚本输出）回填本文第十节。
- 文档同步完成；Issue #82 保持 open，最终验收前不关闭。

## 10. 实测记录

### PR1（2026-12-20，分支头 ef35a4f）

- 原型令牌修正后本机 Chromium 17 项用例：`python3 prototype/uat/browser/test_browser.py -v`，17/17 OK（5.9s）。
- 前端门禁：`npm run lint` 0 error（AppLayout 本次改动 0 warning；ResourceGroupView/ReportsView 共 33 条 main 既有 warning 未动）、`vue-tsc --noEmit` 通过、`vitest` 25 文件 125 用例全过（含新增 layout.test.ts）、`vite build` 通过、`check:dist` ok。
- 浏览器实测（UAT preview :4173 + API :8000，已登录监控管理员会话）：
  - DOM 结构：侧栏两组导航（运维工作空间 6 项、管理与审计 12 项，操作审计按当前账号权限隐藏）、消息中心计数并入导航项、skip link、顶栏标题/会话/新增告警/刷新/退出，均按预期渲染。
  - 选中态：点击「工作台」后 `.navitem.router-link-active` 命中且 `aria-current="page"`。
  - 对比度（页内脚本，含有效背景合成）：12 项全部达标——侧栏导航 11.41、选中项 8.96、分组标签 5.98、脚注 6.9、未读徽标 8.45、品牌名 14.99、顶栏标题/正文/会话 12.02、新增告警按钮文字 5.91、下拉框边界 3.33。
  - 几何：侧栏 222px 于 x=0，主内容 x=222 宽 972，无横向溢出；顶栏因 flex-wrap 折为两行（预期行为）。
  - 断点：390px 下 app-shell 转单列、侧栏静态全宽、分组标签隐藏、无溢出；1280px 恢复 222px 侧栏。
  - 限制：IAB 截图接口在当前访客窗口持续失败（capture failed for guest），视觉确认以 DOM 快照 + 页内对比度/几何脚本代替；键盘焦点环走查留待后续人工复核。
- 未执行：CI（GitHub Actions）在 PR 打开后观察；nginx CSP 下的内联样式实测（本机无 nginx）。

### PR2a（2026-12-20，同分支顺序提交）

- 新增：`stores/ui.ts`（确认/Toast 状态）、`components/ConfirmDialog.vue`（原生 dialog + showModal，必填字段拦截）、`ToastHost.vue`（role=status）、`LoadingState.vue`、`StateTag.vue`、`composables/useConfirm.ts`、`useAction.ts`、`lib/format.ts`（Intl 时间/数字/百分数，按业务时区缓存 formatter）。
- 接线：8 个视图（规则发布/回滚/对账、接入轮换 token/隔离/停用/发布/测试回执、禁用用户含吊销会话与自身提示、结束维护、删除分组/拓扑图/节点/边、确认恢复、策略启停/测试发送）挂载视图级 `<ConfirmDialog />` 并先确认后执行。设计取舍：ConfirmDialog 由使用方视图挂载而非 AppLayout 全局——`integrations-ui` 等测试独立挂载视图，全局实例会缺失。
- 测试：新增 `confirm-dialog.test.ts`（4 用例：确认/取消/必填/抢占）、`format.test.ts`（3 用例）；7 处既有用例补确认提交步骤。门禁：typecheck 通过、lint 0 error（main 既有 33 条 warning 不变）、vitest 27 文件 132 用例全过、build + check:dist ok。
- 时序说明：`ask()` 必须在 ConfirmDialog 挂载后调用（视图事件路径天然满足）；happy-dom 下 Escape 取消路径不触发（无 requestClose 实现），取消按钮路径已覆盖，Escape 仅在真实浏览器生效。

### PR2b（2026-12-20，分支 issue/82-pr2b-interaction）

- 告警详情抽屉：`/alerts/:eventId` 改为 `/alerts` 子路由（路由名与 meta 保留），新增 `components/DetailDrawer.vue`（原生 dialog + showModal：焦点陷阱/Escape/背景 inert 由浏览器提供）；AlertsView 挂 `<RouterView />`，列表在抽屉下层保持筛选。「返回列表」改为关闭抽屉回列表。
- 人工登记弹窗：ManualAlert 改用 DetailDrawer，触发按钮补 `aria-expanded`；`?manual=1` 深链保持。
- 分页：新增 `components/PaginationBar.vue`（data-action 由 namePrefix 派生，兼容 audit-next 等既有契约）；接入告警/资源/规则/用户/接入集群与 AM/审计（补上一页）。
- URL 同步：`composables/useListQuery.ts`（toRef 绑定 + router.replace 回写）；接入告警（13 字段）、资源（补 environment）、规则（页码）、审计（筛选+页码）。
- 审计页顺带修复既有缺陷：object_id/action_prefix 筛选值此前未随请求发送；补 request_id 筛选（FRS §4.11）；时间范围改 datetime-local。
- 时间格式：全站 toLocaleString 直出替换为 `lib/format` 的 Intl 渲染（19 处）；工作台/报表按响应 business_timezone 转换；告警与审计时间筛选改 datetime-local。
- 表格容器：10 张表包 `tablewrap` 局部滚动；表单 name：约 117 个控件补齐（含既有 SystemSettings 语义名保留）。
- 测试更新：resources/integrations mock URL 匹配适配分页参数；采集时间断言改为 Intl 渲染格式。门禁：typecheck 0 error、lint 0 error 0 warning（--fix 顺带清了 main 既有 33 条格式告警）、vitest 27 文件 132 用例全过、build + check:dist ok。
- 教训记录：批量正则注入 name 属性首次实现用 `[^>]*` 跨行匹配被 `:disabled="a > b"` 表达式截断，且两轮扫描叠加产生重复属性，曾致 15 个测试文件编译失败；已改为逐行注入 + 相邻去重修复。tablewrap 包裹 `v-else` 表格会拆断条件链（HealthView/ReportsView 两处），条件已上移到容器 div。
- 未做（移入 PR3）：详情页成员/时间线/备注三张子表分页；InboxView/WindowsPanel/ConfigView 既有翻页按钮的统一样式。
- 抽屉弹出修复：DetailDrawer 以 open=true 直接挂载时（深链/路由直达）watch 不会触发，补 onMounted 兜底弹出。浏览器实测：路由直达抽屉自动弹出（open 属性 ✓、内容 ✓）、关闭按钮回列表 ✓、URL 回写 ✓；Escape 与背景 inert 为浏览器顶层实现，合成事件无法模拟，留人工键盘走查。

### PR3a（2026-12-20，分支 issue/82-pr3-pages）

- 工作台：摘要卡对齐基线 metric 卡（27px 等宽数字、语义色 ok/warn/danger、副标题说明、hover 边框），保留 data-card/data-field 与链接契约；趋势图零计数不再画 4px 柱（数值标签仍显示）；切换业务范围先清空上一范围摘要。
- 告警中心：新增状态页签（全部/未恢复/需响应/静默活动/待归档/源残留），映射到现有 lifecycle/muted/residual 查询参数，页签不显示计数（后端无分组计数接口），原筛选保留。
- 接入向导：按响应 checks[]（当前 config_epoch）渲染四步核验进度（连通性/映射/发布/采集 up），补齐 mapping/publish/scrape_up 三个核验入口按钮；Query API 有未保存修改时禁用全部核验与发布并显示 callout；状态区 aria-live。
- 详情子表：成员/时间线/备注拆分为独立分页 fetch（page/page_size），各挂 PaginationBar；成员/时间线/备注/最近触发时间统一 Intl 渲染并按业务时区；空态文案补齐。
- 测试更新：接入页连通检查按钮文案断言改为「核验 连通性」。门禁：typecheck 0 error、lint 0 error 0 warning、vitest 27 文件 132 用例全过、build + check:dist ok。

### PR3b（2026-12-20，分支 issue/82-pr3-pages 续）

- 12 个未逐行评审文件（拓扑 4、报表 4、维护窗口、系统配置、运行状态、资源分组）按同一份指南补审，结论：
  - role="alert" 全部位于动态错误节点，合法；无 autofocus/<img>/toLocaleString 残留；tablewrap/name/时间格式已在 PR2b 覆盖。
  - 修复一项：GraphEditor 全部写操作（加节点/加边/删边/删图/保存绑定）补 busy 单飞并禁用按钮，消除双击重复提交。
  - 核验通过项：SystemSettingsView 已有 saving/impactBusy；MaintenanceView 创建走「预览影响→确认创建」两步且带 creating 标记；ReportCards 空态由父级负责；DependencyGraph 图节点键盘可达（tabindex + Enter/Space）；NodeDrawer 为页内 aside 面板（拓扑页布局内嵌，非模态，与告警详情模态抽屉职责不同，维持现状并记录）。
- 门禁：typecheck 0 error、lint 0 error 0 warning、vitest 27 文件 132 用例全过、build + check:dist ok。
- 至此 S9-01 三个阶段 PR 的实现范围全部完成；Issue 保持 open，最终验收前不关闭。

### PR3c（2026-12-20，issue/82-pr3-pages 续）

- 修复 PR2b 扫描遗留的 2 处游离 name 损伤：RulesView 组合条件提示 `<p>` 与 ReportsView 聚合维度 `<select>` 内出现游离文本行（name 注入到已闭合标签后）。已修复并新增全局排查脚本检查（按「name= 行上一行以 > 结尾」模式扫描全 src，仅此 2 处）。
- 页面卡片化（对齐基线 card 容器）：报表四块（统计卡/分桶对账/原因分布/多维下钻/原始投递/下钻）、运行状态（运行摘要卡/死信列表）、系统配置（渠道密钥/影响预览）、拓扑编辑器、维护窗口（预览结果/窗口详情）、资源分组（查询/编辑表单/分组表）、消息中心（列表容器）。全部保留 data-* 契约。
- 门禁：typecheck 0 error、lint 0 error 0 warning、vitest 27 文件 132 用例全过、build + check:dist ok。

## 追加走查整改（issue/82-ui-polish，基线 ec66915）

依赖 #83、#84、#86 已合入，main CI 50613999443 成功。FR-TECH-02、FR-GLOBAL-02 等沿用原映射，63 项主归属不变。4173 实测管理员 18 个入口，1410px 下顶栏高 144px，刷新区受全局 label 网格影响，工作台保留列表圆点，筛选表单受 24rem 限制。修复这些问题和内部说明，保留风险提示及所有鉴权、业务操作。

先补 frontend/tests/layout.test.ts、resources-ui.test.ts，再改 frontend/src/app/AppLayout.vue、components/GlobalRefresh.vue、styles/components.css、views 下登录与入口页、状态组件和各领域表单。沿用 formatDateTime。复核刷新时间来源，避免详情创建时间误作刷新时间。无后端、权限、接口、数据库迁移或并发写入变化。注意窄屏溢出、长标识、抽屉焦点及错误可见性。运行 Vitest、lint、类型检查、构建，4173 逐页复验桌面及窄屏，人工验收仍单列。回退本次前端差异并重新构建即可。

### 追加复核结果

- 在 4173 Vue 预览与本机后端上，管理员 18 项菜单逐页检查，1410px 和 390px 两轮均无整页水平溢出。桌面顶栏由 144px 降至 64px，四个操作控件 offsetTop 均为 14px、高度均为 36px。复核登录、经理五页、刷新及切换间隔、人工登记开关、详情返回。六个测试身份均无操作审计菜单，该页未做有权实测。未执行真实业务提交或通知。
- 浏览器揭示未打开的 dialog 被 flex 样式强制显示，已限定 [open]，复测关闭后宽度为零。独立差异审查指出首页登录入口、刷新时区和登记成功后抽屉重叠，已按会话显示入口、随响应记录时区并在成功后关闭登记；无时区的拓扑使用浏览器时区。登记成功及失败重试由组件测试覆盖。
- frontend 下 npm test 27 文件 132 项通过，npm run typecheck、build、check:dist 通过，npm run lint 0 错误、42 项格式警告。git diff --check 通过。仅本地验证，未替代 CI、人工 UAT 或完整角色验收。

- 后续清理 5 个 Vue 模板的缩进与属性换行，npm run lint -- --max-warnings 0 通过。复跑 132 项通过，退出码 0，本地 shell 与 layout 测试的 Vitest 工作进程退出超时。

### PR #88 测试退出问题

基线 8ae5ee1，CI 50618760250 的 layout.test.ts 退出超时，本地同时复现 shell.test.ts 和 layout.test.ts 的 happy-dom Fetch 中止与进程退出超时。两个用例挂载登录页后未注入 API 客户端，触发实际 CSRF 请求。计划在 frontend/tests/anonymousApp.ts 抽取匿名挂载环境，给两个用例注入隔离的 CSRF 响应，检查请求路径及次数、等待异步完成、卸载组件。探活用例单独初始化会话。不改变运行时代码、API、权限、数据库、测试门槛或超时时间。复跑定向及全量测试，检查 CI 日志中无 AbortError 和 worker 超时。回退本次测试修改即可。

本地复核：定向复跑三次均 3/3 通过；全量 npm test 27 文件、132 项通过，未出现 AbortError 或工作进程退出超时。npm run typecheck、npm run lint -- --max-warnings 0、git diff --check 均通过。

## 首页显示增补（issue/82-home-layout，main 7a9801d）

- #88 已合并，#82 仍开放。依据设计 06 和 FR-TECH-02，优化 Vue 根页面的登录、常用入口和手动服务检查。沿用原导航与色彩，不改业务、FR 归属、原型或全局布局。
- 审查发现 frontend/src/views/ShellView.vue 标题重复、按钮相邻，复查期间保留旧结果。复用 visibleModuleRoutes 过滤工作台、资源监控、告警中心，匿名跳转仍经守卫。认证后无可用入口时提示联系管理员。只用原有 /health/live，保留取消、禁用和失败重试，不自动请求。无依赖、数据库迁移、API 或权限变更。
- 先补 frontend/tests/shell.test.ts，再改上述视图与局部样式。验收匿名跳转、授权过滤、检查状态切换和窄屏换行，运行前端测试、静态检查、构建与浏览器验证。风险为入口越权展示和旧结果误导。回退仅需还原视图与对应测试并重新构建。
- 实测记录：独立审查发现失败后更换按钮会丢失焦点。改为原按钮切换重试，加载时 aria-disabled 配合函数防重。浏览器检查桌面与 390px 手机布局、匿名工作台跳转保留 return_to、已登录入口和本地服务响应 ok。失败重试使用合成响应测试。Node 24.3.0 下 npm test（134 项）、npm run typecheck、npm run lint、npm run build 通过。未验证指定 Node 22 环境及远端 CI，不计人工验收。
