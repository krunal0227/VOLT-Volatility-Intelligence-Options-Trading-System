"""Build the hosted dashboard from saved research results and shared web assets."""
import gzip
import json
from pathlib import Path

from volt.reporting.dashboard import website_data, ASSETS, bundle, SCRIPTS, STYLES

HERE = Path(__file__).resolve().parent
OUTPUT = HERE / "public"


def public_data():
    data = website_data(public=True)
    for key in ("files", "experiments", "sources"):
        data.pop(key)
    return data


def build():
    OUTPUT.mkdir(exist_ok=True)
    html = (ASSETS / "dashboard.template.html").read_text()
    html = html.replace("<style>/* STYLE */</style>", '<link rel="stylesheet" href="style.css">')
    html = html.split('<script id="dataset"', 1)[0] + '<script type="module" src="loader.js"></script>\n</body>\n</html>\n'
    (OUTPUT / "index.html").write_text(html)
    for name in ("loader.js", "reports.js"):
        (OUTPUT / name).write_text((ASSETS / "core" / name).read_text())
    (OUTPUT / "app.js").write_text(bundle(SCRIPTS))
    (OUTPUT / "style.css").write_text(bundle(STYLES))
    payload = json.dumps(public_data(), separators=(",", ":"), allow_nan=False).encode()
    (OUTPUT / "research.bin").write_bytes(gzip.compress(payload, mtime=0))


if __name__ == "__main__":
    build()
