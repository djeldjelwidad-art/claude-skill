"""Bundle index.html + data.js + audio into one self-contained HTML file."""
import base64, os, re, sys
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
out = sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, "Deutsch-A1-Pruefungen.html")
html = open(os.path.join(ROOT, "index.html"), encoding="utf-8").read()
data = open(os.path.join(ROOT, "data.js"), encoding="utf-8").read()
def emb(m):
    b = open(os.path.join(ROOT, m.group(1)), "rb").read()
    return '"data:audio/mpeg;base64,' + base64.b64encode(b).decode() + '"'
data = re.sub(r'"(audio/[\w.]+\.mp3)"', emb, data)
html = html.replace('<script src="data.js"></script>', "<script>\n" + data.replace("</script", "<\\/script") + "\n</script>")
open(out, "w", encoding="utf-8").write(html)
print(out, os.path.getsize(out) // 1024, "KB")
