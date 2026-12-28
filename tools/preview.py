"""Export the public walkthrough to a single offline HTML file with embedded local assets."""
import base64
import re
from pathlib import Path
import sys

WEB = Path(__file__).resolve().parents[1] / "web"


def read(name):
    return (WEB / name).read_text(encoding="utf-8")


def data_uri(path):
    mime = "image/svg+xml" if path.endswith(".svg") else "image/png"
    encoded = base64.b64encode((WEB / path).read_bytes()).decode()
    return f"data:{mime};base64,{encoded}"


def build():
    page = read("index.html")
    styles = []
    for name in ("orbit", "shared", "site", "tour", "demo"):
        styles.append(re.sub(r"@import [^;]*;", "", read(name + ".css")))
    styles.append("""
    dialog { background:#141416; color:white; padding:32px; border:1px solid #464649;
             border-radius:16px; max-width:min(650px,90vw); max-height:80vh }
    dialog::backdrop { background:#000c }
    dialog h2,dialog h1 { font-size:34px; margin-block:22px }
    dialog p, dialog li { font-size:16px; line-height:1.6; color:#ccc; margin-bottom:16px }
    dialog a:not(.btn) { color:#ff897e }
    dialog pre { overflow:auto; font-size:14px }
    dialog .close { display:block; position:sticky; top:0; margin-left:auto; padding:10px 16px;
                     border-radius:30px; border:1px solid #333; background:#221d1d }
    dialog code { color:#ffb0a5 }
    """)
    page = re.sub(r'  <link rel="(preload|stylesheet)".*?>\n', '', page)
    page = page.replace('<script type="module" src="/site.js"></script>', "<style>" + "\n".join(styles) + "</style>")
    # Shared helpers are module-local. Preserve an isolated scope for every page script.
    scripts = [read("app-ui.js").replace("export ", "")]
    for name in ("cursor", "sky", "tour", "architecture", "demo", "site"):
        source = re.sub(r"^import .*?$", "", read(name + ".js"), flags=re.M)
        scripts.append(";(() => {\n" + source + "\n})()")
    guide = read("docs.html").split("<article>")[1].split("</article>")[0]
    extra = """
    <dialog id="guide"><button class="close" autofocus>Close</button>""" + guide + """</dialog>
    <dialog id="start-local">
      <button class="close" autofocus>Close</button>
      <h2>Launch the workspace</h2>
      <p>This preview runs offline. To use the database, open <strong>Start InteropX.cmd</strong> in the interopx folder or run <code>python run.py --open</code> there with Python 3.11 or newer.</p>
      <p>If your server is already running, continue directly to the selected page.</p>
      <a class="btn primary" id="launch-link" href="http://127.0.0.1:8765/app">Open local workspace</a>
    </dialog>
    """
    scripts.append("""
    document.addEventListener('click',e=>{
      const dialog = e.target.closest('dialog')
      if(e.target.closest('.close')) return dialog.close()
      const href = e.target.closest('a')?.getAttribute('href')
      if(!href || !href.startsWith('/')) return
      e.preventDefault()
      dialog?.close()
      if(href==='/') return scrollTo(0,0)
      if(href==='/docs.html') return document.querySelector('#guide').showModal()
      document.querySelector('#launch-link').href = 'http://127.0.0.1:8765'+href
      document.querySelector('#start-local').showModal()
    })
    """)
    page = page.replace("</body>", extra + '<script type="module">\n' + "\n".join(scripts) + "\n</script></body>")
    return re.sub(r"/(assets/[A-Za-z.]+)", lambda m: data_uri(m[1]), page)


if __name__ == "__main__":
    Path(sys.argv[1]).write_text(build(), encoding="utf-8")
