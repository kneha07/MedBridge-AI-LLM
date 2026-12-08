import sys
from pathlib import Path
from playwright.sync_api import sync_playwright
here = Path(sys.argv[1]).resolve()
html = here / "poster2.html"
with sync_playwright() as p:
    b = p.chromium.launch()
    # 1pt = 4/3 css px; page is 2592pt x 1728pt = 3456 x 2304 css px
    pg = b.new_page(viewport={"width": 3456, "height": 2304}, device_scale_factor=0.5)
    pg.goto(html.as_uri()); pg.wait_for_timeout(500)
    over = pg.evaluate("""() => [...document.querySelectorAll('.card')].map(c => {
        const last = c.lastElementChild.getBoundingClientRect().bottom, box = c.getBoundingClientRect().bottom;
        return Math.round(box - last); })""")
    print("free space at bottom of each column (css px, negative = overflow):", over)
    small = pg.evaluate("""() => { const s=new Set(); for (const e of document.querySelectorAll('body *')) {
        if (e.childNodes.length && [...e.childNodes].some(n=>n.nodeType===3 && n.textContent.trim())) {
          const pt = parseFloat(getComputedStyle(e).fontSize)*0.75; if (pt < 31.9) s.add(e.tagName+':'+pt);} } return [...s]; }""")
    print("text under 32pt:", small)
    words = pg.evaluate("() => document.querySelector('.main').innerText.split(/\\s+/).filter(Boolean).length + document.querySelector('.top').innerText.split(/\\s+/).length")
    print("word count:", words)
    pg.screenshot(path=str(here / "preview2.png"))
    b.close()
