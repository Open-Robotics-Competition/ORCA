"""End-to-end smoke test. Run after building the web client."""
import os
import re
import tempfile
import time
import socket
import zipfile
import subprocess
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright, expect


def check_animation(info, clip=None):
    image = info.locator(".result-animation")
    expect(image).to_have_attribute("src", re.compile("^blob:"))
    if clip:
        expect(image).to_have_attribute("data-clip", f"/Overload_{clip}.gif")
    expect(info.locator(".audience")).to_have_css("background-color", "rgb(18, 20, 25)")
    expect(info.locator(".breakdown")).to_have_count(0)
    info.wait_for_function("document.querySelector('.result-animation')?.naturalWidth === 1536")
    expect(info.locator(".breakdown")).to_have_count(2, timeout=11000)
    expect(image).to_have_count(0)


def check_score_positions(info, red_fraction):
    for side, fraction in (("red", red_fraction), ("blue", 1 - red_fraction)):
        box = info.locator(f".{side} strong").bounding_box()
        center = box["x"] + box["width"] / 2
        assert abs(center - info.viewport_size["width"] * fraction) < 1


def check_scrolling_rows(rows):
    first = rows.first.locator("span").first.inner_text()
    second = rows.nth(1).locator("span").first.inner_text()
    shade = rows.nth(1).evaluate("row => getComputedStyle(row).backgroundColor")
    expect(rows.first).not_to_have_css("background-color", shade)
    expect(rows.first.locator("span").first).not_to_have_text(first, timeout=7000)
    expect(rows.first.locator("span").first).to_have_text(second)
    expect(rows.first).to_have_css("background-color", shade)


def click_without_dialog(page, name):
    dialogs = []
    def record_dialog(dialog):
        dialogs.append(dialog.message)
    page.on("dialog", record_dialog)
    try:
        page.get_by_role("button", name=name, exact=True).click()
    finally:
        page.remove_listener("dialog", record_dialog)
    assert not dialogs, dialogs


def check_playoffs(a, info, double, names, screens=None):
    def click(name):
        a.get_by_role("button",name=name,exact=True).first.click()

    info.set_viewport_size({"width": 960, "height": 540})
    click("Match schedule")
    expect(a.get_by_role("button", name="Alliance selection", exact=True)).to_have_count(0)
    click("Begin Alliance Selection")
    expect(info.locator(".draft-board")).to_be_visible()
    if screens:
        field, pit, queue = screens
        expect(field.locator(".no-queue")).to_be_visible()
        for page in (pit, queue):
            expect(page.locator(".draft-board")).to_be_visible()
    members = info.locator(".draft-board .bracket-robot")
    expect(members).to_have_count(1)
    click("Decline")
    expect(a.get_by_text("Declined",exact=True)).to_be_visible()
    click("Undo")
    expect(a.get_by_text("Declined",exact=True)).to_have_count(0)
    click("Decline")
    expect(a.get_by_text("Declined",exact=True)).to_be_visible()
    for i in range(8):
        if i == 7 and double:
            click("Drop")
            expect(a.get_by_text("Play solo")).to_be_visible()
            click("Drop")
            expect(a.locator(".seed-list > div")).to_have_count(7)
            break
        if i == 7 and not double:
            click("Decline")
            expect(a.get_by_text("Assigned by rank to A8.", exact=False)).to_be_visible()
            expect(members).to_have_count(16)
            expect(a.get_by_text("Finalize alliances", exact=True)).to_be_enabled()
            click("Undo")
            expect(members).to_have_count(15)
            click("Drop")
            expect(a.get_by_text("Play solo")).to_be_visible()
            click("Drop")
            expect(a.locator(".seed-list > div")).to_have_count(7)
            click("Undo")
            click("Play solo")
            expect(info.locator(".draft-board")).to_contain_text("SOLO")
            click("Undo")
            expect(a.get_by_text("Play solo")).to_be_visible()
            click("Undo")
            expect(a.get_by_text("Play solo")).to_have_count(0)
        click("Accept")
        if i<7:
            expect(a.get_by_text(f"Selecting for A{i+2}",exact=False)).to_be_visible()
        if i==2:
            expect(members).to_have_count(7)
            info.screenshot(path="test-results/alliances.png")
            a.screenshot(path="test-results/selection.png")
    robots = 14 if double else 16
    expect(members).to_have_count(robots)
    for member in members.all():
        team_id, robot, team = member.locator("text").all_text_contents()
        assert (team, robot) == names[team_id]
        assert member.evaluate("g => g.getBBox().width <= 478 && g.getBBox().height < 59")
    info.screenshot(path="test-results/alliances-full.png")
    click_without_dialog(a, "Finalize alliances")
    heading = a.locator(".bracket > text").first
    expect(heading).to_have_text(f"BRACKET PREVIEW - {8 if double else 9} MATCHES")
    if double:
        a.get_by_label("Format").select_option("double")
        expect(heading).to_have_text("BRACKET PREVIEW - 13 MATCHES")
        expect(a.locator(".bracket")).to_contain_text("M11")
        expect(a.locator(".bracket")).not_to_contain_text("M12")
        expect(a.locator(".bracket")).not_to_contain_text("BYE")
    else:
        a.get_by_label("Third place").select_option("1")
        expect(heading).to_have_text("BRACKET PREVIEW - 10 MATCHES")
        expect(a.locator(".bracket")).to_contain_text("P3")
    expect(info.locator(".draft-board")).to_be_visible()
    expect(info.locator(".bracket")).to_have_count(0)
    expect(info.get_by_label("Display view")).not_to_contain_text("Elimination bracket")
    a.screenshot(path="test-results/config.png")
    conditional = "F2" if double else "F3"
    expect(a.locator(".bracket .conditional-final > text").first).to_have_text(conditional)
    expect(a.locator(".bracket .conditional-final")).to_have_count(1)
    click_without_dialog(a, "Cancel")
    expect(a.get_by_role("button", name="Undo", exact=True)).to_be_enabled()
    expect(members).to_have_count(robots)
    expect(a.locator(".bracket")).to_have_count(0)
    click_without_dialog(a, "Finalize alliances")
    expect(heading).to_have_text(f"BRACKET PREVIEW - {13 if double else 10} MATCHES")
    click_without_dialog(a, "Start bracket")
    expect(info.locator(".bracket")).to_contain_text("ELIMINATION BRACKET")
    expect(info.locator(".bracket .conditional-final > text").first).to_have_text(conditional)
    expect(a.locator("tr.conditional-final td").first).to_have_text(conditional)
    if double:
        lower = info.locator(".bracket").get_by_text("M11", exact=True)
        previous = info.locator(".bracket").get_by_text("M9", exact=True)
        assert lower.bounding_box()["y"] < previous.bounding_box()["y"]
    expect(a.get_by_role("button", name="Cancel", exact=True)).to_have_count(0)
    entries = info.locator(".bracket-robot")
    expect(entries).to_have_count(robots)
    expect(info.locator(".bracket")).not_to_contain_text("BYE")
    info.evaluate("document.fonts.ready")
    info.screenshot(path="test-results/bracket-names.png")
    for entry in entries.all():
        team_id, robot, team = entry.locator("text").all_text_contents()
        assert (team, robot) == names[team_id]
        assert entry.evaluate("""g => {
            const [id, name, team] = [...g.querySelectorAll('text')].map(t => t.getBBox());
            return id.x + id.width < name.x && g.getBBox().width <= 384 &&
                   name.y + name.height <= team.y + 1 && g.getBBox().height < 59;
        }""")
    key = "M1" if double else "QF1"
    if screens:
        expect(field.locator(".preview .match-id")).to_have_text(key)
        expect(pit.locator(".bracket")).to_be_visible()
        expect(queue.locator(".queue-title").last).to_have_text(key+"ON DECK")
    click("Run")
    expect(info.locator(".match-id")).to_have_text(key)
    if screens:
        expect(pit.locator(".bracket [aria-current] > text").first).to_have_text(key)
        expect(pit.locator(".bracket [data-on-deck] > text").first).to_have_text("M2" if double else "QF2")
        expect(pit.locator(".bracket [data-on-deck] > rect")).to_have_css("stroke", "rgb(255, 204, 0)")
        pit.screenshot(path="test-results/pit-bracket.png")
    headings = ["Alliance 4", "Alliance 5"] if double else ["Alliance 1", "Alliance 8"]
    expect(info.locator(".preview .alliance-heading")).to_have_text(headings)
    destinations = ["MATCH 5", "MATCH 7"] if double else ["MATCH SF1", "ELIMINATED"]
    expect(info.locator(".progression span:last-child")).to_have_text(destinations)
    logo = info.locator(".preview .logo").bounding_box()
    assert logo["y"] + logo["height"] < info.locator(".progression").bounding_box()["y"]
    expect(info.locator(".record,.badges")).to_have_count(0)
    info.screenshot(path="test-results/elim-preview.png")
    click("Start match")
    expect(info.locator(".elim-live")).to_have_text(headings)
    expect(info.locator(".progression")).to_have_count(0)
    click("End match")
    expect(info.locator(".calculating .alliance-heading")).to_have_text(headings)
    info.screenshot(path="test-results/elim-calculating.png")
    click("Post results")
    check_animation(info, "Tie")
    expect(info.locator(".winner")).to_have_text("TIE!")
    expect(info.locator(".results .alliance-heading")).to_have_text(headings)
    for status in info.locator(".alliance-status").all():
        expect(status).to_have_css("color", "rgb(255, 255, 255)")
        heading = status.locator("..").locator(".alliance-heading").bounding_box()
        box = status.bounding_box()
        for prop in ("x", "width", "height"):
            assert abs(box[prop] - heading[prop]) < 1
    for card in info.locator(".elim-rank").all():
        expect(card).to_have_text(re.compile(r"^\S+$"))
        expect(card).to_have_css("justify-items", "center")
    expect(info.locator(".alliance-status")).to_have_text(["MATCH " + key.removeprefix("M") + "-2"] * 2)
    expect(info.locator(".match-id")).to_have_text(key+"-1")
    info.screenshot(path="test-results/replay.png")
    if screens:
        expect(queue.locator(".recent-title").first).to_have_text(key+"-1TIE")
    click("Save result")
    if screens:
        expect(field.locator(".results .match-id")).to_have_text(key+"-1")
        expect(queue.locator(".recent-title").first).to_contain_text(key+"-1")
        expect(queue.locator(".recent-card").first.locator("svg")).to_have_count(0)
        expect(queue.locator(".queue-title").last).to_have_text(key+"-2ON DECK")
        expect(pit.locator(".bracket")).to_be_visible()
        expect(pit.locator(".bracket [aria-current]")).to_have_count(0)
        expect(pit.locator(".bracket [data-on-deck] > text").first).to_have_text(key+"-2")
        queue.screenshot(path="test-results/queue-playoffs.png")
    click("Run "+key+"-2")
    expect(info.locator(".match-id")).to_have_text(key+"-2")
    if screens:
        expect(pit.locator(".bracket [aria-current] > text").first).to_have_text(key+"-2")
    click("Simulate current match")
    click("Save result")
    click("Simulate non-finals")
    expect(a.get_by_text("Simulate non-finals", exact=True)).to_have_count(0)
    expect(a.locator("tr").filter(has=a.get_by_text("F1", exact=True)).get_by_text("Run")).to_be_enabled()
    click("Simulate remaining matches")
    expect(info.locator(".podium")).to_be_visible()
    info.screenshot(path="test-results/podium.png")
    info.get_by_label("Display view").select_option("Elimination bracket")
    expect(info.locator(".bracket")).to_be_visible()
    expect(info.locator(".bracket .conditional-final")).to_have_count(0)
    expect(info.locator(".bracket")).not_to_contain_text("N/A")
    info.screenshot(path="test-results/"+("double" if double else "single")+".png")
    info.get_by_label("Display view").select_option("Automatic")
    def check_report(status):
        with a.expect_download() as download:
            click("Save results")
        assert download.value.suggested_filename.endswith(status + ".html")
        report = a.context.browser.new_page()
        report.set_content(download.value.path().read_text(encoding="utf-8"))
        expect(report.locator("header")).to_contain_text(status)
        expect(report.locator("script, img, link")).to_have_count(0)
        tables = report.locator("table")
        expect(tables).to_have_count(5)
        expect(tables.nth(0)).to_contain_text("1st")
        expect(tables.nth(1).locator("tbody tr")).to_have_count(16)
        for team_id in names:
            expect(tables.nth(1)).to_contain_text(team_id)
        expect(tables.nth(2).locator("tbody tr")).to_have_count(robots // 2)
        expect(tables.nth(3)).to_contain_text("Q2")
        expect(tables.nth(4)).to_contain_text(key + "-1")
        expect(tables.nth(4)).to_contain_text(key + "-2")
        expect(tables.nth(4)).to_contain_text("F1")
        report.emulate_media(media="print")
        sample = Path("test-results") / ("double-report" if double else "single-report")
        download.value.save_as(sample.with_suffix(".html"))
        assert report.pdf(format="A4", path=sample.with_suffix(".pdf")).startswith(b"%PDF")
        report.screenshot(path=sample.with_suffix(".png"))
        report.close()

    check_report("Provisional")
    click("Finalize event")
    expect(a.get_by_text("Reopen event")).to_be_visible()
    check_report("Finalized")
    click("Reopen event")
    expect(a.get_by_text("Finalize event")).to_be_visible()


def check_inspection(a, url, browser, ids):
    expect(a.get_by_role("heading", name="Event setup")).to_be_visible()
    a.get_by_text("Show inspection info").click()
    invite = a.locator(".invite")
    code = invite.locator("strong").inner_text()
    assert len(code) == 8 and code.isdigit()
    expect(invite.locator("img")).to_have_attribute("src", re.compile("^data:image/png"))
    a.screenshot(path="test-results/inspection-info.png")
    mobile = browser.new_context(viewport={"width":375,"height":812}, has_touch=True, is_mobile=True)
    first, second = mobile.new_page(), mobile.new_page()
    first.goto(url+"/inspection")
    expect(first.locator("article")).to_have_count(0)
    first.get_by_label("Inspection pairing code").fill("123")
    first.get_by_text("Connect", exact=True).click()
    expect(first.get_by_role("alert")).to_contain_text("Incorrect")
    first.get_by_label("Inspection pairing code").fill(code)
    first.get_by_text("Connect", exact=True).click()
    second.goto(url+"/inspection#"+code)
    for page in (first,second):
        expect(page.locator("article")).to_have_count(len(ids))
        expect(page).to_have_url(url+"/inspection")
    first.screenshot(path="test-results/inspection-list.png")
    first.locator("article button").first.tap()
    expect(second.locator("article button").first).to_be_disabled()
    second.locator("article button").nth(1).tap()
    expect(a.get_by_label("Inspection "+ids[0],exact=True)).to_have_value("In progress")
    expect(a.get_by_label("Inspection "+ids[1],exact=True)).to_have_value("In progress")
    expect(first.locator("input[type=checkbox]")).to_have_count(12)
    expect(first.get_by_text("PASS",exact=True)).to_be_disabled()
    first.locator("section label").nth(1).tap()
    first.screenshot(path="test-results/inspection-mobile.png",full_page=True)
    assert first.evaluate("document.documentElement.scrollWidth <= innerWidth")
    first.get_by_text("INCOMPLETE",exact=True).tap()
    expect(first.locator("article").first).to_contain_text("Incomplete")
    second.close()
    expect(a.get_by_label("Inspection "+ids[1],exact=True)).to_have_value("Not started")
    a.locator(".inspect-action").first.click()
    expect(a.locator("input:checked")).to_have_count(1)
    expect(a.locator("input[type=checkbox]").nth(1)).to_be_checked()
    for box in a.locator("input[type=checkbox]").all():
        box.check()
    a.get_by_text("PASS",exact=True).click()
    expect(first.locator("article").first).to_contain_text("Passed")
    a.get_by_text("Mark all as passed").click()
    expect(first.locator("article .Passed")).to_have_count(len(ids))
    return first


def check(url, browser):
    viewport = {"width": 1280, "height": 800}
    a, b = [browser.new_page(viewport=viewport) for _ in range(2)]
    displays = browser.new_context(viewport=viewport)
    info = displays.new_page()
    errors = []
    for page in (a, b, info):
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.goto(url + ("/info" if page == info else "/control"))
    expect(a.get_by_role("status")).to_contain_text("(2)")
    expect(a.get_by_role("link", name="Info display")).to_have_attribute("href", "/info")
    a.screenshot(path="test-results/lobby.png")
    expect(info.locator(".standby p")).to_have_text("Waiting for setup")
    info.evaluate("document.fonts.ready")
    for width, height in [(1920, 939), (1280, 800)]:
        info.set_viewport_size({"width": width, "height": height})
        brand = info.locator(".standby .brand").bounding_box()
        message = info.locator(".standby p").bounding_box()
        assert brand["y"] + brand["height"] < message["y"]
    info.screenshot(path="test-results/standby.png")
    expect(a.get_by_text("Sound off")).to_have_count(0)
    selector = info.locator(".selector")
    info.get_by_label("Display view").hover()
    expect(selector).to_have_css("opacity", "1")
    selector.get_by_text("Sound off").click()
    expect(selector.get_by_text("Sound on")).to_be_visible()
    info.mouse.move(640, 400)
    expect(selector).to_have_css("opacity", "0")
    other = displays.new_page()
    other.goto(url + "/field")
    expect(other.get_by_label("Display view")).to_have_value("Field")
    expect(other).to_have_url(url + "/info")
    other.get_by_label("Display view").select_option("Pit")
    expect(other.locator(".standby")).to_be_visible()
    other.get_by_label("Display view").select_option("Automatic")
    expect(other.get_by_text("Sound off")).to_have_count(1)
    other.close()
    selector.get_by_text("Sound on").click()
    expect(selector.get_by_text("Sound off")).to_be_visible()
    info.mouse.move(640, 400)
    a.get_by_text("Standalone test match", exact=True).click()
    expect(a.locator(".cards button").first).to_contain_text("OVERLOAD")
    a.locator(".cards button").filter(has_text="LIFTOFF").click()
    expect(info.locator(".preview")).to_be_visible()
    expect(info.locator(".clock")).to_have_count(0)
    b.get_by_text("Start match").click()
    expect(a.get_by_text("End match")).to_be_visible()
    a.get_by_label("Increase red Goals").click()
    expect(info.locator(".red strong")).to_have_text("3")
    a.screenshot(path="test-results/control.png")
    for width, height in [(1920, 939), (1280, 720), (1280, 800)]:
        info.set_viewport_size({"width": width, "height": height})
        clock = info.locator(".running .clock")
        check_score_positions(info, 0.2)
        box = clock.bounding_box()
        assert abs(box["width"] - width * .5) < 1
        assert abs(box["height"] - height * .34) < 1
        assert abs(box["y"] - height * .07) < 1
        logo = info.locator(".running img").bounding_box()
        assert logo["y"] + logo["height"] <= height
    info.screenshot(path="test-results/info.png")
    b.close()
    expect(a.get_by_role("status")).to_have_count(0)
    info.get_by_label("Display view").select_option("Match preview")
    expect(info.locator(".preview")).to_be_visible()
    expect(info.locator(".clock")).to_have_count(0)
    info.get_by_label("Display view").select_option("Automatic")
    expect(info.locator(".red strong")).to_have_text("3")
    info.reload()
    expect(info.locator(".red strong")).to_have_text("3")
    a.get_by_text("End match").click()
    expect(info.locator(".calculating-label")).to_have_text("CALCULATING SCORES")
    a.get_by_text("Post results").click()
    check_animation(info, "Red_Wins")
    expect(info.locator(".winner")).to_have_text("RED WINS!")
    info.screenshot(path="test-results/result.png")
    a.get_by_text("Finish test").click()
    a.get_by_text("Standalone test match", exact=True).click()
    a.locator(".cards button").filter(has_text="OVERLOAD").click()
    expect(info.locator(".preview img")).to_have_attribute("alt", "OVERLOAD")
    expect(info.locator(".identity .record")).to_have_text(["W/L0-0"] * 4)
    for width, height in [(1920, 939), (1280, 720), (1920, 1080)]:
        info.set_viewport_size({"width": width, "height": height})
        logo = info.locator(".preview img").bounding_box()
        assert abs(logo["height"] - min(width * .31, height * .55)) < 1
        assert logo["y"] + logo["height"] <= height
        red = info.locator(".red .teams").bounding_box()
        blue = info.locator(".blue .teams").bounding_box()
        assert red["x"] + red["width"] < logo["x"]
        assert blue["x"] > logo["x"] + logo["width"]
        info.screenshot(path=f"test-results/preview-{width}.png")
    a.get_by_label("Scale 1 blue").click()
    expect(a.locator(".blue .total")).to_contain_text("15")
    for width, height in [(1768, 900), (1536, 723), (768, 1024), (1024, 768)]:
        a.set_viewport_size({"width": width, "height": height})
        a.screenshot(path=f"test-results/control-{width}.png")
        left = a.locator(".alliance.red").bounding_box()
        right = a.locator(".alliance.blue").bounding_box()
        switches = a.locator(".owners").bounding_box()
        assert switches["x"] < left["x"] + left["width"]
        assert switches["x"] + switches["width"] > right["x"]
        for n in range(1, 4):
            owner = a.get_by_label(f"Scale {n} neutral").bounding_box()
            for side in ("red", "blue"):
                counter = a.get_by_label(f"{side} Scale {n}", exact=True).bounding_box()
                assert abs(owner["y"] - counter["y"]) < 1
    a.get_by_text("Flip").click()
    expect(a.locator(".owners div").first.locator("button").first).to_have_text("blue")
    expect(a.get_by_label("Scale 1 blue")).to_have_attribute("aria-pressed", "true")
    a.get_by_text("Flip").click()
    a.screenshot(path="test-results/overload.png")
    accept_dialog = lambda dialog: dialog.accept()
    a.on("dialog", accept_dialog)
    a.get_by_text("Simulate current match").click()
    expect(a.get_by_text("Post results")).to_be_visible()
    blocks = sum(int(a.get_by_label(f"{side} {label}", exact=True).input_value())
                 for side in ("red", "blue")
                 for label in ("Scale 1", "Scale 2", "Scale 3", "Ground"))
    assert 36 <= blocks <= 56
    a.get_by_text("Post results").click()
    check_animation(info)
    a.get_by_text("Finish test").click()
    a.get_by_text("Standalone test match", exact=True).click()
    a.locator(".cards button").filter(has_text="OVERLOAD").click()
    expect(info.locator(".preview .teams small")).to_have_text(["NR"] * 4)
    a.get_by_text("Start match").click()
    expect(info.locator(".count")).to_have_text("1")
    info.screenshot(path="test-results/countdown.png")
    expect(info.locator(".running .clock")).to_be_visible()
    info.screenshot(path="test-results/live.png")
    a.get_by_label("Scale 1 red").click()
    expect(a.locator(".red .total")).to_contain_text("15")
    a.get_by_label("Scale 2 blue").click()
    expect(a.locator(".blue .total")).to_contain_text("15")
    a.get_by_label("Increase red Scale 1").click()
    expect(info.locator(".red strong")).to_have_text("19")
    a.get_by_text("End match").click()
    expect(info.locator(".calculating-label")).to_be_visible()
    cards = info.locator(".calculating .identity")
    expect(cards).to_have_count(4)
    expect(info.locator(".alliance-heading")).to_have_count(0)
    expect(cards.locator(".record, small")).to_have_count(0)
    for card in cards.all():
        prefix, digit = card.locator("div").first.inner_text().split("-")
        expect(card.locator("span")).to_have_text([f"Team {prefix}", f"{prefix} Robot {digit}"])
    assert cards.last.bounding_box()["y"] + cards.last.bounding_box()["height"] < info.locator(".calculating-label").bounding_box()["y"]
    info.screenshot(path="test-results/calculating.png")
    a.get_by_text("Post results").click()
    check_animation(info, "Red_Wins")
    expect(info.locator(".winner")).to_have_text("RED WINS!")
    expect(info.locator(".owned")).to_have_count(2)
    expect(info.locator(".results .blue strong")).to_have_text("15")
    check_score_positions(info, 0.36)
    info.screenshot(path="test-results/posted.png")
    a.get_by_text("Edit scores").click()
    a.get_by_label("Increase blue Scale 2").click()
    a.get_by_label("Increase blue Scale 2").click()
    expect(a.locator(".blue .total")).to_contain_text("23")
    a.get_by_text("Post results").click()
    check_animation(info, "Blue_Wins")
    expect(info.locator(".winner")).to_have_text("BLUE WINS!")
    a.get_by_text("Animation on", exact=True).click()
    expect(a.get_by_text("Animation off", exact=True)).to_be_visible()
    a.get_by_text("Edit scores").click()
    expect(info.locator(".calculating-label")).to_be_visible()
    a.get_by_text("Post results").click()
    expect(info.locator(".breakdown")).to_have_count(2, timeout=2000)
    a.get_by_text("Animation off", exact=True).click()
    expect(a.get_by_text("Animation on", exact=True)).to_be_visible()
    a.get_by_text("Finish test").click()
    a.set_viewport_size({"width": 1440, "height": 900})
    info.set_viewport_size({"width":1280,"height":720})
    a.set_default_timeout(5000)
    a.get_by_text("Create test event", exact=True).click()
    expect(a.get_by_role("combobox", name="Game", exact=True)).to_have_value("OVERLOAD")
    a.get_by_role("combobox", name="Game", exact=True).select_option("LIFTOFF")
    a.get_by_role("button",name="Create test event").click()
    expect(info.locator(".team-board")).to_be_visible()
    expect(info.locator(".team-board h1")).to_have_text("Test event")
    field, pit, queue = [displays.new_page() for _ in range(3)]
    for page, view in ((field,"Field"), (pit,"Pit"), (queue,"Queue")):
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.goto(url + "/info")
        page.get_by_label("Display view").select_option(view)
        expect(page.get_by_label("Display view")).to_have_value(view)
        expect(page).to_have_url(url + "/info")
    expect(field.locator(".no-queue")).to_have_text("NO MATCHES QUEUED")
    for page in (pit, queue):
        expect(page.locator(".team-board")).to_be_visible()
    expect(info.locator(".roster-board b").first).to_have_css("color", "rgb(255, 255, 255)")
    statuses = info.locator(".roster-board .inspection div")
    expect(statuses.first).to_have_text("Not started")
    ids = a.locator("tbody tr td b").all_text_contents()
    assert len(set(ids)) == 16
    inspector = check_inspection(a,url,browser,ids)
    for index, status in enumerate(["Incomplete", "Not started", "Incomplete"]):
        a.get_by_label(f"Inspection {ids[index]}", exact=True).select_option(status)
        expect(statuses.nth(index)).to_have_text(status)
    expect(a.get_by_label(f"Inspection {ids[0]}", exact=True)).to_have_value("Incomplete")
    a.screenshot(path="test-results/roster.png")
    info.screenshot(path="test-results/teams.png")
    # Nine long names guarantee at least one in the visible eight, regardless of rank.
    for i in range(9):
        row = a.locator("tbody tr").nth(i)
        row.get_by_text("Edit", exact=True).click()
        a.get_by_label("Team name").fill("W"*30)
        a.get_by_label("Robot name").fill("W"*15)
        a.get_by_text("Save robot").click()
        expect(row.locator("td").nth(3)).to_have_text("W"*15)
    names = {}
    for row in a.locator("tbody tr").all():
        _, identity, team_name, robot_name = row.locator("td").all_text_contents()[:4]
        names[identity] = (team_name, robot_name)
    for identity in ids[:3]:
        inspection = a.get_by_label(f"Inspection {identity}", exact=True)
        inspection.select_option("Passed")
        expect(inspection).to_have_value("Passed")
    a.get_by_text("Collapse sidebar").click()
    a.get_by_text("☰ Menu").click()
    a.get_by_text("Pin sidebar").click()
    a.get_by_text("Generate schedule",exact=True).click()
    a.get_by_label("Batches").fill("4")
    a.get_by_label("Iterations").fill("10")
    a.get_by_text("Generate",exact=True).click()
    expect(a.locator(".metrics")).to_be_visible()
    expect(inspector.locator(".inspection-idle")).to_have_text("NO CURRENT INSPECTION PHASE")
    inspector.context.close()
    expect(info.locator(".team-board")).to_be_visible()
    a.screenshot(path="test-results/generate.png")
    a.get_by_label("Iterations").fill("20000")
    a.get_by_text("Regenerate", exact=True).click()
    bar = a.get_by_role("progressbar", name="Schedule generation")
    expect(bar).to_have_attribute("max", "20000")
    a.wait_for_function("""() => {
        const bar = document.querySelector('.schedule-progress progress');
        return bar && bar.value > 0 && bar.value < bar.max;
    }""", timeout=5000)
    expect(a.get_by_text("Finalize schedule")).to_be_disabled()
    expect(info.locator(".team-board")).to_be_visible()
    a.screenshot(path="test-results/generation-progress.png")
    expect(bar).to_have_count(0, timeout=20000)
    expect(a.get_by_text("Finalize schedule")).to_be_enabled()
    click_without_dialog(a, "Finalize schedule")
    expect(info.locator(".split")).to_be_visible()
    expect(field.locator(".preview .match-id")).to_have_text("Q1")
    expect(pit.locator(".split")).to_be_visible()
    expect(queue.locator(".queue-title").last).to_contain_text("ON DECK")
    assert a.get_by_text("Edit", exact=True).first.evaluate("""button => {
        const panel = button.closest(".scroll");
        const header = panel.querySelector("th:last-child").getBoundingClientRect();
        const rect = button.getBoundingClientRect();
        const x = rect.left + rect.width / 2, y = header.top + header.height / 2;
        panel.scrollTop = rect.top + rect.height / 2 - y;
        const stack = document.elementsFromPoint(x, y);
        panel.scrollTop = 0;
        return stack.includes(button) && stack[0].matches("th");
    }""")
    check_scrolling_rows(info.locator(".split article:first-child .board-row"))
    a.get_by_text("Run",exact=True).first.click()
    expect(info.locator(".identity")).to_have_count(4)
    expect(info.locator(".preview .teams small")).to_have_text(["NR"] * 4)
    expect(queue.locator(".queue-title")).to_have_text(["Q6", "Q5", "Q4", "Q3", "Q2ON DECK", "Q1ON FIELD"])
    expect(queue.locator(".queue-team")).to_have_count(24)
    assert all(team in names for team in queue.locator(".queue-team").all_text_contents())
    queue.screenshot(path="test-results/queue-on-field.png")
    current_row = pit.locator(".board-row[aria-current]")
    expect(current_row).to_contain_text("Q1")
    expect(current_row).to_contain_text("ON FIELD")
    deck_row = pit.locator(".board-row[data-on-deck]")
    expect(deck_row).to_contain_text("Q2")
    expect(deck_row).to_contain_text("ON DECK")
    pit.screenshot(path="test-results/pit-schedule.png")
    info.screenshot(path="test-results/qualification.png")
    a.get_by_text("Start match").click()
    a.get_by_text("End match").click()
    expect(info.locator(".calculating-label")).to_be_visible()
    a.get_by_text("Simulate current match").click()
    a.get_by_text("Post results").click()
    expect(info.locator(".result-animation")).to_be_visible()
    queue.reload()
    expect(queue.locator(".queue-title").last).to_have_text("Q1ON FIELD")
    expect(queue.locator(".recent-card")).to_have_count(0)
    check_animation(info)
    expect(queue.locator(".recent-title")).to_contain_text("Q1")
    expect(info.locator(".rank-change")).to_have_count(4)
    expect(a.get_by_text("Simulate current match")).to_have_count(0)
    ranks = info.locator(".rank-change > span:nth-child(2)").all_text_contents()
    assert len(ranks) == 4 and all(rank.isdecimal() for rank in ranks)
    info.screenshot(path="test-results/qualification-result.png")
    expect(pit.locator(".split")).to_be_visible()
    expect(current_row).to_be_in_viewport()
    expect(deck_row).to_be_in_viewport()
    a.get_by_text("Save result").click()
    expect(current_row).to_have_count(0)
    expect(deck_row).to_contain_text("Q2")
    expect(queue.locator(".recent-title")).to_contain_text("Q1")
    scores = list(map(int, queue.locator(".recent-side strong").all_text_contents()))
    for i, row in enumerate(queue.locator(".recent-side").all()):
        expect(row.locator("svg")).to_have_count(int(scores[i] > scores[1-i]))
    field.reload()
    expect(field.locator(".results .match-id")).to_have_text("Q1")
    queue.screenshot(path="test-results/queue.png")
    red, blue = map(int, a.locator("tbody tr").first.locator("td").nth(3).inner_text().split("–"))
    a.get_by_text("Run", exact=True).first.click()
    expect(info.locator(".preview .teams small")).to_have_text(ranks)
    for side, score, other in [("red", red, blue), ("blue", blue, red)]:
        record = f"W/L{int(score > other)}-{int(score < other)}"
        expect(info.locator(f".{side} .identity .record")).to_have_text([record] * 2)
    a.get_by_text("Back", exact=True).click()
    a.get_by_text("Edit", exact=True).first.click()
    expect(a.get_by_text("Reset",exact=True)).to_have_count(0)
    expect(a.get_by_text("Start match")).to_have_count(0)
    if red == blue:
        a.get_by_label("Increase red Goals").click()
    a.get_by_text("Save result").click()
    # End Q2 scoreless so the board shows both record formats together.
    a.get_by_text("Run", exact=True).nth(1).click()
    a.get_by_text("Animation on", exact=True).click()
    a.get_by_text("Start match").click()
    a.get_by_text("End match").click()
    a.get_by_text("Post results").click()
    expect(queue.locator(".recent-title").first).to_have_text("Q2TIE", timeout=2000)
    a.get_by_text("Save result").click()
    a.get_by_text("Animation off", exact=True).click()
    for view in ("Schedule & rankings", "Rankings"):
        info.get_by_label("Display view").select_option(view)
        records = info.locator(".ranking-record")
        expect(records.filter(has_text=re.compile(r"^\d+-\d+-1$"))).to_have_count(4)
        values = records.all_text_contents()
        assert any(value in ("1-0", "0-1") for value in values)
        assert len(set(records.locator("span:last-child").evaluate_all(
            "cells => cells.map(cell => cell.getBoundingClientRect().left)"
        ))) == 1
    info.get_by_label("Display view").select_option("Automatic")
    a.get_by_text("Simulate remaining matches").click()
    expect(a.get_by_text("Qualifications complete")).to_be_visible()
    expect(info.locator(".board:not(.split) .standing")).to_be_visible()
    for page in (info, pit, queue):
        expect(page.locator(".standing .board-head > span")).to_have_text(
            ["Rank", "Team", "RP", "W/L", "Avg score", "OPR"])
        expect(page.locator(".standing .board-row").first.locator(":scope > :nth-child(3)")).to_have_class("ranking-rp")
    pit.screenshot(path="test-results/pit.png")
    a.screenshot(path="test-results/schedule.png")
    info.screenshot(path="test-results/board.png")
    team = info.locator(".ranking-team").first
    for view in ("Schedule & rankings", "Rankings"):
        info.get_by_label("Display view").select_option(view)
        expect(info.locator(".standing .board-head span").nth(1)).to_have_text("Team")
        identity, name, robot = team.inner_text().splitlines()
        assert (name, robot) == names[identity]
        assert info.locator(".ranking-team").evaluate_all("""cells => cells.every(cell =>
            cell.offsetHeight <= cell.parentElement.clientHeight &&
            cell.scrollWidth <= cell.clientWidth
        )""")
    info.get_by_label("Display view").select_option("Automatic")
    check_scrolling_rows(info.locator(".standing .board-row"))
    with a.expect_download() as desktop:
        a.get_by_text("Desktop ZIP").click()
    with zipfile.ZipFile(desktop.value.path()) as archive:
        assert set(archive.namelist()) == {"team_list.txt","schedule.txt"}
    a.get_by_text("Rankings",exact=True).click()
    expect(a.locator("tbody tr")).to_have_count(16)
    with a.expect_download() as download:
        a.get_by_text("Export event").click()
    check_playoffs(a,info,False,names,(field,pit,queue))
    for page in (pit, queue):
        expect(page.locator(".podium")).to_be_visible()
    expect(field.locator(".results .match-id")).to_have_text(re.compile("^F"))
    click_without_dialog(a, "Close event")
    a.get_by_text("Import event",exact=True).click()
    expect(a.get_by_role("combobox", name="Game", exact=True)).to_have_value("OVERLOAD")
    a.locator("input[accept='.json']").set_input_files(download.value.path())
    expect(a.get_by_text("Qualifications complete")).to_be_visible()
    check_playoffs(a,info,True,names,(field,pit,queue))
    for page in (field, pit, queue):
        page.close()
    a.get_by_text("Close event",exact=True).click()
    a.get_by_text("Manage saved events",exact=True).click()
    expect(a.locator(".folder-path")).to_contain_text("OpenRoboticsCompetition")
    expect(a.get_by_text("Select folder", exact=True)).to_be_visible()
    expect(a.get_by_text("View folder", exact=True)).to_be_visible()
    original = a.viewport_size
    for width in (1920, 480):
        a.set_viewport_size({"width": width, "height": 939})
        view = a.get_by_text("View folder", exact=True).bounding_box()
        select = a.get_by_text("Select folder", exact=True).bounding_box()
        assert (select["x"] >= view["x"] + view["width"] + 10 or
                select["y"] >= view["y"] + view["height"] + 10)
    a.set_viewport_size(original)
    a.get_by_text("Archive",exact=True).first.click()
    a.get_by_text("Restore",exact=True).click()
    expect(a.get_by_text("Restore", exact=True)).to_have_count(0)
    rows = a.locator(".saved")
    before = rows.count()
    a.remove_listener("dialog", accept_dialog)
    warnings = []
    def cancel_delete(dialog):
        warnings.append(dialog.message)
        dialog.dismiss()
    a.once("dialog", cancel_delete)
    a.get_by_text("Delete", exact=True).first.click()
    assert "cannot be undone" in warnings[0]
    expect(rows).to_have_count(before)
    a.on("dialog", accept_dialog)
    a.get_by_text("Delete", exact=True).first.click()
    expect(rows).to_have_count(before - 1)
    a.get_by_text("← Home").click()
    a.set_viewport_size({"width":1024,"height":768})
    a.get_by_text("Create event",exact=True).click()
    expect(a.get_by_role("combobox", name="Game", exact=True)).to_have_value("OVERLOAD")
    a.get_by_label("Event name").fill("Winter Invitational")
    a.get_by_role("button",name="Create event").click()
    for i in range(4):
        a.get_by_label("Team ID").fill(("a-" if i < 2 else "SPACE-")+str(i))
        if i == 1:
            expect(a.get_by_label("Team ID")).to_have_value("A-1")
            expect(a.get_by_label("Team name")).to_have_value("W"*30)
        a.get_by_label("Team name").fill("W"*30)
        a.get_by_label("Robot name").fill("W"*14+str(i))
        a.get_by_text("Add robot",exact=True).click()
        expect(a.locator("tbody tr")).to_have_count(i+1)
    for i in range(4):
        status = a.get_by_label("Inspection " + ("A-" if i < 2 else "SPACE-") + str(i))
        status.select_option("Passed")
        expect(status).to_have_value("Passed")
    a.get_by_text("Generate schedule",exact=True).click()
    a.get_by_text("Generate",exact=True).click()
    a.get_by_text("Finalize schedule").click()
    expect(a.get_by_text("Run",exact=True)).to_be_visible()
    expect(a.get_by_text("Simulate remaining matches")).to_have_count(0)
    a.get_by_text("Run",exact=True).click()
    expect(a.get_by_text("Start match")).to_be_visible()
    expect(a.get_by_text("Simulate current match")).to_have_count(0)
    expect(info.locator(".identity")).to_have_count(4)
    info.screenshot(path="test-results/long-names.png")
    for label in info.locator(".identity span").all():
        assert label.evaluate("el=>el.scrollHeight <= el.parentElement.clientHeight * 0.36 + 1")
    for page in (a, info):
        page.close()
    displays.close()
    assert not errors, errors


if __name__ == "__main__":
    root = Path(__file__).resolve().parents[1]
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    directory = tempfile.TemporaryDirectory()
    launcher = [sys.argv[1]] if len(sys.argv) == 2 else [sys.executable, str(root.parent / "run_orca_local.py")]
    server = subprocess.Popen([*launcher, "--no-lan", "--port", str(port)],
                              cwd=root, env=dict(os.environ, LOCALAPPDATA=directory.name))
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(channel="msedge", headless=True)
            try:
                check(f"http://127.0.0.1:{port}", browser)
                print("Browser checks passed")
            finally:
                browser.close()
    finally:
        server.terminate()
        server.wait()
        # Windows can briefly retain a handle on the terminated server's database.
        for attempt in range(10):
            try:
                directory.cleanup()
                break
            except OSError:
                if attempt == 9:
                    raise
                time.sleep(0.2)
