import sys
from pathlib import Path
from playwright.sync_api import sync_playwright
here = Path(sys.argv[1]).resolve(); out = Path(sys.argv[2])
with sync_playwright() as p:
    b = p.chromium.launch()
    pg = b.new_page(viewport={"width": 3456, "height": 2304})
    pg.goto((here / "poster.html").as_uri()); pg.wait_for_timeout(500)
    pg.pdf(path=str(out / "Kumari_Neha_MedBridge.pdf"), width="36in", height="24in", print_background=True, prefer_css_page_size=True)
    b.close()
    # content between the bands at 300 dpi (96 css px per inch), to place in the official template
    b = p.chromium.launch()
    pg = b.new_page(viewport={"width": 3456, "height": 2304}, device_scale_factor=300/96)
    pg.goto((here / "poster.html").as_uri()); pg.wait_for_timeout(500)
    pg.locator(".body").screenshot(path=str(out / "Kumari_Neha_MedBridge_content_300dpi.png"))
    box = pg.locator(".body").bounding_box(); print("content area: %.2f in x %.2f in" % (box["width"]/96, box["height"]/96))
    b.close()
