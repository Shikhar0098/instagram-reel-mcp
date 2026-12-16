"""Optional Chromium test for a permitted speech video."""

import os
import sys

from playwright.sync_api import sync_playwright

with sync_playwright() as playwright:
    browser = playwright.chromium.launch(executable_path=os.getenv("CHROMIUM"))
    page = browser.new_page()
    page.goto("http://127.0.0.1:17860/")
    page.set_input_files("#file", sys.argv[1])
    page.click("#analyse")
    page.locator("#analyse:enabled").wait_for(timeout=30000)
    assert not page.locator("img").count()
    page.fill("#token", os.environ["REEL_AUTH_TOKEN"])
    page.click("#analyse")
    page.locator("#analyse:enabled").wait_for(timeout=240000)
    assert page.locator("img").count() > 0
    assert "Editing" in page.locator("#out").inner_text()
    print("Browser upload and frame display passed")
    browser.close()
