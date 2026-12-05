#!/usr/bin/env python3
"""README の画像を作り直す。python3 docs/src/render_images.py
1. demo.html（ダミーデータの一覧UI）からアプリの窓を2枚撮る（一覧／GO後）
2. shots.html で hero / flow / select / result を 2倍の解像度で撮る
必要: pip install playwright && playwright install chromium
"""
import asyncio
import pathlib

from playwright.async_api import async_playwright

SRC = pathlib.Path(__file__).resolve().parent
OUT = SRC.parent / "images"
GO = "GO\nすすめる: G1, S1, G2, G3\n詳細: なし\n不要: N1, S2, G4, S3\n補足: G1は230万円で再提示する"


async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch()
        pg = await b.new_page(viewport={"width": 1920, "height": 1080}, device_scale_factor=2)
        await pg.goto((SRC / "demo.html").as_uri())
        await pg.evaluate("document.getElementById('cover').classList.add('off')")
        await pg.evaluate("rows()")
        await pg.wait_for_timeout(2200)
        win = pg.locator("#win")
        await win.screenshot(path=str(SRC / "_win_list.png"))
        await pg.evaluate("t => sendPrompt(t)", GO)
        await pg.wait_for_timeout(2400)
        await win.screenshot(path=str(SRC / "_win_result.png"))

        pg2 = await b.new_page(viewport={"width": 1280, "height": 640}, device_scale_factor=2)
        for name in ("hero", "flow", "select", "result"):
            await pg2.goto((SRC / "shots.html").as_uri() + f"?s={name}")
            await pg2.wait_for_timeout(400)
            await pg2.screenshot(path=str(OUT / f"{name}.png"))
        # ソーシャルプレビュー用（1280×640）
        pg3 = await b.new_page(viewport={"width": 1280, "height": 640}, device_scale_factor=1)
        await pg3.goto((SRC / "shots.html").as_uri() + "?s=hero")
        await pg3.wait_for_timeout(400)
        await pg3.screenshot(path=str(OUT / "social-preview.png"))
        await b.close()
    for f in ("_win_list.png", "_win_result.png"):
        (SRC / f).unlink()
    print("ok:", sorted(x.name for x in OUT.glob("*.png")))


asyncio.run(main())
