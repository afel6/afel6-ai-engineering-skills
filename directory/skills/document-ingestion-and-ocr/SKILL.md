---
name: document-ingestion-and-ocr
description: "Use when ingesting PDFs or scanned pages into a search or RAG index and the text must be trusted: layout parsing, multi-column OCR reading order, table extraction by cell boxes, figure-caption links, OCR confidence floors. Not for creating or editing PDFs (pdf), or for voice-agent latency."
---

# Document Ingestion and OCR

Review parsed PDF and scanned-page layouts before their text enters an index. Focus on geometry, reading order, tables, figure captions and OCR confidence. An ingested document is not trustworthy until its layout has been reviewed. Typed fields extracted from checked text with an LLM belong to `structured-extraction`.

This bundle contains no executable layout checker. Adapt the manual review below to the parser and source documents in use.

## Prepare a layout record

Use one JSON object per document with `doc_id` and `pages[]`. Each page should have a page number and `blocks[]`; each block should include an id, text, bounding box (`x0`, `y0`, `x1`, `y1`), and a type such as text, table, figure, caption, header or footer. Coordinates use points with y increasing downward. Include OCR `confidence` from 0 to 1 when available, and a `column` number for multi-column pages. Keep blocks in reading order.

Record tables as `tables[]` with an id, bounding box and `cells[]`; each cell should have row and column, optional row and column spans, bounding box and text. Record `figures[]` with an id, bounding box and optional `caption_id`, and captions with an id, text and bounding box.

Write an adapter from the parser's output if needed. For a born-digital PDF, PyMuPDF's page text extraction in dict mode provides block boxes but not OCR confidence, column numbers, figure-caption links or table cells; add the missing annotations. For scanned pages, Tesseract TSV provides word boxes in pixels and a confidence score from 0 to 100. Convert pixels to points using `points = pixels * 72 / DPI`, divide confidence by 100, and use page/block/line rows to group words rather than treating their confidence of -1 as a word score.

Map parser block types to the layout types before review. A paragraph, title or list item is text. Treat unknown or missing types, unusable geometry and missing annotations as unresolved rather than silently accepting them.

## Review layout and reading order

- Inspect the page and compare parsed boxes with the visible content. Reject overlapping text blocks when they duplicate content or obscure the intended layout. A useful review trigger is overlap covering more than 10 percent of the smaller block.
- Require each box to have `x1 > x0` and `y1 > y0`. A page with no pages or a page with no blocks has no evidence to pass.
- Mark headers and footers separately from body text, keep them out of the body flow, and confirm repeated header text is not indexed once per page.
- Review hyphenation at line breaks. Rejoin a split word only when the joined form is supported by the document vocabulary, and record the repair.
- On a multi-column page, label blocks by column and read one column to its end before the next. A full-width heading or table can separate reading-order bands; check that blocks from above it are not placed after blocks below it.
- Test each new parser or parser version on a deliberately constructed two-column page with distinct content in each column. Compare the parsed order with the page and repeat after any layout change.
- A page without column labels is unchecked, not verified. Record this limitation in the ingestion log.

## Review tables

- Use cell bounding boxes, not text order alone, to assign rows and columns. Check that cells do not overlap, every row has the same effective column count after spans, and no cell extends outside the table box.
- Record merged cells with their full row and column spans. Confirm the effective row counts still agree after accounting for spans.
- Verify numeric cells align under the correct header and reject ambiguous assignments that overlap a neighboring column.
- Keep the table header attached to each extracted row so values retain their meaning downstream.
- Test extraction on a constructed table with a merged header, a wrapped cell and values in every cell. Compare every parsed cell with the visible table.

## Review figures and OCR confidence

- Link each figure to a caption on the same page. As a starting rule, review captions beginning with “Figure”, “Fig.” or Arabic “شكل” whose box is within a pre-registered distance, such as 40 points, from the figure.
- When distance alone cannot disambiguate nearby figures, record an explicit caption id and have a person verify that the caption describes the figure. Distance or an id alone cannot establish semantic correctness.
- Record uncaptioned figures in the ingestion log instead of silently dropping them. Review a sample of distance-linked pairs for every new document type.
- Set an OCR confidence floor and caption distance before processing and record them with the run. A starting confidence floor of 0.80 is only a suggested value, not a measured optimum.
- Treat a block below the confidence floor as a warning that needs re-OCR or human review. Missing confidence is unchecked, not passing. Keep confidence on the 0-to-1 scale.

## Check before indexing or shipping

- Review parsed layout JSON, not only the PDF; OCR and parsing errors are not visible in the JSON record alone.
- Confirm each page, block, table, cell, figure and caption is represented as expected. Record counts beside the review verdict.
- Confirm multi-column order, table structure and figure-caption links against the rendered document, using a human review for uncertain cases.
- State which pages, tables or figures were dropped or left unchecked. A passing layout review does not prove extracted text is correct or that a caption describes the right figure.
