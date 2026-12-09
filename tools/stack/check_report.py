import functools
import json
import logging
import pathlib
import sys
import threading
from html.parser import HTMLParser
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from typing import Any
from urllib import error, request

logger = logging.getLogger(__name__)

REPO_ROOT = pathlib.Path(__file__).parents[2]
WEB_OUTPUT = REPO_ROOT / "apps" / "web" / "out"
DATA_FIXTURES = REPO_ROOT / "data" / "fixtures"

# What `Number()` makes of the two large fixture values (2^53 + 1 and the int64
# maximum). The exact values must appear in the page; these must not.
LOSSY_FORMS = ("9007199254740992", "9223372036854776000")


class TableParser(HTMLParser):
    def __init__(self, table_id):
        super().__init__()
        self.table_id = table_id
        self.on_table = False
        self.on_row = False
        self.on_cell = False

        self.table = []
        self.current_row = []
        self.cell_content = []

    def handle_starttag(self, tag, attrs):
        attributes = dict(attrs)

        if tag == "table" and attributes.get("id") == self.table_id:
            self.on_table = True

        elif self.on_table:
            if tag == "tr":
                self.on_row = True
                self.current_row = []
            elif tag in ("td", "th") and self.on_row:
                self.on_cell = True
                self.cell_content = []

    def handle_data(self, data):
        if self.on_cell:
            clean = data.strip()
            if clean:
                self.cell_content.append(clean)

    def handle_endtag(self, tag):
        if not self.on_table:
            return

        if tag in ("td", "th") and self.on_cell:
            self.on_cell = False
            self.current_row.append(" ".join(self.cell_content))

        elif tag == "tr" and self.on_row:
            self.on_row = False
            self.table.append(self.current_row)

        elif tag == "table":
            self.on_table = False


def _get_report_html(errors: list[str]) -> str | None:
    report_path = WEB_OUTPUT / "docs" / "synthetic" / "index.html"

    if not report_path.exists():
        errors.append("Synthetic report not found")
        return None

    with open(report_path, encoding="utf-8", errors="ignore") as f:
        html = f.read()

    return html


def _get_raw_table(html: str, errors: list[str]) -> dict:
    table: dict[str, Any] = {}
    try:
        parser = TableParser("synthetic-table")
        parser.feed(html)
        for ix, row in enumerate(parser.table):
            if ix == 0:
                table.setdefault("columns", row)
            else:
                table.setdefault("rows", []).append(row)
    except Exception as e:
        errors.append(f"Error parsing synthetic report: {e}")
        return {}

    return table


def _get_expected_table(errors: list[str]) -> dict:
    expected_path = DATA_FIXTURES / "report.expected.json"

    if not expected_path.exists():
        errors.append(f"Expected table not found: {expected_path}")
        return {}

    with open(expected_path) as f:
        expected = json.load(f)

    return expected


def _check_lossy_forms(html: str, errors: list[str]) -> None:
    for form in LOSSY_FORMS:
        if form in html:
            errors.append(
                f"Lossy integer {form} found in the page: a value went through Number()"
            )


class FormulaParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.on_katex = False
        self.on_formula = False
        self.formula = ""

    def handle_starttag(self, tag, attrs):
        attributes = dict(attrs)
        if attributes.get("class") == "katex":
            self.on_katex = True

        elif self.on_katex:
            if tag == "annotation":
                self.on_formula = True
                self.formula = ""

    def handle_data(self, data):
        clean = data.strip()
        if clean and self.on_formula:
            self.formula = clean

    def handle_endtag(self, tag):
        if not self.on_katex:
            return

        if self.on_formula and tag == "annotation":
            self.on_katex = False
            self.on_formula = False


def _get_katex_formula(html: str, errors: list[str]) -> str | None:
    try:
        parser = FormulaParser()
        parser.feed(html)
        formula = parser.formula
        if not formula:
            errors.append("No katex formula found")
            return None
        if "$$" in formula:
            errors.append("Katex formula should not contain $$ symbols")
            return None
        if formula != r"\bar{x} = \frac{1}{n}\sum_{i=1}^{n} x_i":
            errors.append(f"Katex formula does not match expected: {formula}")
            return None
        return formula
    except Exception as e:
        errors.append(f"Error parsing katex formula: {e}")
        return None


class ResourcesParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.script = None
        self.stylesheet = None

    def handle_starttag(self, tag, attrs):
        attributes = dict(attrs)

        if tag == "script" and self.script is None:
            if "src" in attributes:
                self.script = attributes["src"]

        elif tag == "link" and self.stylesheet is None:
            if attributes.get("rel") == "stylesheet" and "href" in attributes:
                self.stylesheet = attributes["href"]


def _serve_out_folder(errors: list[str]) -> dict | None:
    host = "127.0.0.1"
    server = ThreadingHTTPServer(
        (host, 0),
        functools.partial(SimpleHTTPRequestHandler, directory=WEB_OUTPUT),
    )
    server_thread = threading.Thread(target=server.serve_forever)

    try:
        server_thread.start()
        port = server.server_address[1]
        url = f"http://{host}:{port}"
        with request.urlopen(f"{url}/docs/synthetic/", timeout=5) as response:
            status = response.getcode()
            if status != 200:
                errors.append("Synthetic report not found")
            content = response.read().decode("utf-8", errors="ignore")

        parser = ResourcesParser()
        parser.feed(content)
        script = parser.script
        if script is None:
            errors.append("No script found on HTML page")
        else:
            with request.urlopen(f"{url}{script}", timeout=5) as response:
                status = response.getcode()
                body = response.read().decode("utf-8", errors="ignore")
                if status != 200 or not body:
                    errors.append(
                        f"{status}: Report script {script} not found. Body: {body}"
                    )

        stylesheet = parser.stylesheet
        if stylesheet is None:
            errors.append("No stylesheet found on HTML page")
        else:
            with request.urlopen(f"{url}{stylesheet}", timeout=5) as response:
                status = response.getcode()
                body = response.read().decode("utf-8", errors="ignore")
                if status != 200 or not body:
                    errors.append(
                        f"{status}: Report stylesheet {stylesheet} not found. "
                        "Body: {body}"
                    )

        table = _get_raw_table(content, errors)
        logger.info(
            f"Table rows checked: {len(table['rows'] if table else [])}. "
            f"HTML bytes: {len(content)}."
        )
        return table
    except error.URLError as e:
        errors.append(f"Error connecting to server: {e.reason}")
    except KeyboardInterrupt as e:
        errors.append(f"Keyboard interrupt: {e}")
    except Exception as e:
        errors.append(f"Error serving out folder: {e}")

    finally:
        server.shutdown()
        server.server_close()
        server_thread.join()


def _print_result(errors: list[str]) -> None:
    if not errors:
        logger.info("All report checks passed")
        return

    for e in errors:
        logger.error(e)


def check_report() -> int:
    errors: list[str] = []
    html = _get_report_html(errors)
    if html is None:
        _print_result(errors)
        return 1

    table = _get_raw_table(html, errors)
    expected = _get_expected_table(errors)
    if table != expected:
        errors.append("Table does not match expected")

    _check_lossy_forms(html, errors)
    _get_katex_formula(html, errors)
    live_table = _serve_out_folder(errors)
    if live_table != table:
        errors.append("Live report table does not generated report table")

    _print_result(errors)

    return 1 if errors else 0


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(levelname)s - %(message)s")
    sys.exit(check_report())
