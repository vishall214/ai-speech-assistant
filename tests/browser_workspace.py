"""Requires MongoDB, built frontend, Playwright Chromium. Offline test responses."""

from playwright.sync_api import sync_playwright, expect
from pathlib import Path
import contextlib, subprocess, os, sys, time, uuid
from pymongo import MongoClient

os.chdir(Path(__file__).resolve().parents[1])
db = "relay_uitest_" + uuid.uuid4().hex
with contextlib.ExitStack() as stack:
    stack.callback(MongoClient().drop_database, db)
    for args in [
        ["uvicorn", "backend.main:app"],
        ["http.server", "5173", "--bind", "127.0.0.1", "-d", "frontend/dist"],
    ]:
        proc = subprocess.Popen(
            [sys.executable, "-m", *args],
            env=dict(
                os.environ,
                RELAY_OFFLINE_TEST="1",
                RELAY_WORKSPACE="1",
                MONGODB_URI="mongodb://127.0.0.1:27017",
                MONGODB_DATABASE=db,
            ),
        )
        stack.callback(proc.wait)
        stack.callback(proc.terminate)
    time.sleep(3)
    with sync_playwright() as pw:
        b = pw.chromium.launch(executable_path=os.getenv("CHROME_BIN") or None)
        p = b.new_page()
        p.set_default_timeout(30000)
        p.goto("http://127.0.0.1:5173")
        p.locator("input[type=file]").set_input_files(
            dict(
                name="report.csv",
                mimeType="text/csv",
                buffer=b"City,Revenue\nVizag,5\nDelhi,7",
            )
        )
        p.get_by_text("Document mode").wait_for()
        p.get_by_label("Message", exact=True).fill("Total Revenue")
        p.get_by_label("Send", exact=True).click()
        p.get_by_text("The total for Revenue is 12.").wait_for()
        expect(p.locator(".actions summary")).to_have_count(0)
        p.reload()
        p.get_by_text("The total for Revenue is 12.").wait_for()
        p.get_by_text("Edit", exact=True).click()
        p.get_by_label("Message to edit").fill("Average Revenue")
        p.get_by_text("Regenerate", exact=True).click()
        p.get_by_text("The average for Revenue is 6.").wait_for()
        p.locator(".library > button").click()
        expect(p.locator(".chat-options")).to_have_count(2)
        previous = p.locator(".chat-entry").last
        def action(label):
            previous.locator(".chat-options").click()
            p.locator(".chat-pop:popover-open").get_by_text(label, exact=True).click()
            if label == "Rename":
                p.get_by_label("Chat title").fill("Old report")
                p.get_by_text("Save", exact=True).click()
            if label == "Delete":
                p.locator("dialog[open] .btn-error").click()
            expect(previous.locator(".chat-options")).to_be_enabled()
        action("Rename")
        expect(previous.locator(".thread span")).to_have_text("Old report")
        for label, group in [("Pin","Pinned"), ("Unpin","Recent")]:
            action(label)
            expect(p.get_by_label("Pinned chat")).to_have_count(int(label=="Pin"))
            expect(p.locator("nav h3").last).to_have_text(group)
        previous.locator(".chat-options").click()
        p.keyboard.press("Escape")
        expect(p.locator(".chat-pop:popover-open")).to_have_count(0)
        action("Delete")
        expect(p.locator(".chat-options")).to_have_count(1)
        expect(p.locator(".chosen span")).to_have_text("New chat")
        p.locator(".chat-options").first.click()
        p.get_by_text("Delete", exact=True).click()
        p.locator("dialog[open] .btn-error").click()
        expect(p.locator(".assistant")).to_have_count(0)
        b.close()
        print("UI upload, calculation, citation, reload, edit and deletion passed")
