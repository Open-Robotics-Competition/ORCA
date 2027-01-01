"""Cross-application test. Optionally set ORCA_TEST_EXE to a packaged Windows server."""
import os
from pathlib import Path
import socket
import subprocess
import sys
from tempfile import TemporaryDirectory
import time

from django.contrib.staticfiles.testing import StaticLiveServerTestCase
from django.test import override_settings
from playwright.sync_api import sync_playwright, expect

from .models import User


@override_settings(DEV_MODE=True)
class VenueBrowser(StaticLiveServerTestCase):
    host = "127.0.0.1"

    def test_round_trip(self):
        self.round_trip(False)

    def test_live(self):
        self.round_trip(True)

    def round_trip(self, live):
        password = "Only-for-smoke-test-973"
        User.objects.create_superuser("admin@example.org",password)
        with socket.socket() as s:
            s.bind((self.host,0))
            port = s.getsockname()[1]
        root = Path(__file__).resolve().parents[2]
        cmd = ([os.environ["ORCA_TEST_EXE"]] if os.environ.get("ORCA_TEST_EXE") else
               [sys.executable,"-B",str(root/"run_orca_local.py")])
        with TemporaryDirectory() as tmp, sync_playwright() as pw:
            server = subprocess.Popen(cmd + ["--port",str(port),"--no-lan","--platform",self.live_server_url,
                                              "--database",str(Path(tmp)/"events.sqlite3")])
            try:
                browser = pw.chromium.launch(channel="msedge", headless=True)
                site = browser.new_page()
                site.goto(self.live_server_url+"/login/")
                site.locator("input[name=username]").fill("admin@example.org")
                site.locator("input[type=password]").fill(password)
                site.get_by_role("button",name="Log in").click()
                site.get_by_role("button",name="Create test event").click()
                expect(site.get_by_text("Confirmed robots",exact=False)).to_be_visible()
                count = site.locator("a.row").count()
                self.assertGreaterEqual(count,16)
                event_url = site.url
                site.get_by_role("link", name="Start event").click()
                site.get_by_role("link", name="Connect local server").click()
                site.get_by_text("Generate code").click()
                code = site.locator("#code").input_value().lower()
                control = browser.new_page(viewport={"width":1440,"height":900})
                control.on("dialog", lambda d:d.accept())
                control.set_default_timeout(8000)
                for _ in range(150):
                    with socket.socket() as sock:
                        if not sock.connect_ex((self.host,port)):
                            break
                    time.sleep(.1)
                control.goto(f"http://{self.host}:{port}/control")
                control.get_by_text("Download event",exact=True).click()
                control.get_by_label("Venue code",exact=True).fill(code)

                def click(text):
                    control.get_by_role("button",name=text,exact=True).first.click()

                click("FIND EVENT")
                click("Download")
                expect(control.locator("tbody tr")).to_have_count(count)
                expect(control.get_by_text("Live · Synced")).to_be_visible()
                if not live:
                    click("Live · Synced")
                    click("Disconnect")
                    expect(control.get_by_text("Live sync",exact=True)).to_be_visible()
                if live:
                    viewer = browser.new_page()
                    viewer.goto(event_url)
                    viewer.get_by_text("Live standings").click(timeout=5000)
                    expect(viewer.get_by_text("Waiting for the qualification schedule.")).to_be_visible()
                click("Mark all as passed")
                click("Generate schedule")
                control.get_by_label("Batches").fill("2")
                control.get_by_label("Iterations").fill("2")
                click("Generate")
                click("Finalize schedule")
                expect(control.get_by_role("button",name="Run",exact=True).first).to_be_visible()
                if live:
                    expect(control.get_by_text("Live · Synced")).to_be_visible()
                    viewer.reload()
                    expect(viewer.get_by_role("tab")).to_have_text(["Schedule"])
                    viewer.context.set_offline(True)
                    viewer.get_by_text("Refresh now").click()
                    expect(viewer.locator("#site-delay")).to_be_visible()
                    expect(viewer.locator("#schedule")).to_be_visible()
                    viewer.context.set_offline(False)
                click("Simulate remaining matches")
                click("Begin Alliance Selection")
                # Wait for the new revision before checking its sync status.
                expect(control.locator("button.accept:enabled").first).to_be_visible()
                if live:
                    expect(control.get_by_text("Live · Synced")).to_be_visible()
                    viewer.get_by_text("Refresh now").click()
                    expect(viewer.get_by_role("tab")).to_have_text(["Schedule","Rankings","Alliance Selection"])
                for _ in range(8):
                    # Wait for each server-confirmed pick before selecting the next partner.
                    pick = control.locator("button.accept:enabled").first.element_handle()
                    pick.click()
                    pick.wait_for_element_state("hidden")
                click("Finalize alliances")
                if live:
                    expect(control.get_by_role("button", name="Start bracket", exact=True)).to_be_visible()
                    expect(control.get_by_text("Live · Synced")).to_be_visible()
                    viewer.goto(event_url + "live/#bracket")
                    viewer.reload()
                    expect(viewer.get_by_role("tab", name="Bracket")).to_be_disabled()
                    expect(viewer.locator("#info-data")).to_have_count(0)
                    expect(viewer.locator("#schedule")).to_be_visible()
                    viewer.get_by_role("tab", name="Schedule").press("End")
                    expect(viewer.locator("#alliances")).to_be_visible()
                click("Start bracket")
                if live:
                    expect(control.get_by_role("button", name="Start bracket", exact=True)).to_be_hidden()
                    expect(control.get_by_text("Live · Synced")).to_be_visible()
                    viewer.get_by_text("Refresh now").click()
                    viewer.get_by_role("tab",name="Bracket").click(timeout=5000)
                    expect(viewer.locator("svg.bracket")).to_be_visible()
                click("Simulate remaining matches")
                click("Finalize event")
                if live:
                    expect(control.get_by_text("Results · published")).to_be_visible()
                    viewer.reload()
                    expect(viewer.get_by_role("tab", name="Results")).to_be_visible()
                else:
                    click("Publish results")
                    expect(control.get_by_label("Venue code",exact=True)).to_have_value(code.upper())
                    click("Submit results")
                    expect(control.get_by_text("Last submission",exact=False)).to_contain_text("published")
                spectator = browser.new_page()
                spectator.goto(event_url)
                spectator.get_by_text("View results").click()
                tabs = spectator.get_by_role("tab")
                expect(tabs).to_have_text(["Schedule", "Rankings", "Alliance Selection", "Bracket", "Results"])
                expect(spectator.locator("#schedule")).to_be_visible()
                expect(spectator.locator("#schedule tbody tr").last).to_be_visible()
                self.assertTrue(spectator.locator(".game-mark").evaluate("img=>img.naturalWidth>0"))
                tabs.nth(1).click()
                expect(spectator.locator("#rankings tbody tr")).to_have_count(count)
                expect(spectator.locator("#rankings tbody tr").last).to_be_visible()
                tabs.nth(1).press("ArrowRight")
                expect(spectator.locator("#alliances tbody tr")).to_have_count(8)
                tabs.nth(3).click()
                expect(spectator.locator("svg.bracket")).to_be_visible()
                expect(spectator.locator(".bracket-robot")).to_have_count(16)
                tabs.nth(4).click()
                expect(spectator.locator("#results tbody tr").first).to_be_visible()
                expect(spectator.locator("details")).to_have_count(0)
                spectator.set_viewport_size({"width":390, "height":844})
                for tab in tabs.all():
                    tab.click()
                    self.assertTrue(spectator.evaluate("document.documentElement.scrollWidth <= innerWidth"))
                browser.close()
            finally:
                server.terminate()
                server.wait()
