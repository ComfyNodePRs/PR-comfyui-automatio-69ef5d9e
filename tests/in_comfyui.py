"""Opens the example workflow in a running ComfyUI, runs it and takes a picture of it."""

import json
import sys
import time
import urllib.request
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
HOST = "http://127.0.0.1:8188"


def get(path):
    with urllib.request.urlopen(HOST + path) as response:
        return json.load(response)


info = get("/object_info")
for name in ("AutomatioRunTask", "AutomatioSearch", "AutomatioReadPage", "AutomatioScreenshot"):
    assert name in info, f"{name} is not loaded"

workflow = json.loads((ROOT / "example_workflows/automatio-task-and-screenshot.json").read_text())
with sync_playwright() as p:
    browser = p.chromium.launch()
    page = browser.new_page(viewport={"width": 1440, "height": 900})
    page.goto(HOST)
    page.wait_for_function("window.app && window.app.graph", timeout=60000)
    page.wait_for_timeout(5000)
    page.evaluate("async (w) => { await window.app.loadGraphData(w); }", workflow)
    page.wait_for_timeout(2000)
    page.evaluate("async () => { await window.app.queuePrompt(0, 1); }")
    for _ in range(60):
        history = get("/history")
        if history:
            break
        time.sleep(1)
    page.wait_for_timeout(3000)
    page.screenshot(path="comfyui.png")
    browser.close()

run = next(iter(history.values()))
print(json.dumps({"status": run["status"]["status_str"], "outputs": run["outputs"]}, indent=1))
sys.exit(0 if run["status"]["status_str"] == "success" and "4" in run["outputs"] and "tram" in json.dumps(run["outputs"]["2"]) else 1)
