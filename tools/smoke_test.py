"""3Dレース場の動作確認スクリプト。

使い方(リポジトリのフォルダで実行):
    pip install playwright
    python -m playwright install chromium
    python tools/smoke_test.py

shots/ フォルダにスクリーンショットを保存し、JavaScriptのエラーがあれば表示する。
"""
import asyncio
import functools
import http.server
import pathlib
import threading

from playwright.async_api import async_playwright

ROOT = pathlib.Path(__file__).resolve().parent.parent
SHOTS = ROOT / "shots"
PORT = 8765


def serve():
    class Quiet(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *args):
            pass
    handler = functools.partial(Quiet, directory=str(ROOT))
    httpd = http.server.ThreadingHTTPServer(("127.0.0.1", PORT), handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd


async def main():
    SHOTS.mkdir(exist_ok=True)
    httpd = serve()
    errors = []
    async with async_playwright() as p:
        browser = await p.chromium.launch()
        page = await browser.new_page(viewport={"width": 390, "height": 800})
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)

        await page.goto(f"http://127.0.0.1:{PORT}/index.html")
        await page.wait_for_timeout(3000)
        await page.screenshot(path=SHOTS / "1_race.png")

        # タブの文字が枠からはみ出さないこと、左上の欄と順位表が重ならないこと
        for width in (320, 360, 390, 600, 1280):
            await page.set_viewport_size({"width": width, "height": 800})
            await page.wait_for_timeout(300)
            over = await page.evaluate("""() => [...document.querySelectorAll('#tabs button')].filter(b => {
                const r = document.createRange(); r.selectNodeContents(b);
                const t = r.getBoundingClientRect(), q = b.getBoundingClientRect();
                return t.left < q.left - 0.5 || t.right > q.right + 0.5 || t.bottom > q.bottom + 0.5;
            }).map(b => b.textContent)""")
            gap = await page.evaluate("document.querySelector('#rankw').getBoundingClientRect().top - document.querySelector('#top').getBoundingClientRect().bottom")
            print(f"幅{width}px: はみ出したタブ", over or "なし", "/ 左上の欄と順位表のすき間", round(gap), "px")
            if over or gap < 0:
                errors.append(f"幅{width}pxで表示が崩れています")
        await page.set_viewport_size({"width": 390, "height": 800})

        # 「コースを変える」で「レースの設定」が開くこと
        await page.click("#toset")
        print("コースを変える:", await page.inner_text("#tabs button[aria-selected=true]"), "/", await page.inner_text("#v_entry h3 >> nth=0"))
        await page.screenshot(path=SHOTS / "1b_settings.png")
        await page.click("#tabs button[data-t=race]")

        await page.click("#go")
        await page.wait_for_timeout(3000)
        await page.screenshot(path=SHOTS / "2_running.png")

        # 順位表のたたむ/広げる(幅の狭い画面では最初はたたんだ状態)
        print("順位表(たたんだ状態)の行数:", await page.locator("#rank li").count())
        await page.click("#rtg")
        await page.wait_for_timeout(300)
        print("順位表(広げた状態)の行数:", await page.locator("#rank li").count())
        await page.screenshot(path=SHOTS / "2b_rank_open.png")
        await page.click("#rtg")

        await page.click("#tabs button[data-t=roster]")
        await page.click("#cards .card")
        await page.wait_for_timeout(1500)
        await page.screenshot(path=SHOTS / "3_editor.png")

        # 見た目をおまかせで決める(保存はしない)
        await page.click("#erandst")
        await page.click("#erand")
        await page.wait_for_timeout(800)
        print("おまかせ:", await page.inner_text("#emsg"), "/ 脚質", await page.eval_on_selector("#e_style", "e => e.value"))
        await page.screenshot(path=SHOTS / "3b_omakase.png")
        await page.click("#ecancel")

        await page.click("#tabs button[data-t=entry]")
        await page.select_option("#sky", "夜")
        await page.select_option("#wx", "雨")
        await page.select_option("#surf", "ダート")
        await page.select_option("#dist", "1200")
        if not await page.is_checked("#dmode"):
            await page.click("#dmode")
        for i, el in enumerate(await page.query_selector_all("#dvals input")):
            await el.fill(str(50 + i * 3))
        await page.locator("#dmode").scroll_into_view_if_needed()
        await page.screenshot(path=SHOTS / "4_entry.png")

        await page.click("#torace")
        await page.click("#spd")  # ×2
        await page.click("#go")
        # 追いかける子の切り替え(2番手の子に光の輪が出る)
        await page.click("#camNext")
        await page.wait_for_timeout(2000)
        print("追いかけている子:", (await page.inner_text("#rank li.on")).replace("\n", " "), "/", await page.inner_text("#sub"))
        await page.screenshot(path=SHOTS / "4b_night_rain_dirt.png")
        await page.wait_for_function("!document.getElementById('res').hidden", timeout=90000)
        await page.screenshot(path=SHOTS / "5_result.png")
        print("結果:", (await page.inner_text("#rt")).replace("\n", " / "))

        await page.click("#tabs button[data-t=param]")
        await page.screenshot(path=SHOTS / "6_param.png")

        # 障害コース(4000m)
        await page.click("#tabs button[data-t=entry]")
        await page.select_option("#surf", "障害")
        await page.select_option("#dist", "4000")
        await page.click("#torace")
        await page.click("#go")
        await page.wait_for_timeout(3000)
        print("障害コース:", await page.inner_text("#sub"))
        await page.screenshot(path=SHOTS / "7_jump.png")

        # 中山風コース(右回り・坂)
        await page.click("#tabs button[data-t=entry]")
        await page.select_option("#sky", "昼")
        await page.select_option("#wx", "晴れ")
        await page.select_option("#surf", "芝")
        await page.select_option("#dist", "2500")
        await page.select_option("#course", "中山風")
        await page.click("#torace")
        await page.wait_for_timeout(800)
        await page.screenshot(path=SHOTS / "8_nakayama.png")
        await page.click("#go")
        await page.wait_for_timeout(3000)
        print("中山風コース:", await page.inner_text("#sub"))
        await page.screenshot(path=SHOTS / "8b_nakayama_running.png")

        # 追走 → 真横 → 正面 → 俯瞰 と切り替える(コース全体が見える位置に戻り、ウマ娘が映っていること)
        for _ in range(3):
            await page.click("#cam")
            await page.wait_for_timeout(800)
        await page.wait_for_timeout(2000)
        print("切り替え後のカメラ:", await page.inner_text("#cam"))
        await page.screenshot(path=SHOTS / "8c_overview_again.png")

        # 京都風コース(右回り・3コーナーに坂。3000mは向正面の、坂の手前からスタートする)
        await page.click("#tabs button[data-t=entry]")
        await page.select_option("#dist", "3000")
        await page.select_option("#course", "京都風")
        await page.screenshot(path=SHOTS / "8d_kyoto_entry.png")
        await page.click("#torace")
        await page.wait_for_timeout(800)
        await page.screenshot(path=SHOTS / "8e_kyoto.png")
        await page.click("#go")
        await page.click("#cam")
        await page.wait_for_timeout(3000)
        print("京都風コース:", await page.inner_text("#sub"))
        await page.screenshot(path=SHOTS / "8f_kyoto_running.png")
        for _ in range(3):
            await page.click("#cam")

        # 新潟千直風コース(芝1000mの直線だけ。距離と馬場が固定され、ほかのコースに戻すと前の選択に戻ること)
        await page.click("#tabs button[data-t=entry]")
        await page.select_option("#surf", "ダート")
        await page.select_option("#course", "新潟千直風")
        fixed = await page.evaluate("[dist.value, surf.value, dist.disabled, surf.disabled]")
        await page.click("#torace")
        await page.wait_for_timeout(800)
        await page.screenshot(path=SHOTS / "8g_niigata.png")
        await page.click("#go")
        await page.click("#cam")
        await page.wait_for_timeout(3000)
        print("新潟千直風コース:", await page.inner_text("#sub"))
        await page.screenshot(path=SHOTS / "8h_niigata_running.png")
        for _ in range(3):
            await page.click("#cam")
        await page.wait_for_function("!document.getElementById('res').hidden", timeout=90000)
        await page.screenshot(path=SHOTS / "8i_niigata_result.png")
        await page.click("#tabs button[data-t=entry]")
        await page.select_option("#course", "京都風")
        back = await page.evaluate("[dist.value, surf.value, dist.disabled, surf.disabled]")
        print("距離と馬場の固定:", fixed, "→ 戻したあと:", back)
        if fixed != ["1000", "芝", True, True] or back != ["3000", "ダート", False, False]:
            errors.append("新潟千直風の距離・馬場の固定か、戻したあとの選択がおかしいです")
        await page.select_option("#surf", "芝")

        # 雪(走路の色が透けて見え、白い柵とウマ娘が見分けられること)
        for i, (sky, course, surf) in enumerate([("昼", "標準", "芝"), ("夕焼け", "標準", "ダート"), ("夜", "中山風", "障害")]):
            await page.click("#tabs button[data-t=entry]")
            await page.select_option("#wx", "雪")
            await page.select_option("#sky", sky)
            await page.select_option("#course", course)
            await page.select_option("#surf", surf)
            await page.click("#torace")
            await page.click("#go")
            await page.click("#cam")
            await page.wait_for_timeout(3000)
            print("雪:", sky, "/", await page.inner_text("#sub"))
            await page.screenshot(path=SHOTS / f"9_snow_{i + 1}.png")

        # 雪から晴れに戻す(地面・木・土手・走路の色が元に戻ること)
        await page.click("#tabs button[data-t=entry]")
        await page.select_option("#wx", "晴れ")
        await page.click("#torace")
        await page.wait_for_timeout(800)
        await page.screenshot(path=SHOTS / "9b_after_snow.png")

        # 元に戻す(景色・ダイスモード)
        await page.click("#tabs button[data-t=entry]")
        await page.select_option("#course", "標準")
        await page.select_option("#sky", "昼")
        await page.select_option("#wx", "晴れ")
        await page.select_option("#surf", "芝")
        await page.click("#dmode")

        # 保存に失敗したらお知らせが出て、保存できるようになったら消えること
        await page.evaluate("() => { window.realSet = Storage.prototype.setItem; Storage.prototype.setItem = () => { throw new Error('full') } }")
        await page.click("#tabs button[data-t=roster]")
        await page.fill("#bulk", "ウマ娘A 逃げ")
        await page.click("#bulkgo")
        shown = await page.is_visible("#savng")
        text = await page.inner_text("#bmsg")
        await page.screenshot(path=SHOTS / "10_save_error.png")
        await page.click("#savngx")
        await page.click("#tabs button[data-t=entry]")
        await page.select_option("#sky", "夜")
        closed = not await page.is_visible("#savng")
        await page.click("#tabs button[data-t=param]")
        await page.click("#papply")
        param = await page.inner_text("#pmsg")
        await page.click("#tabs button[data-t=roster]")
        await page.fill("#bulk", "ウマ娘B 差し")
        await page.click("#bulkgo")
        again = await page.is_visible("#savng")
        await page.evaluate("() => { Storage.prototype.setItem = window.realSet }")
        await page.fill("#bulk", "ウマ娘C 先行")
        await page.click("#bulkgo")
        gone = not await page.is_visible("#savng")
        print("保存の失敗:", text, "/", param, "/ 直ったあと:", await page.inner_text("#bmsg"))
        if not (shown and closed and again and gone and "保存できません" in text and "保存できません" in param):
            errors.append("保存に失敗したときのお知らせがおかしいです")
        await page.reload()
        await page.wait_for_timeout(2000)
        saved = await page.evaluate("localStorage.getItem('race3d_v3')")
        if not all(n in saved for n in ("ウマ娘A", "ウマ娘B", "ウマ娘C")):
            errors.append("保存できるようになったあとの登録が残っていません")
        await browser.close()
    httpd.shutdown()
    print("エラー:", errors if errors else "なし")
    print("スクリーンショット:", SHOTS)


asyncio.run(main())
