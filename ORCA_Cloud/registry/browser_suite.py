"""Optional end-to-end smoke test with installed Edge and Playwright."""
from datetime import date, timedelta

from django.contrib.staticfiles.testing import StaticLiveServerTestCase
from playwright.sync_api import sync_playwright, expect

from .models import User


class BrowserFlow(StaticLiveServerTestCase):
    def test_event(self):
        password = "Temporary-local-fixture!927"
        User.objects.create_superuser("admin@example.org", password)
        with sync_playwright() as pw:
            browser = pw.chromium.launch(channel="msedge", headless=True)

            def account(role, mobile=False):
                page = browser.new_page(viewport={"width":390 if mobile else 1280, "height":850})
                page.set_default_timeout(4000)
                page.goto(self.live_server_url + "/")
                self.assertTrue(page.evaluate("getComputedStyle(document.querySelector('nav')).display==='flex'"))
                expect(page.locator("body")).to_have_css("background-color", "rgb(16, 20, 25)")
                expect(page.locator(".brand img")).to_have_css("height", "42px")
                expect(page.locator(".launch")).to_have_css("display", "grid")
                self.assertTrue(page.locator(".brand img").evaluate("img => img.naturalWidth > 0"))
                self.assertTrue(page.evaluate("async () => (await document.fonts.load('italic 24px Field')).length > 0"))
                self.assertTrue(page.evaluate("document.documentElement.scrollWidth <= innerWidth"))
                expect(page.locator("nav [aria-current=page]")).to_have_text("ORCA")
                expect(page.locator(".launch > *")).to_have_text(
                    ["Teams", "Events", "Solo", "Create event", "My teams/events"])
                expect(page.locator(".launch button")).to_be_disabled()
                page.locator(".launch").get_by_text("Events", exact=True).click()
                expect(page.locator(".map-placeholder")).to_be_visible()
                expect(page.locator("nav [aria-current=page]")).to_have_text("Events")
                self.assertTrue(page.evaluate("document.documentElement.scrollWidth <= innerWidth"))
                admin = role == "admin"
                page.get_by_role("link", name="Log in" if admin else "Sign up").click()
                page.locator("input[type=email],input[name=username]").fill(role+"@example.org")
                for field in page.locator("input[type=password]").all():
                    field.fill(password)
                page.get_by_role("button", name="Log in" if admin else "Create account").click()
                expect(page.locator("h1")).to_have_text("My teams/events")
                expect(page.locator(".account")).to_contain_text("Logged in as "+role+"@example.org")
                return page

            owner = account("organizer")
            owner.get_by_text("+ Create event").click()
            owner.locator("#id_name").fill("ORCA Invitational")
            owner.locator("#id_date").fill(str(date.today()+timedelta(days=14)))
            owner.locator("#id_automatic").uncheck()
            owner.get_by_text("Submit for review").click()
            expect(owner.get_by_text("Pending approval")).to_be_visible()
            url = owner.url
            self.assertIn("/events/ORC-OVERLOAD-", url)

            admin = account("admin")
            admin.get_by_text("Approvals",exact=True).click()
            admin.get_by_text("ORCA Invitational").click()
            admin.get_by_text("Approve event",exact=True).click()
            expect(admin.get_by_text("Registration open", exact=True)).to_be_visible()

            team = account("manager", True)
            team.get_by_text("+ Create team").click()
            team.locator("#id_prefix").fill("Hawk")
            team.locator("#id_name").fill("Hawks")
            team.get_by_role("button", name="Create team").click()
            team.locator("#id_digit").fill("1")
            team.locator("#id_name").fill("Orbit")
            team.get_by_role("button", name="Add robot").click()
            expect(team.get_by_text("HAWK-1", exact=True)).to_be_visible()
            team.goto(url)
            team.get_by_text("Register robot",exact=True).click()
            expect(team.get_by_role("status")).to_contain_text("Pending")
            self.assertTrue(team.evaluate("document.documentElement.scrollWidth <= innerWidth"))
            owner.reload()
            owner.get_by_role("button",name="Accept",exact=True).click()
            expect(owner.get_by_role("status")).to_contain_text("accepted")
            team.reload()
            expect(team.get_by_text("HAWK-1 · Accepted")).to_be_visible()
            browser.close()
