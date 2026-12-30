"""Build the hosted dashboard from saved research results and shared web assets."""
import gzip
import json
from pathlib import Path
import shutil

from volt.reporting.dashboard import website_data

HERE = Path(__file__).resolve().parent
ASSETS = HERE.parents[1] / "src/volt/website"
OUTPUT = HERE / "public"


def public_data():
    data = website_data()
    for key in ("files", "experiments", "sources"):
        data.pop(key)
    columns = ("date", "equity", "cash", "excess", "drawdown", "implied", "forecast")
    for book in data["markets"].values():
        book["ledger"] = [{key: row[key] for key in columns} for row in book["ledger"]]
    for key in ("history", "term", "sessions"):
        data[key] = [row for row in data[key] if row.get("date", row.get("QUOTE_DATE")) >= "2021-01-01"]
    return data


def build():
    OUTPUT.mkdir(exist_ok=True)
    html = (ASSETS / "index.html").read_text()
    html = html.replace("<style>/* STYLE */</style>", '<link rel="stylesheet" href="style.css">')
    html = html.split('<script id="dataset"', 1)[0] + '<script type="module" src="loader.js"></script>\n</body>\n</html>\n'
    (OUTPUT / "index.html").write_text(html)
    for name in ("app.js", "loader.js", "reports.js", "style.css"):
        shutil.copyfile(ASSETS / name, OUTPUT / name)
    payload = json.dumps(public_data(), separators=(",", ":"), allow_nan=False).encode()
    (OUTPUT / "research.bin").write_bytes(gzip.compress(payload, mtime=0))


if __name__ == "__main__":
    build()
