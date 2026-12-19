"""Convert editable SVG into a print-width PDF using system Cairo and librsvg."""

import cairo
import gi

gi.require_version("Rsvg", "2.0")
from gi.repository import Rsvg  # noqa: E402

image = Rsvg.Handle.new_from_file("framework.svg")
size = Rsvg.Rectangle()
size.width = 468
size.height = size.width * 332 / 934
with cairo.PDFSurface("framework.pdf", size.width, size.height) as surface:
    surface.restrict_to_version(cairo.PDF_VERSION_1_5)
    image.render_document(cairo.Context(surface), size)
