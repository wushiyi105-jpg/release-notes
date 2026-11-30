"""用真实 Chromium 抓截图、宽度指标与操作 GIF。

运行（临时安装证据依赖，不写进项目锁文件）：
  uv run --with playwright==1.57.0 --with pillow==11.3.0 python scripts/capture_ui.py
"""
from __future__ import annotations

import io
import json
import os
import subprocess
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
os.environ["RELEASE_NOTES_DB"] = str(ROOT / "data" / "ui-evidence.db")
os.environ["RELEASE_NOTES_SETTINGS"] = str(ROOT / "data" / "ui-evidence-settings.json")
os.environ["RELEASE_NOTES_SECRET"] = "MDEyMzQ1Njc4OWFiY2RlZjAxMjM0NTY3ODlhYmNkZWY="

from PIL import Image  # noqa: E402
from playwright.sync_api import Page, sync_playwright  # noqa: E402

from release_notes.adapters.db import init_db, store  # noqa: E402

BASE = "http://127.0.0.1:8765"
SHOTS = ROOT / "assets" / "shots"
METRICS = ROOT / "assets" / "shots-metrics.json"


def wait_health(timeout: float = 30) -> None:
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(f"{BASE}/health", timeout=1) as response:
                if response.status == 200:
                    return
        except OSError:
            time.sleep(0.3)
    raise RuntimeError("web server did not become healthy")


def shot(page: Page, name: str, full_page: bool = True) -> None:
    page.wait_for_timeout(120)
    page.screenshot(path=str(SHOTS / name), full_page=full_page)


def element_shot(page: Page, selector: str, name: str) -> None:
    page.wait_for_timeout(120)
    page.locator(selector).screenshot(path=str(SHOTS / name))


def measure(page: Page, name: str) -> dict[str, object]:
    data = page.evaluate(
        """() => ({
          innerWidth: window.innerWidth,
          clientWidth: document.documentElement.clientWidth,
          scrollWidth: document.documentElement.scrollWidth,
          bodyScrollWidth: document.body.scrollWidth,
          tableScrollWidth: document.querySelector('.table-wrap')?.scrollWidth || null,
          tableClientWidth: document.querySelector('.table-wrap')?.clientWidth || null
        })"""
    )
    data["name"] = name
    return data


def open_page(browser, path: str, width: int, height: int = 1000) -> Page:
    page = browser.new_page(viewport={"width": width, "height": height})
    page.goto(BASE + path, wait_until="networkidle")
    return page


def capture_gif(browser) -> None:
    page = browser.new_page(viewport={"width": 390, "height": 844}, device_scale_factor=1)
    frames: list[Image.Image] = []

    def frame() -> None:
        page.wait_for_timeout(250)
        raw = page.screenshot(full_page=False)
        frames.append(Image.open(io.BytesIO(raw)).convert("RGB"))

    page.goto(BASE + "/", wait_until="networkidle")
    frame()
    page.get_by_role("link", name="打开当前发版稿").click()
    page.wait_for_load_state("networkidle")
    frame()
    page.locator(".change-card").nth(1).evaluate("el => { el.open = true; el.scrollIntoView({block: 'center'}); }")
    page.wait_for_timeout(250)
    frame()
    page.get_by_role("link", name="编辑措辞").first.click()
    page.wait_for_load_state("networkidle")
    frame()
    title = page.locator('input[name="title"]')
    title.fill("批量筛选后一次导出（已核对）")
    page.get_by_role("button", name="保存并推进 revision").click()
    page.wait_for_load_state("networkidle")
    frame()
    page.get_by_role("link", name="导出双版本").click()
    page.wait_for_load_state("networkidle")
    frame()
    page.get_by_role("link", name="用户版 .md").click()
    page.wait_for_timeout(200)
    frame()
    page.goto(BASE + "/app", wait_until="networkidle")
    frame()
    page.close()

    if not frames:
        raise RuntimeError("no frames captured")
    output = ROOT / "assets" / "demo.gif"
    frames[0].save(
        output,
        save_all=True,
        append_images=frames[1:],
        duration=850,
        loop=0,
        optimize=False,
        disposal=2,
    )
    print(f"gif={output} frames={len(frames)} bytes={output.stat().st_size}")


def main() -> None:
    SHOTS.mkdir(parents=True, exist_ok=True)
    for old in SHOTS.glob("*.png"):
        old.unlink()
    init_db()
    store.seed(reset=True)
    env = os.environ.copy()
    server = subprocess.Popen(
        [sys.executable, "-m", "release_notes", "web", "--host", "127.0.0.1", "--port", "8765", "--no-seed"],
        cwd=ROOT,
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
        text=True,
    )
    metrics: list[dict[str, object]] = []
    try:
        wait_health()
        with sync_playwright() as p:
            executable = (
                Path(os.environ.get("LOCALAPPDATA", ""))
                / "ms-playwright"
                / "chromium-1255"
                / "chrome-win64"
                / "chrome.exe"
            )
            if executable.exists():
                browser = p.chromium.launch(headless=True, executable_path=str(executable))
            else:
                browser = p.chromium.launch(headless=True)
            # 桌面、平板、手机落地页与工作台
            for width, label in ((1280, "1280"), (768, "768"), (390, "390"), (360, "360")):
                page = open_page(browser, "/", width)
                shot(page, f"01-landing-{label}.png")
                metrics.append(measure(page, f"landing-{label}"))
                page.close()

            for width, label in ((1280, "1280"), (768, "768"), (390, "390"), (360, "360")):
                page = open_page(browser, "/app", width)
                shot(page, f"02-workbench-{label}.png")
                metrics.append(measure(page, f"workbench-{label}"))
                page.close()

            release = store.current_release()
            assert release
            release_id = release["id"]
            change = next(c for c in release["changes"] if c["change_key"] == "C-01")

            page = open_page(browser, "/app/import", 1280)
            shot(page, "03-import-1280.png")
            metrics.append(measure(page, "import-1280"))
            page.get_by_role("button", name="填入样例").click()
            shot(page, "04-import-filled-1280.png")
            page.close()

            page = open_page(browser, "/app/import", 390)
            shot(page, "05-import-390.png")
            metrics.append(measure(page, "import-390"))
            page.close()

            page = open_page(browser, f"/app/releases/{release_id}/changes/{change['id']}", 1280)
            shot(page, "06-change-edit-1280.png")
            page.close()

            page = open_page(browser, f"/app/releases/{release_id}/changes/{change['id']}", 390)
            shot(page, "07-change-edit-390.png")
            page.close()

            page = open_page(browser, f"/app/releases/{release_id}/export", 1280)
            shot(page, "08-exports-1280.png")
            metrics.append(measure(page, "export-1280"))
            page.close()

            page = open_page(browser, f"/app/releases/{release_id}/export", 390)
            shot(page, "09-exports-390.png")
            metrics.append(measure(page, "export-390"))
            page.close()

            page = open_page(browser, "/app/assistant", 1280)
            shot(page, "10-assistant-1280.png")
            page.close()

            page = open_page(browser, "/app/settings/ai", 1280)
            shot(page, "11-model-settings-1280.png")
            page.close()

            page = open_page(browser, "/app/releases", 1280)
            shot(page, "12-release-list-1280.png")
            page.close()

            prior = next(r for r in store.list_releases() if r["status"] == "confirmed")
            page = open_page(browser, f"/app/releases/{prior['id']}", 1280)
            shot(page, "13-confirmed-release-1280.png")
            page.close()

            # 移动端展开一条改动，检查来源与操作
            page = open_page(browser, "/app", 390)
            page.locator(".change-card").first.evaluate("el => { el.open = true; }")
            page.evaluate("document.querySelector('.change-card').scrollIntoView({block:'center'})")
            page.wait_for_timeout(200)
            shot(page, "17-mobile-change-390.png", full_page=False)
            page.get_by_role("link", name="看预览").click()
            page.wait_for_timeout(200)
            page.evaluate("document.querySelector('.top').style.position='static'")
            element_shot(page, ".preview-pane", "18-mobile-preview-390.png")
            page.close()

            # 已确认版本在 360 下只读
            page = open_page(browser, f"/app/releases/{prior['id']}", 360)
            shot(page, "19-confirmed-release-360.png")
            page.close()

            # 真实 400：版本号格式错误
            page = open_page(browser, "/app/import", 1280)
            page.locator('input[name="version"]').fill("bad-version")
            page.get_by_role("button", name="解析并生成发版稿").click()
            page.wait_for_load_state("networkidle")
            assert page.locator(".alert").count() > 0
            shot(page, "14-400-import-1280.png")
            page.close()

            # GIF 在干净种子上录主流程；录完会推进 C-01 revision
            capture_gif(browser)

            # 真实 409：先打开旧页面，再从另一个请求推进 revision，最后用旧页面提交
            page = open_page(browser, f"/app/releases/{release_id}/changes/{change['id']}", 1280)
            fields = page.evaluate(
                """() => {
                  const form = document.querySelector('form[action*="/changes/"]');
                  const out = {};
                  form.querySelectorAll('input[name], textarea[name], select[name]').forEach(el => {
                    out[el.name] = el.value;
                  });
                  return out;
                }"""
            )
            fields["title"] = "外部请求推进 revision"
            request = urllib.request.Request(
                f"{BASE}/app/releases/{release_id}/changes/{change['id']}",
                data=urllib.parse.urlencode(fields).encode("utf-8"),
                method="POST",
            )
            urllib.request.urlopen(request, timeout=10).read()
            page.locator('input[name="title"]').fill("旧页面不该覆盖")
            page.get_by_role("button", name="保存并推进 revision").click()
            page.wait_for_load_state("networkidle")
            assert "没有覆盖任何已保存的数据" in page.content()
            shot(page, "15-409-stale-1280.png")
            page.close()

            page = open_page(browser, "/does-not-exist", 1280)
            shot(page, "16-404-1280.png")
            page.close()

            page = open_page(browser, "/", 1280)
            shot(page, "20-landing-proof-1280.png", full_page=False)
            page.close()
            browser.close()
    finally:
        server.terminate()
        try:
            server.wait(timeout=5)
        except subprocess.TimeoutExpired:
            server.kill()
        METRICS.write_text(json.dumps(metrics, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"shots={len(list(SHOTS.glob('*.png')))} metrics={len(metrics)}")
        for item in metrics:
            overflow = int(item["scrollWidth"]) - int(item["innerWidth"])
            print(f"{item['name']}: scrollWidth={item['scrollWidth']} innerWidth={item['innerWidth']} overflow={overflow}")


if __name__ == "__main__":
    main()

