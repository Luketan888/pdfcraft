#!/usr/bin/env python3
"""Make an official web build fit GitHub Pages' 100 MB-per-file limit.

Any .wasm file over the limit is replaced by a gzip copy (<name>.gz), and index.html is changed
to download that copy and unpack it in the browser (DecompressionStream). The page's two known
ways of loading the module are handled:
  PdfCraft:   init({ module_or_path: './x_bg.wasm' })
  LightCraft: WebAssembly.compileStreaming(fetch("./x_bg.wasm"))
If the page loads the file some other way, this stops with an error instead of publishing a
broken site. Usage: shrink-big-files.py <site dir>   (SHRINK_LIMIT_MB overrides the limit)
"""
import gzip
import os
import re
import shutil
import sys

site = sys.argv[1] if len(sys.argv) > 1 else "site"
limit = int(os.environ.get("SHRINK_LIMIT_MB", "99")) * 1024 * 1024
index = os.path.join(site, "index.html")

HELPER = (
    "<script>window.__gzFetch=(u)=>fetch(u).then((r)=>{"
    'if(!r.ok)throw new Error(u+": HTTP "+r.status);'
    'return new Response(r.body.pipeThrough(new DecompressionStream("gzip")),'
    '{headers:{"Content-Type":"application/wasm"}});});</script>'
)


def fail(msg):
    print(f"::error::{msg}")
    sys.exit(1)


with open(index, encoding="utf-8") as f:
    html = f.read()

big = []
for root, _, files in os.walk(site):
    for name in files:
        path = os.path.join(root, name)
        if os.path.getsize(path) > limit:
            big.append(path)

for path in big:
    rel = os.path.relpath(path, site).replace(os.sep, "/")
    if not rel.endswith(".wasm"):
        fail(f"{rel} is over the limit and isn't a .wasm file, so it can't be shrunk")
    size = os.path.getsize(path)
    with open(path, "rb") as src, gzip.GzipFile(path + ".gz", "wb", compresslevel=9, mtime=0) as dst:
        shutil.copyfileobj(src, dst, 1 << 20)
    os.remove(path)
    gz_size = os.path.getsize(path + ".gz")
    if gz_size > limit:
        fail(f"{rel} is still {gz_size / 1048576:.1f} MB after compression")

    q = re.escape("./" + rel)
    new = f'__gzFetch("./{rel}.gz")'
    html, n1 = re.subn(r"fetch\(\s*([\"'])" + q + r"\1\s*\)", lambda m: new, html)
    html, n2 = re.subn(r"(module_or_path\s*:\s*)([\"'])" + q + r"\2", lambda m: m.group(1) + new, html)
    html = re.sub(r"<link\b[^>]*href=([\"'])" + q + r"\1[^>]*>", "", html)  # preload of the old file
    if n1 + n2 == 0 or re.search(q + r"(?!\.gz)", html):
        fail(f"couldn't find how index.html loads {rel}; the page format may have changed")
    print(f"Compressed {rel}: {size / 1048576:.1f} MB -> {gz_size / 1048576:.1f} MB")

if big:
    html, n = re.subn(r"(<head\b[^>]*>)", lambda m: m.group(1) + "\n" + HELPER, html, count=1)
    if n != 1:
        fail("index.html has no <head>")
    with open(index, "w", encoding="utf-8") as f:
        f.write(html)
else:
    print("No files over the limit; nothing to change.")
