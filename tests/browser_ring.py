"""Optional browser acceptance check. Run with a generated index.html path."""
import io
import json
import math
import struct
import sys
import wave
from pathlib import Path

from playwright.sync_api import sync_playwright


def recording(silent=False):
    buf = io.BytesIO()
    with wave.open(buf, "wb") as out:
        out.setparams((2, 2, 16000, 0, "NONE", "NONE"))
        samples = []
        for i in range(16000):
            value = 0 if silent or i < 4800 or i >= 12000 else round(9000*math.sin(i*.23))
            samples.append(struct.pack("<hh", value, -value))
        out.writeframes(b"".join(samples))
    return dict(name="sample.wav", mimeType="audio/wav", buffer=buf.getvalue())


def check_page(browser, path, width, capture=None):
    page = browser.new_page(viewport={"width": width, "height": 840}, accept_downloads=True,
                            reduced_motion="reduce")
    page.set_default_timeout(4000)
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("request", lambda r: errors.append(r.url) if r.url.startswith(("http:", "https:")) else None)
    page.goto(path.as_uri())
    find = page.locator

    def click(selector):
        find(selector).click()

    def slider(name, value):
        find("#"+name).evaluate("(el,v)=>{el.value=v; el.dispatchEvent(new Event('input'))}", value)

    def download(selector):
        with page.expect_download() as item:
            click(selector)
        return item.value.path().read_bytes()

    def size():
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        assert not errors, errors

    def animation(content, count):
        lines = content.decode().splitlines()
        assert len(lines) == count, len(lines)
        assert lines[-1] == "50:" + ",".join(["000000"]*12)
        rows = []
        for line in lines:
            ms, pixels = line.split(":")
            row = [bytes.fromhex(p) for p in pixels.split(",")]
            assert ms == "50" and len(row) == 12
            assert all(len(p) == 3 and max(p) <= 220 for p in row)
            rows.append(row)
        return rows

    size()
    assert find(".choice").count() == 18
    assert find("#name").inner_text() == "极光"
    for b in find(".choice").all():
        key = b.get_attribute("data-key")
        b.click()
        name = "fx_dot_" + key + ".animation"
        assert find("#save").get_attribute("download") == name
        expected = (path.parent / name).read_bytes()
        assert download("#save") == expected
        assert find("#seek").get_attribute("max") == str(len(expected.splitlines())-1)
    click("#session")
    assert find("#seek").get_attribute("max") == "227"
    for pos, label in [(40, "聆听"), (100, "说话"), (148, "聆听"), (208, "结束")]:
        slider("seek", pos)
        assert find("#name").inner_text() == label
    click("#step")
    assert find("#seek").input_value() == "209"
    click("#quick")
    assert find("#seek").get_attribute("max") == "273"
    slider("seek", 50)
    assert find("#name").inner_text() == "思考"
    click("[data-key=focus]")
    def tap_east():
        box = find(".stage canvas").bounding_box()
        find(".stage canvas").click(position={"x": box["width"]*.875, "y": box["height"]*.5})

    tap_east()
    assert find("#angle").input_value() == "3"
    slider("angle", 3)
    slider("brightness", 35)
    slider("speed", 125)
    slider("trail", 4)
    click("[data-color='FF719B']")
    click("#mirror")
    custom = download("#save")
    rows = animation(custom, 40)
    assert max(max(p) for row in rows for p in row) <= 77
    assert rows[16].index(max(rows[16], key=max)) == 3
    click("#append")
    click("#paint")
    click("#clear")
    find("#brush").fill("#00ff00")
    click("#segments button:nth-child(3)")
    tap_east()
    assert animation(download("#save"), 60)[20][3] == bytes((0, 220, 0))
    click("#undo")
    painted = animation(download("#save"), 60)
    assert painted[20][2] == bytes((0, 220, 0))
    assert sum(max(p) for p in painted[20]) == 220
    find("#pattern").select_option("spin")
    painted = animation(download("#save"), 60)
    assert painted[15].index(max(painted[15], key=max)) == 5
    click("#append")
    assert find("#append").is_disabled()
    sequence = download("#mixSave")
    animation(sequence, 274+40+60)
    click("#sound")
    find("#audio").set_input_files(recording())
    page.wait_for_function("document.querySelector('#meter').children.length===20")
    signal = download("#save")
    audio = animation(signal, 21)
    assert not any(max(p) for p in audio[2])
    assert max(max(p) for p in audio[10]) > 175
    find("#title").fill("晨光")
    saved = download("#recipe")
    recipe = json.loads(saved)
    assert recipe["title"] == "晨光" and len(recipe["mix"]) == 8
    assert len(recipe["current"]["levels"]) == 20 and b".wav" not in saved
    find("#audio").set_input_files(recording(True))
    find("#notice").filter(has_text="静音").wait_for()
    assert all(max(p) == 0 for row in animation(download("#save"), 21) for p in row)
    click("#empty")
    assert find("#mixPlay").is_disabled() and find("#quick").is_enabled()
    target = dict(name="recipe.json", mimeType="application/json", buffer=saved)
    find("#json").set_input_files(target)
    find("#recipeNote").filter(has_text="晨光").wait_for()
    assert download("#mixSave") == sequence
    assert download("#save") == signal
    recipe["mix"][0]["key"] = "__proto__"
    target["buffer"] = json.dumps(recipe).encode()
    find("#json").set_input_files(target)
    find("#recipeNote").filter(has_text="无效").wait_for()
    assert download("#mixSave") == sequence
    click("#lang")
    assert find("#name").inner_text() == "Audio pulse"
    size()
    click("#library")
    click("[data-key=surprise]")
    click("#loop")
    page.wait_for_timeout(240)
    assert find("#pause").inner_text() == "Pause"
    click("#pause")
    click("#loop")
    assert len(download("#save").splitlines()) == 32
    size()
    if capture:
        for key, content in dict(signal=signal, custom=custom, sequence=sequence).items():
            (capture / (key+".animation")).write_bytes(content)
    print("PASS", width, "px, 18 exact downloads, two demos, tuning, drawing, audio, silence, recipes and loop")
    page.close()


if __name__ == "__main__":
    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True)
        for width in (390, 1280):
            check_page(browser, Path(sys.argv[1]).resolve(), width)
        browser.close()
