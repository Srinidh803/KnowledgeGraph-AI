"""Optional real local browser smoke; requires Playwright and an already installed Chromium."""
import os
from playwright.sync_api import sync_playwright
BASE=os.getenv("KG_PUBLIC_TEST_URL","http://127.0.0.1:8000")
assert BASE.startswith("http://127.0.0.1:")
with sync_playwright() as p:
    args={}
    if os.getenv("KG_CHROMIUM_EXECUTABLE"):args["executable_path"]=os.environ["KG_CHROMIUM_EXECUTABLE"]
    browser=p.chromium.launch(headless=True,**args)
    try:
        page=browser.new_page(viewport={"width":1280,"height":900})
        errors=[]
        page.on("pageerror",lambda exc:errors.append(str(exc)))
        page.goto(BASE)
        page.get_by_text("11 relationships",exact=False).wait_for()
        assert page.locator("#graph circle").count()>5
        assert page.locator("input[type=file]").count()==0
        page.get_by_role("button",name="Find evidence").click()
        page.locator("#paths article").first.wait_for()
        assert page.locator("#sources article").count()>=2
        assert page.get_by_text("Hop 2",exact=False).count()>0
        page.get_by_role("button",name="Abstention").click()
        page.get_by_role("button",name="Find evidence").click()
        page.locator("#answer").get_by_text("No sufficient evidence",exact=False).wait_for()
        assert page.locator("#sources article").count()==0
        page.set_viewport_size({"width":390,"height":844})
        assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth + 1")
        assert not errors,errors
        print("Actual Chromium browser: fixed graph, cited two-hop query, abstention, no upload and mobile width verified.")
    finally:browser.close()
