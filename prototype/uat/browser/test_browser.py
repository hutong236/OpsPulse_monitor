"""Browser regression checks for the local OpsPulse UX prototype (synthetic data only).
Run from any directory: python prototype/uat/browser/test_browser.py -v
Set CHROMIUM_EXECUTABLE to use a system Chromium instead of Playwright's browser.
Set UX_ARTIFACT_DIR to retain screenshots on failures and one desktop/mobile sample.
"""
from pathlib import Path
import csv
import os
import unittest
from playwright.sync_api import sync_playwright, expect

ROOT = Path(__file__).resolve().parents[2]
INDEX = (ROOT / "index.html").resolve().as_uri()
RECORDER = (ROOT / "uat" / "记录器.html").resolve().as_uri()
ARTIFACTS = Path(os.environ.get("UX_ARTIFACT_DIR", "ux-browser-artifacts"))

class BrowserUX(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pw = sync_playwright().start()
        executable = os.environ.get("CHROMIUM_EXECUTABLE")
        options = {"headless": True}
        if executable:
            options["executable_path"] = executable
        cls.browser = cls.pw.chromium.launch(**options)

    @classmethod
    def tearDownClass(cls):
        cls.browser.close()
        cls.pw.stop()

    def setUp(self):
        self.context = self.browser.new_context(viewport={"width": 1440, "height": 900}, accept_downloads=True)
        self.context.route("http://**/*", lambda route: route.abort())
        self.context.route("https://**/*", lambda route: route.abort())
        self.page = self.context.new_page()
        self.errors = []
        self.page.on("pageerror", lambda error: self.errors.append(str(error)))
        self.page.set_default_timeout(5000)
        self.page.goto(INDEX)
        expect(self.page.locator("h1")).to_have_text("工作台")

    def tearDown(self):
        # Capture diagnostics using only synthetic prototype content.
        if self.errors or os.environ.get("UX_ARTIFACT_DIR"):
            ARTIFACTS.mkdir(parents=True, exist_ok=True)
            self.page.screenshot(path=str(ARTIFACTS / (self._testMethodName + ".png")), full_page=True)
        self.context.close()
        self.assertEqual(self.errors, [], "Uncaught browser JavaScript exceptions")

    def action(self, value, parent=None):
        root = parent if parent is not None else self.page
        return root.locator(f'[data-act="{value}"]').first

    def click(self, value, parent=None):
        self.action(value, parent).click()

    def role(self, value):
        self.page.locator("#role").select_option(value)

    def go(self, value):
        self.click("go:" + value)

    def metric(self, label):
        return self.page.locator(".metric").filter(has=self.page.locator("span", has_text=label)).first.locator("strong")

    def open_cpu(self):
        self.go("alerts")
        self.page.locator(".eventlink").filter(has_text="数据库 CPU 持续超过 90%").first.click()
        drawer = self.page.get_by_role("dialog", name="告警详情")
        expect(drawer).to_be_visible()
        return drawer

    def sim(self, kind, drawer):
        drawer.locator(f'[data-act^="sim:{kind}:"]').first.click()

    def dismiss(self):
        self.page.keyboard.press("Escape")

    def test_j00_roles_and_scope(self):
        for role in ("duty", "owner"):
            self.role(role)
            self.go("resources")
            expect(self.page.locator(".content")).not_to_contain_text("支付网关")
            expect(self.action("go:integrations")).to_have_count(0)
        self.role("admin")
        self.go("resources")
        expect(self.page.locator(".content")).to_contain_text("支付网关")
        self.role("manager")
        d = self.open_cpu()
        expect(d.get_by_role("button", name="认领", exact=True)).to_be_disabled()
        expect(d.locator('[data-act^="sim:"]')).to_have_count(0)
        self.dismiss()
        self.role("audit")
        expect(self.page.locator("h1")).to_have_text("操作审计")
        expect(self.action("go:dashboard")).to_have_count(0)

    def test_j01_dashboard_and_filter(self):
        expect(self.metric("接入资源")).to_have_text("4")
        expect(self.metric("资源健康率")).to_have_text("25%")
        expect(self.metric("活动告警")).to_have_text("2")
        self.go("resources")
        self.page.locator("#resfilter").select_option("未知")
        expect(self.page.locator("tbody")).to_contain_text("核心交换机")
        expect(self.page.locator("tbody")).not_to_contain_text("MySQL-Production-01")
        self.page.locator("#resfilter").select_option("all")
        self.page.locator("#search").fill("10.10.1.21")
        expect(self.page.locator("tbody")).to_contain_text("MySQL-Production-01")
        expect(self.page.locator("tbody")).not_to_contain_text("核心交换机")

    def test_j02_integration_changed_config_and_tls_retry(self):
        self.role("admin")
        self.go("integrations")
        expect(self.page.locator("#integration-state")).to_contain_text("READY")
        self.page.locator("#endpoint").fill("https://changed.example.invalid")
        expect(self.page.locator("#integration-state")).to_contain_text("未保存变更")
        expect(self.action("int:test")).to_be_disabled()
        self.click("int:register")
        expect(self.page.locator("#integration-state")).to_contain_text("未就绪")
        expect(self.action("int:bind")).to_be_disabled()
        self.click("int:fail")
        expect(self.page.locator(".callout.error")).to_contain_text("TLS_CERT_INVALID")
        for action in ("check", "bind", "target", "publish", "verify", "test"):
            self.click("int:" + action)
        expect(self.page.locator("#integration-state")).to_contain_text("READY")

    def test_j03_preview_publish_failure_success_rollback(self):
        self.role("admin")
        self.go("rules")
        self.page.locator("#threshold").fill("85")
        self.click("rule:preview")
        expect(self.page.locator(".callout pre")).to_contain_text("> 85")
        expect(self.page.locator(".content table")).to_contain_text("> 90")
        self.click("rule:fail")
        expect(self.page.locator("tbody")).to_contain_text("ROLLED_BACK")
        expect(self.page.locator("tbody")).to_contain_text("2 / 1")
        self.go("rules")
        self.page.locator("#threshold").fill("85")
        self.click("rule:success")
        expect(self.page.locator("tbody")).to_contain_text("SUCCEEDED")
        expect(self.page.locator("tbody")).to_contain_text("2 / 2")
        self.page.locator('tr').filter(has_text="SUCCEEDED").locator('[data-act^="rollback:"]').click()
        self.go("rules")
        expect(self.page.locator(".content table")).to_contain_text("> 90")

    def test_j04_dedup_cross_source(self):
        d = self.open_cpu()
        self.sim("repeat", d)
        expect(d.locator(".keyval")).to_contain_text("3")
        self.sim("cross", d)
        self.dismiss()
        expect(self.page.locator(".eventlink").filter(has_text="数据库 CPU 持续超过 90%")).to_have_count(2)

    def test_j05_claim_and_upgrade(self):
        d = self.open_cpu()
        self.click("tick:5", d)
        expect(d).to_contain_text("P1 5分钟")
        d.get_by_role("button", name="认领", exact=True).click()
        expect(d.locator(".legend")).to_contain_text("处理中")
        expect(d.get_by_role("button", name="认领", exact=True)).to_be_disabled()
        d.locator("#note").fill("模拟检查连接数")
        d.locator('[data-act^="note:"]').click()
        expect(d.locator(".timeline")).to_contain_text("模拟检查连接数")

    def test_j06_health_after_recovery(self):
        d = self.open_cpu()
        self.sim("resolve", d)
        expect(d.locator(".legend")).to_contain_text("已恢复")
        self.dismiss()
        self.go("dashboard")
        expect(self.metric("资源健康率")).to_have_text("50%")
        expect(self.metric("待归档")).to_have_text("1")
        d = self.open_cpu()
        d.locator('[data-act^="close:"]').click()
        self.page.locator("#closeDesc").fill("模拟确认")
        self.click("submitclose")
        expect(d.locator(".legend")).to_contain_text("已关闭")
        self.dismiss()
        self.go("dashboard")
        expect(self.metric("待归档")).to_have_text("0")
        expect(self.metric("资源健康率")).to_have_text("50%")

    def test_j06_closed_still_firing_then_new_generation(self):
        d = self.open_cpu()
        d.locator('[data-act^="close:"]').click()
        self.page.locator("#closeReason").select_option("误报")
        self.page.locator("#closeDesc").fill("模拟直接关闭")
        self.click("submitclose")
        expect(d.locator(".legend")).to_contain_text("源仍 firing")
        self.sim("repeat", d)
        self.dismiss()
        self.go("dashboard")
        expect(self.metric("关闭仍 firing")).to_have_text("1")
        expect(self.metric("资源健康率")).to_have_text("25%")
        d = self.open_cpu()
        self.sim("new", d)
        self.dismiss()
        self.go("dashboard")
        expect(self.metric("关闭仍 firing")).to_have_text("0")
        expect(self.metric("活动告警")).to_have_text("2")

    def test_j07_mute_and_maintenance(self):
        self.role("admin")
        d = self.open_cpu()
        d.locator('[data-act^="mute:"]').click()
        expect(d.locator(".legend")).to_contain_text("静默")
        self.click("tick:5", d)
        d.locator('[data-act^="mute:"]').click()
        expect(d).to_contain_text("静默结束仍活动")
        self.dismiss()
        self.go("maintenance")
        self.click("maint:partial")
        expect(self.page.locator("tbody")).to_contain_text("PARTIAL")
        self.page.locator('[data-act^="maint:retry:"]').click()
        expect(self.page.locator("tbody")).to_contain_text("ACTIVE")
        self.page.locator('[data-act^="maint:end:"]').click()
        expect(self.page.locator("tbody")).to_contain_text("ENDED")

    def test_j08_manual_validation_and_node(self):
        self.role("admin")
        self.go("alerts")
        self.click("manual")
        self.page.locator("#manualTitle").fill("模拟节点异常")
        self.page.locator("#manualResource").select_option("R02")
        self.page.locator("#manualNode").select_option("N5")
        self.click("submitmanual")
        expect(self.page.get_by_role("status")).to_contain_text("同一业务范围")
        expect(self.page.locator("#manualTitle")).to_have_value("模拟节点异常")
        self.page.locator("#manualResource").select_option("")
        self.page.locator("#manualNode").select_option("N4")
        self.click("submitmanual")
        d = self.page.get_by_role("dialog", name="告警详情")
        expect(d).to_contain_text("模拟节点异常")
        expect(d).to_contain_text("入口网关")
        d.locator('[data-act^="recover:"]').click()
        expect(d.locator(".legend")).to_contain_text("已恢复")

    def test_j09_topology(self):
        self.role("owner")
        self.go("topology")
        self.click("node:N1")
        expect(self.page.locator(".content")).to_contain_text("节点详情")
        expect(self.page.locator(".content")).to_contain_text("MySQL")
        expect(self.page.locator(".content")).not_to_contain_text("支付网关")
        expect(self.page.locator("svg [data-act='node:N1']")).to_have_count(1)

    def test_j10_report(self):
        self.role("manager")
        self.go("reports")
        self.click("reportfixture")
        expect(self.page.locator(".content")).to_contain_text("66.67%")
        expect(self.page.locator(".content")).to_contain_text("60%")
        expect(self.page.locator(".content")).to_contain_text("166.67% 不作为完成率")
        expect(self.page.locator(".content")).to_contain_text("仅监控管理员可查")

    def test_j11_notifications_and_audit(self):
        self.role("admin")
        self.go("channels")
        self.click("channel:sms")
        self.click("channeltest:sms")
        expect(self.page.locator(".content")).to_contain_text("模拟失败")
        self.go("policies")
        self.click("policycheck")
        expect(self.page.locator(".content")).to_contain_text("策略未就绪")
        self.go("audit")
        expect(self.page.locator("tbody")).to_contain_text("策略预检")
        self.role("duty")
        self.go("inbox")
        expect(self.page.locator(".content")).to_contain_text("Redis")
        self.click("readall")
        expect(self.page.locator(".notice.unread")).to_have_count(0)

    def test_blind_task_mode(self):
        self.page.goto(INDEX + "?participant=1")
        expect(self.page.locator(".journeybar")).to_contain_text("独立任务测试模式")
        expect(self.page.locator("#journey")).to_have_count(0)
        self.role("admin")
        expect(self.page.locator("#journey")).to_have_count(0)
        self.click("participantmode")
        expect(self.page.locator("#journey")).to_be_visible()

    def test_dialog_keyboard_and_focus(self):
        self.go("alerts")
        self.action("manual").focus()
        self.page.keyboard.press("Enter")
        dialog = self.page.get_by_role("dialog", name="新增人工告警")
        expect(dialog).to_be_visible()
        expect(self.page.locator("#manualTitle")).to_be_focused()
        self.assertTrue(self.page.locator(".main").evaluate("(el) => el.inert"))
        self.page.locator('[data-act="submitmanual"]').focus()
        self.page.keyboard.press("Tab")
        self.assertTrue(dialog.evaluate("(el) => el.contains(document.activeElement)"))
        self.page.keyboard.press("Shift+Tab")
        self.assertTrue(dialog.evaluate("(el) => el.contains(document.activeElement)"))
        self.dismiss()
        expect(dialog).to_have_count(0)
        expect(self.action("manual")).to_be_focused()

    def test_mobile_overflow_and_navigation(self):
        self.page.set_viewport_size({"width": 390, "height": 844})
        self.assertLessEqual(self.page.evaluate("document.documentElement.scrollWidth"), 391)
        self.go("alerts")
        self.assertLessEqual(self.page.evaluate("document.documentElement.scrollWidth"), 391)
        d = self.open_cpu()
        expect(d).to_be_visible()
        self.assertLessEqual(self.page.evaluate("document.documentElement.scrollWidth"), 391)

    def test_recorder_empty_and_export(self):
        self.page.goto(RECORDER)
        expect(self.page.locator("#summary")).to_contain_text("N/A")
        expect(self.page.locator("#export")).to_be_disabled()
        self.page.locator("#participant").fill("D01")
        self.page.locator("#environment").fill("Chromium synthetic regression")
        self.page.locator("#task").select_option("J01")
        self.page.locator("#elapsed").fill("120")
        self.page.locator("#seq").select_option("6")
        self.page.locator("#observation").fill("=SUM(1,2)")
        self.page.locator("#record button[type=submit]").click()
        expect(self.page.locator("#summary")).to_contain_text("1/1（100.0%）")
        with self.page.expect_download() as info:
            self.page.locator("#export").click()
        with open(info.value.path(), encoding="utf-8-sig", newline="") as stream:
            rows = list(csv.DictReader(stream))
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["observation"], "'=SUM(1,2)")
        self.assertEqual(rows[0]["participant_id"], "D01")

if __name__ == "__main__":
    unittest.main(verbosity=2)
