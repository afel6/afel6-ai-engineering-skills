---
name: document-ingestion-and-ocr
description: "Use when ingesting PDFs or scanned pages into a search or RAG index and the text must be trusted: layout-parse failures, multi-column OCR reading order, table extraction by cell boxes, figure-caption linking, OCR confidence floors. Not for creating or editing PDFs (pdf), or for voice-agent latency."
---

# Document Ingestion and OCR

This skill checks that an ingested PDF or scanned page can be trusted before its text enters an index: layout parsing, multi-column reading order, tables by cell boxes, figure-caption links and OCR confidence. An ingested document is guilty until its layout checks pass. Typed fields pulled out of the checked text with an LLM (an invoice total, a contract date) belong to `structured-extraction`.

## Get a layout.json with boxes

- Give the checker one JSON object: `doc_id`, and `pages[]`. Each page has `page`, `blocks[]` (`id`, `text`, `x0`, `y0`, `x1`, `y1`, `type` of text, table, figure, caption, header or footer, optional `confidence` 0-1, optional `column` as a JSON integer, where 1.0 or "1" fails DOC-06), `tables[]` (`id`, box, `cells[]` with `row`, `col`, optional `row_span` and `col_span`, box, `text`), `figures[]` (`id`, box, optional `caption_id`) and `captions[]` (`id`, `text`, box). Boxes are `x0`, `y0`, `x1`, `y1` in points with y growing downward. Blocks are read in list order as the reading order.
- Map the parser's block types to the six above before the run (a paragraph, title or list item is text). A block with no `type` is read as text; an unknown block type fails as DOC-06, because the checker would otherwise skip its overlap check without saying so. `id` is optional: a block without one is named by its position.
- Write a small adapter from your parser's output, because no parser emits this shape directly.
- For a born-digital PDF, read PyMuPDF `page.get_text("dict")`: its blocks carry a `bbox` of (x0, y0, x1, y1) in points with y downward. It gives no OCR confidence, column numbers, figure-caption pairs or table cells, so add those yourself; without column numbers the checker runs no reading-order check on that page, so log the page as unchecked.
- For a scanned page, run `tesseract page.png out tsv`, which writes one row per word with left, top, width, height and conf. Set x0=left, y0=top, x1=left+width, y1=top+height; convert pixels to points (points = pixels x 72 / DPI) so the 40-point caption distance means what it says; divide conf by 100 to get 0-1. Rows with conf -1 are page, block, paragraph and line rows, not words: use them to group words into blocks, never as a confidence.
- Take tables and figures from your table extractor and parser. If you leave `tables[]` or `figures[]` empty, the checker has nothing to check for them: say so in the ingestion log.

## Catch layout parsing failures first

- Run the layout check on every ingested document before the text enters any index: run `python "${CLAUDE_SKILL_DIR}/scripts/doc-layout-check.py" layout.json` and read the DOC-01 to DOC-07 findings in the output, which name the page, the blocks and the reason. Add `--json` for machine output; `--self-test` runs the checker on one clean and one broken built-in layout. Scripts need Python 3.10+ (`python` on Windows; use `python3` if `python` is missing).
- Exit code 0 means no check failed and 1 means one did; `--strict` makes warnings fail too. Exit code 2 means the layout file could not be used: missing, or not UTF-8 text (a UTF-8 byte-order mark is accepted), or that an option is outside its range. Exit code 3 means the script itself crashed. Treat either result as not checked and report the error text.
- Treat two text blocks printed on top of each other as a failed parse, never as a real layout: the checker flags them as DOC-01 when their overlap covers more than 10 percent of the smaller block, and you fix the parser for that page or drop the page instead of indexing both texts.
- Treat a block with no usable bounding box as a failed parse, because no later check can trust geometry it cannot see: the checker flags it as DOC-06, and you give every block x0, y0, x1 and y1 with x1 greater than x0 and y1 greater than y0 before you trust anything else on the page.
- Treat a document with no pages, or a page with no blocks, as a failed gate, not a pass: the checker flags it as DOC-06, because there is nothing to check and a pass would be a lie.
- Check headers and footers separately from body text, because repeated header text leaks into every page's content when the parser does not mark it: label header and footer blocks with their type, keep them out of the body flow, and confirm a repeated line appears once in the index, not once per page.
- Check hyphenation across line breaks before you index, because a word split as "infor-" and "mation" is two tokens that match nothing: rejoin a hyphen at a line end with the next line's first word when the joined word appears in the document's vocabulary, and log every rejoin so a wrong join stays visible.

## Stop multi-column OCR from mixing columns

- Read one column to its end before starting the next, because the classic multi-column corruption is the text of two columns interleaved into one flow, and a reader cannot tell where the mix happened after the fact.
- Give every block a column number when the page has more than one column, and check the reading order against it: the checker flags DOC-02 when a column reappears after another column intervened, and you fix the reading order so each column reads to its end before the next begins.
- A full-width block with no column number (a heading, table or figure that spans the columns and lies below their blocks) ends a band: the columns may start again under it without a DOC-02 finding. A column block read after it that starts above it (a page footer read between two columns, for example) fails DOC-02.
- Test column handling with a document you built yourself: write a two-column page where the left column says one thing and the right column says another, run the parser, and confirm the output reads the left column first and the right column second with no sentence from one column inside the other.
- Treat a page where columns have no labels as unchecked, not as correct: without column numbers the checker cannot test the order, and you say so in the ingestion log instead of claiming the order was verified.
- Check the reading order after every parser change, because a parser upgrade that changes block order corrupts every multi-column document at once, and the failure looks like bad retrieval rather than bad ingestion.

## Extract tables by their boxes, not by their text

- Extract a table from its cell bounding boxes, because text order alone cannot tell which cell belongs to which row and column once a cell wraps or spans.
- Check that no two cells in one table overlap, that every row holds the same effective column count once spans are counted, and that no cell extends outside the table box: the checker flags all three as DOC-03, and a ragged row usually means a merged cell was missed or a row was split. A table with no usable box of its own also fails as DOC-03, because no cell can be checked against its edges.
- Treat a merged or spanning cell as a cell with its full span recorded, not as two cells or as a missing cell: record the row span and column span on the cell, and confirm the row counts still agree after the span is counted.
- Check numeric alignment inside table cells before you trust a number from a table, because a right-aligned number read into the wrong column becomes a wrong value attached to the right label: confirm each numeric cell sits under its header's box, and reject the table when a number's box overlaps the neighbouring column.
- Keep the table header inside every extracted row, because a row without its header is a set of numbers with no meaning, and a downstream answer cannot cite a header it never received.
- Test table extraction with a table you built yourself: a table with a merged header cell, a wrapped cell, and a number in every cell, run through the extractor, and confirm every cell lands in its row and column with its header attached.

## Link every figure to its caption

- Link every figure to its caption before the document enters the index, because an uncaptioned figure cannot be cited, and a figure cited to the wrong caption is worse than no figure at all.
- Check that each figure has a caption on the same page whose text starts with "Figure", "Fig." or the Arabic "شكل" and whose box lies within the pre-registered caption distance of the figure's box: the checker flags a figure with no such caption as DOC-04, with a default distance of 40 points that you set for your documents before the run and record beside the result.
- Link by caption id when the distance rule cannot decide, for example when two figures sit close together, and record the caption id on the figure: the checker accepts a figure linked by `caption_id` whatever the caption's distance or text, so it checks nothing about that pair.
- Have a human read every id-linked pair, plus a sample of distance-linked pairs on every new document type, because the checker only tests that a caption exists and sits nearby.
- Record a figure with no caption as uncaptioned in the ingestion log, instead of dropping it silently: a dropped figure is a gap nobody can see, and a logged one is a gap the team can close.

## Run the layout check

- Run the checker on the parsed layout JSON, not on the PDF: the checker reads blocks, tables, figures and captions with their boxes, and it cannot run OCR or parse a PDF itself.
- Pre-register the OCR confidence floor and the caption distance before the run, and record them beside the result: the script defaults are 0.80 for confidence and 40 points for caption distance, and those defaults are floors in the script, not measured optima, so set them for your documents instead of accepting them blindly.
- Treat a block below the confidence floor as a warning, not a failure: the checker flags it as DOC-05, and you re-run OCR on that block or have a human read it, because low-confidence text is where OCR errors hide.
- Write confidence as a number between 0 and 1. Anything else (97 on a 0-100 scale, -1, a string) fails as DOC-06, because read as a number it would pass any floor. Set the floor and the caption distance with `--min-confidence` and `--caption-distance`.
- Treat a block with no confidence value as unchecked, not as passing: the checker warns about it as DOC-05, and you record a confidence for every block or treat the blocks as unchecked.
- Read the DOC-07 summary in the output for the counts the verdict rests on: blocks, pages, tables, figures, and blocks below the confidence floor.
- Remember what a passing run does not prove: the extracted text can still be wrong, the reading order can still be wrong in ways the checker cannot see, and a caption can still describe the wrong figure. A passing run means only that the implemented checks passed.

## Check before you ship

- Confirm the layout check passes on the ingested documents, and the DOC-07 summary counts are beside the release.
- Confirm every figure is linked to its caption or logged as uncaptioned, and every table's rows agree in effective column count once spans are counted.
- Confirm a multi-column sample was read in column order by a human, not only by the checker.
- Confirm the limits are stated in the release notes, including which pages, tables or figures were dropped or left unchecked.
