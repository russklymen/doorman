"""Read a resume PDF and separate what a human would see from what only a machine would."""
from dataclasses import dataclass, field

import pymupdf

MIN_FONT = 4.0
MIN_CONTRAST = 0.15  # difference in brightness between text and what is painted behind it


@dataclass
class Doc:
    visible: str
    hidden: list[tuple[str, str]] = field(default_factory=list)  # (reason, text)

    @property
    def everything(self) -> str:
        return "\n".join([self.visible, *(t for _, t in self.hidden)])


def _brightness(rgb) -> float:
    return 0.299 * rgb[0] + 0.587 * rgb[1] + 0.114 * rgb[2]


def _background(point, fills) -> float:
    """Brightness of the last filled shape painted under the point; the page itself is white."""
    level = 1.0
    for rect, colour in fills:
        if point in rect:
            level = _brightness(colour)
    return level


def read_pdf(data: bytes) -> Doc:
    visible, hidden = [], []
    with pymupdf.open(stream=data, filetype="pdf") as pdf:
        for key, value in (pdf.metadata or {}).items():
            if value and key not in ("format", "encryption", "creationDate", "modDate", "producer", "creator"):
                hidden.append(("metadata", value))
        for page in pdf:
            fills = [(d["rect"], d["fill"]) for d in page.get_drawings() if d.get("fill")]
            # An infinite clip keeps text placed outside the page, which the default silently drops.
            blocks = page.get_text("dict", clip=pymupdf.INFINITE_RECT())["blocks"]
            for line in (ln for b in blocks for ln in b.get("lines", [])):
                seen = []
                for span in line["spans"]:
                    text, box = span["text"], pymupdf.Rect(span["bbox"])
                    if not text.strip():
                        seen.append(text)
                        continue
                    rgb = [c / 255 for c in pymupdf.sRGB_to_rgb(span["color"])]
                    centre = pymupdf.Point((box.x0 + box.x1) / 2, (box.y0 + box.y1) / 2)
                    if centre not in page.rect:
                        hidden.append(("off_page", text))
                    elif span["size"] < MIN_FONT:
                        hidden.append(("tiny_font", text))
                    elif abs(_brightness(rgb) - _background(centre, fills)) < MIN_CONTRAST:
                        hidden.append(("no_contrast", text))
                    else:
                        seen.append(text)
                if "".join(seen).strip():
                    visible.append("".join(seen))
    return Doc("\n".join(visible), hidden)
