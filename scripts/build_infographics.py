# /// script
# requires-python = ">=3.11"
# dependencies = [
#     "opencv-python-headless>=4.10",
#     "playwright>=1.48",
#     "qrcode[pil]>=8.0",
# ]
# ///
"""Build the weekly A4 infographics under docs/infographics/.

Each template in docs/infographics/src/week-NN.html becomes one self-contained
page, docs/infographics/posters/week-NN-poster.html, with fonts, styles, and
the QR code inlined. The dependencies live in this header, so the course
project itself gains none. Rendering drives the installed Google Chrome.

Usage:
    # Draft: HTML only, with layout checks
    uv run --script scripts/build_infographics.py --week 1

    # Final: HTML, two 300 DPI PNGs, and a print-ready PDF
    uv run --script scripts/build_infographics.py --week 1 --final
"""

import argparse
import base64
import html
import io
import logging
import re
import textwrap
from pathlib import Path

import cv2
import qrcode
from playwright.sync_api import (
    Page,
    sync_playwright,
)
from qrcode.constants import ERROR_CORRECT_M

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s,p%(process)s,{%(filename)s:%(lineno)d},%(levelname)s,%(message)s",
)
logger = logging.getLogger(__name__)

REPO_DIR: Path = Path(__file__).resolve().parent.parent
SRC_DIR: Path = REPO_DIR / "docs" / "infographics" / "src"
OUT_DIR: Path = REPO_DIR / "docs" / "infographics" / "posters"
SITE_URL: str = "https://dsan6725.aa1603.georgetown.domains"

PAGE_IDS: tuple[str, str] = ("front", "back")
VIEWPORT: dict[str, int] = {"width": 900, "height": 1200}
DPI_SCALE: float = 3.125  # 96 CSS px per inch -> 300 DPI
A4_PIXELS: tuple[int, int] = (2481, 3509)
MAX_SLACK_PX: int = 40

FONTS: list[tuple[str, int, str]] = [
    ("Space Grotesk", 400, "space-grotesk-latin-400-normal.woff2"),
    ("Space Grotesk", 500, "space-grotesk-latin-500-normal.woff2"),
    ("Space Grotesk", 700, "space-grotesk-latin-700-normal.woff2"),
    ("Archivo", 700, "archivo-latin-700-normal.woff2"),
    ("Archivo", 900, "archivo-latin-900-normal.woff2"),
    ("JetBrains Mono", 400, "jetbrains-mono-latin-400-normal.woff2"),
    ("JetBrains Mono", 700, "jetbrains-mono-latin-700-normal.woff2"),
]

# Slack is the empty space above the footer, or above the bottom padding.
MEASURE_JS: str = """(id) => {
  const e = document.getElementById(id);
  const kids = [...e.children];
  const bottom = (n) => n.getBoundingClientRect().bottom;
  const foot = e.querySelector('.foot');
  const last = foot ? foot.previousElementSibling : kids[kids.length - 1];
  const limit = foot ? foot.getBoundingClientRect().top
                     : bottom(e) - parseFloat(getComputedStyle(e).paddingBottom);
  return {
    scroll: e.scrollHeight, client: e.clientHeight,
    slack: Math.round(limit - bottom(last)),
    clipped: [...e.querySelectorAll('pre, .box, h2')]
      .filter(n => n.scrollWidth > n.clientWidth + 1)
      .map(n => n.textContent.trim().slice(0, 50)),
  };
}"""


def _data_uri(
    data: bytes,
    mime: str,
) -> str:
    return f"data:{mime};base64,{base64.b64encode(data).decode('ascii')}"


def _font_css() -> str:
    rules = []
    for family, weight, filename in FONTS:
        uri = _data_uri((SRC_DIR / "fonts" / filename).read_bytes(), "font/woff2")
        rules.append(
            f"@font-face{{font-family:'{family}';font-weight:{weight};"
            f"font-display:block;src:url({uri}) format('woff2')}}"
        )
    return "\n".join(rules)


def _qr_uri(
    url: str,
) -> str:
    code = qrcode.QRCode(error_correction=ERROR_CORRECT_M, box_size=8, border=2)
    code.add_data(url)
    code.make(fit=True)
    buffer = io.BytesIO()
    image = code.make_image(fill_color="#071429", back_color="#FFFFFF")
    image.convert("RGB").save(buffer, format="PNG")
    return _data_uri(buffer.getvalue(), "image/png")


def _code_excerpt(
    match: re.Match[str],
) -> str:
    """Replace __CODE:<repo path>:<start>:<end>__ with those source lines."""
    path, start, end = match.group(1), int(match.group(2)), int(match.group(3))
    lines = (REPO_DIR / path).read_text(encoding="utf-8").splitlines()
    return html.escape(textwrap.dedent("\n".join(lines[start - 1 : end])))


def _lecture_url(
    week: int,
) -> str:
    return f"{SITE_URL}/lectures/week{week}.html"


def _build_html(
    week: int,
    url: str,
) -> Path:
    source = (SRC_DIR / f"week-{week:02d}.html").read_text(encoding="utf-8")
    source = re.sub(r"__CODE:([^:]+):(\d+):(\d+)__", _code_excerpt, source)
    source = source.replace("__CSS__", (SRC_DIR / "poster.css").read_text(encoding="utf-8"))
    source = source.replace("__FONTS__", _font_css())
    source = source.replace("__QR__", _qr_uri(url))

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    dest = OUT_DIR / f"week-{week:02d}-poster.html"
    dest.write_text(source, encoding="utf-8")
    logger.info(f"wrote {dest.relative_to(REPO_DIR)}")
    return dest


def _check_layout(
    page: Page,
) -> bool:
    ok = True
    for page_id in PAGE_IDS:
        result = page.evaluate(MEASURE_JS, page_id)
        logger.info(f"{page_id}: {result}")
        if result["scroll"] > result["client"] or result["slack"] < 0 or result["clipped"]:
            logger.error(f"{page_id}: content is clipped; trim the copy")
            ok = False
        elif result["slack"] > MAX_SLACK_PX:
            logger.warning(f"{page_id}: {result['slack']}px of empty space")
    return ok


def _check_png(
    path: Path,
    url: str,
) -> bool:
    image = cv2.imread(str(path))
    size = (image.shape[1], image.shape[0])
    decoded = cv2.QRCodeDetector().detectAndDecode(image)[0]
    logger.info(f"{path.name}: {size[0]}x{size[1]}, QR -> {decoded or 'not found'}")
    return size == A4_PIXELS and decoded == url


def _render(
    poster: Path,
    url: str,
    image_dir: Path,
    with_pdf: bool,
) -> bool:
    with sync_playwright() as driver:
        browser = driver.chromium.launch(channel="chrome")
        page = browser.new_page(viewport=VIEWPORT, device_scale_factor=DPI_SCALE)
        page.goto(poster.as_uri())
        page.evaluate("document.fonts.ready")
        ok = _check_layout(page)
        for page_id in PAGE_IDS:
            png = image_dir / f"{poster.stem}-{page_id}.png"
            page.locator(f"#{page_id}").screenshot(path=png)
            ok = _check_png(png, url) and ok
        if with_pdf:
            page.emulate_media(media="print")
            page.pdf(
                path=poster.with_suffix(".pdf"),
                print_background=True,
                prefer_css_page_size=True,
            )
            logger.info(f"wrote {poster.stem}.pdf")
        browser.close()
    return ok


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Build a weekly A4 infographic",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="Example:\n    uv run --script scripts/build_infographics.py --week 1 --final",
    )
    parser.add_argument("--week", type=int, required=True, help="Week number, 1 to 13")
    parser.add_argument("--final", action="store_true", help="Also write the PNGs and the PDF")
    parser.add_argument(
        "--preview-dir",
        type=Path,
        default=REPO_DIR / ".scratchpad" / "infographics",
        help="Where draft PNGs go (default: .scratchpad/infographics)",
    )
    return parser.parse_args()


def main() -> None:
    """Build one poster and fail if any check does."""
    args = _parse_args()
    url = _lecture_url(args.week)
    poster = _build_html(args.week, url)
    image_dir = OUT_DIR if args.final else args.preview_dir
    image_dir.mkdir(parents=True, exist_ok=True)
    if not _render(poster, url, image_dir, with_pdf=args.final):
        raise SystemExit("Poster checks failed; see the log above")


if __name__ == "__main__":
    main()
