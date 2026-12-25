"""Render the bundled HEXVEIL operator guide using the standard library."""

from pathlib import Path
from html import escape
import re
from veil import VERSION

ROOT = Path(__file__).resolve().parent
STYLE = """
:root{color-scheme:dark;--bg:#0d0e12;--edge:#292b34;--text:#f3f5fa;--muted:#bbc1cf;--red:#ff5367}
*{box-sizing:border-box}
body{background:var(--bg);color:var(--text);font:16px/1.68 system-ui,sans-serif;margin:0}
main{display:grid;grid-template-columns:240px minmax(0,740px);gap:7vw;width:min(1120px,91vw);margin:auto;padding:48px 0 92px}
nav{position:sticky;top:44px;align-self:start;max-height:90vh;overflow:auto}
nav a{display:block;padding:9px 0;color:var(--muted);text-decoration:none;font-size:14px;border-bottom:1px solid var(--edge)}
nav a:hover,a:hover{color:white}
nav b,small,nav span{font:600 12px/1.5 monospace;letter-spacing:1.2px;color:var(--red)}
nav b{display:block;margin:0 0 19px}nav span{margin-right:10px}
h1{letter-spacing:-2px;font-size:clamp(35px,4vw,54px);line-height:1.07;margin:13px 0 20px}
h2{font-size:26px;line-height:1.28;letter-spacing:-.6px;margin:0 0 12px}
header{display:flex;align-items:center;justify-content:space-between;gap:12px}
img{width:22%;filter:drop-shadow(0 10px 26px #f5254433)}
section{border-top:1px solid var(--edge);margin-top:34px;padding-top:34px;scroll-margin-top:10px}
p,li{color:var(--muted);overflow-wrap:anywhere}strong{color:var(--text)}
a{color:#ff8a99}ul{padding-left:20px}li{margin-bottom:12px}
code,pre{font:14px/1.65 ui-monospace,Consolas,monospace}
code{background:#1e2129;color:#e8ebf1;border-radius:4px;padding:2px 5px}
pre{white-space:pre-wrap;overflow-wrap:anywhere;color:#f3f4fb;padding:18px 20px;margin:0}
.block{border:1px solid #353744;background:#15171d;border-radius:10px;overflow:hidden;margin:21px 0}
.bar{display:flex;align-items:center;justify-content:space-between;padding:7px 15px;border-bottom:1px solid var(--edge)}
button{border:1px solid #4a4e59;background:#22242d;color:white;border-radius:5px;cursor:pointer;padding:5px 12px}
button:hover{border-color:var(--red)}
@media(max-width:840px){main{display:flex;flex-direction:column;gap:27px;padding-top:24px}nav{position:static;max-height:none;display:grid;grid-template-columns:1fr 1fr;gap:0 14px}nav b{grid-column:1/-1;margin:0 0 8px}nav a{font-size:13px}nav span{display:none}h1{font-size:34px}pre{font-size:13px}}
@media print{*{background:white!important;color:black!important}nav,button{display:none}main{display:block;width:auto;padding:0}body{font-size:11pt}.block{break-inside:avoid}h2{break-after:avoid}}
"""
SCRIPT = """
for(const button of document.querySelectorAll('button')){
 button.onclick=async()=>{
 const pre=button.parentNode.nextElementSibling;
 try{
 await navigator.clipboard.writeText(pre.textContent);
 button.textContent='Copied';
 }catch{
 const range=document.createRange();range.selectNodeContents(pre);
 const selection=window.getSelection();selection.removeAllRanges();selection.addRange(range);
 button.textContent='Selected · Ctrl+C';
 }
 setTimeout(()=>button.textContent='Copy',2400)
 }
}
"""


def inline(s):
    s = escape(s)
    s = re.sub(r"`([^`]+)`", r"<code>\1</code>", s)
    s = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", s)
    return re.sub(
        r"\[([^\]]+)\]\((https://[^)]+)\)", r'<a rel="noreferrer" href="\2">\1</a>', s
    )


def render():
    text = (ROOT / "GUIDE.md").read_text(encoding="utf8").strip()
    parts = text.split("\n## ")
    nav = []
    body = []
    for i, part in enumerate(parts, 0):
        title, content = part.split("\n", 1)
        if i:
            nav.append(f'<a href="#step-{i}"><span>{i:02}</span>{escape(title)}</a>')
            body.append(f'<section id="step-{i}"><h2>{escape(title)}</h2>')
        else:
            body.append(
                f'<header><div><small>NETRINIX / KALI LINUX / {VERSION}</small><h1>{escape(title[2:])}</h1></div><img src="veil/hexveil.png" alt="HEXVEIL"></header>'
            )
        for block in content.strip().split("\n\n"):
            if block.startswith("```bash"):
                code = escape(block.split("\n", 1)[1].removesuffix("\n```"))
                body.append(
                    '<div class="block"><div class="bar"><small>BASH</small><button>Copy</button></div><pre>'
                    + code
                    + "</pre></div>"
                )
            elif block.startswith("- "):
                body.append(
                    "<ul>"
                    + "".join(
                        "<li>" + inline(x[2:]) + "</li>" for x in block.splitlines()
                    )
                    + "</ul>"
                )
            else:
                body.append("<p>" + inline(block) + "</p>")
        if i:
            body.append("</section>")
    return f"""<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>HEXVEIL · Field guide</title><style>{STYLE}</style>
<main><nav><b>FIELD GUIDE</b>{"".join(nav)}</nav><article>{"".join(body)}</article></main>
<script>{SCRIPT}</script></html>"""


if __name__ == "__main__":
    (ROOT / "Guide.html").write_text(render(), encoding="utf8", newline="\n")
