# 真浏览器回归（本地原型）

此目录用 Python + Playwright 驱动 Chromium，执行 17 个可重复浏览器用例，覆盖 J00～J11、关闭仍 firing、独立任务模式、键盘焦点、窄屏及匿名记录器导出。测试仅使用虚构数据，不使用真实用户记录；浏览器网络请求被阻断（安装 Playwright 时需要组织批准的依赖来源）。

```bash
python -m pip install -r prototype/uat/browser/requirements.txt
python -m playwright install chromium
python prototype/uat/browser/test_browser.py -v
```

如已安装系统 Chromium，可设置 `CHROMIUM_EXECUTABLE` 为其路径；若需要截图，设置 `UX_ARTIFACT_DIR` 为本地目录。截图只包含合成数据，不要将真实参与者记录加入测试文件。

GitHub Actions 工作流仅测试 prototype 目录变更；以实际 Actions 日志为准。测试成功仅表示对应 Chromium 自动化断言成立，不代表真实参与者的任务完成率、全部浏览器兼容或 WCAG 合规。本地下载源码受阻，但已通过 [GitHub Actions](https://github.com/hutong236/OpsPulse_monitor/actions/runs/50024781836) 在 Ubuntu 24.04 上真实运行 17/17 项用例（7.326s，代码基线 `9b78137`）。首轮 Ubuntu 26.04 不兼容导致浏览器安装失败，已固定运行器版本。
