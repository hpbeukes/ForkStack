import io
import re
import sys

import requests
from PIL import Image

base = sys.argv[1]
s = requests.Session()


def tok(html):
    return re.search(r'name="csrf_token" value="([^"]+)"', html).group(1)


r = s.get(base + "/login")
r = s.post(base + "/login", data={"csrf_token": tok(r.text), "email": "admin@example.com",
                                  "password": "change-me-please"})
assert "Welcome to ForkStack" in r.text, r.text[:300]
t = tok(r.text)
r = s.post(base + "/node/new", data={"csrf_token": t, "name": "Smoke"})
node = r.url.rsplit("/", 1)[1]
img = io.BytesIO()
Image.new("RGB", (2400, 1800), "orange").save(img, "PNG")
img.seek(0)
r = s.post(base + f"/recipe/new?node={node}", data={
    "csrf_token": t, "title": "Smoke cake", "section_group": ["Cake", "Sauce"],
    "section_ingredients": ["flour\neggs", "cream"], "section_method": ["Bake", "Whisk"]},
    files={"image": ("a.png", img, "image/png")})
assert "Smoke cake" in r.text and "Sauce" in r.text, r.text[:400]
rid = r.url.split("/recipe/")[1].split("?")[0]
i = s.get(base + f"/recipe/{rid}/image")
print("image", i.status_code, i.headers["content-type"], Image.open(io.BytesIO(i.content)).size)
p = s.get(base + f"/recipe/{rid}/pdf")
print("pdf", p.status_code, p.headers["content-type"], p.content[:5], len(p.content))
print("print", s.get(base + f"/recipe/{rid}/print").status_code)
