# Document Ingestion and OCR

Use this skill whenever the user ingests a PDF or a scanned document into a system, runs OCR over it, extracts tables or figures from it, or serves the result through a voice or streaming agent. It covers the four ways ingestion silently corrupts a document — layout parsing failures, multi-column OCR corruption, broken table extraction, and unlinked figures — and the two numbers that decide whether a voice agent feels responsive: time to first token and barge-in handling. The worked checks below draw on the author's folio-ocr project, an offline English and Arabic OCR tool, and on the general rule that an ingested document is guilty until its layout checks pass.

## Catch layout parsing failures first

- Run the layout check on every ingested document before the text enters any index: run `python3 scripts/doc-layout-check.py layout.json` from the repo root and read the DOC-01 to DOC-07 findings in the output, which name the page, the blocks and the reason.
- Treat two text blocks printed on top of each other as a failed parse, never as a real layout: the checker flags them as DOC-01 when their overlap covers more than 10 percent of the smaller block, and you fix the parser for that page or drop the page instead of indexing both texts.
- Treat a block with no usable bounding box as a failed parse, because no later check can trust geometry it cannot see: the checker flags it as DOC-06, and you give every block x0, y0, x1 and y1 with x1 greater than x0 and y1 greater than y0 before you trust anything else on the page.
- Treat a document with no pages, or a page with no blocks, as a failed gate, not a pass: the checker flags it as DOC-06, because there is nothing to check and a pass would be a lie.
- Check headers and footers separately from body text, because repeated header text leaks into every page's content when the parser does not mark it: label header and footer blocks with their type, keep them out of the body flow, and confirm a repeated line appears once in the index, not once per page.
- Check hyphenation across line breaks before you index, because a word split as "infor-" and "mation" is two tokens that match nothing: rejoin a hyphen at a line end with the next line's first word when the joined word appears in the document's vocabulary, and log every rejoin so a wrong join stays visible.

## Stop multi-column OCR from mixing columns

- Read one column to its end before starting the next, because the classic multi-column corruption is the text of two columns interleaved into one flow, and a reader cannot tell where the mix happened after the fact.
- Give every block a column number when the page has more than one column, and check the reading order against it: the checker flags DOC-02 when a column reappears after another column intervened, and you fix the reading order so each column reads to its end before the next begins.
- Test column handling with a document you built yourself: write a two-column page where the left column says one thing and the right column says another, run the parser, and confirm the output reads the left column first and the right column second with no sentence from one column inside the other.
- Treat a page where columns have no labels as unchecked, not as correct: without column numbers the checker cannot test the order, and you say so in the ingestion log instead of claiming the order was verified.
- Check the reading order after every parser change, because a parser upgrade that changes block order corrupts every multi-column document at once, and the failure looks like bad retrieval rather than bad ingestion.

## Extract tables by their boxes, not by their text

- Extract a table from its cell bounding boxes, because text order alone cannot tell which cell belongs to which row and column once a cell wraps or spans.
- Check that no two cells in one table overlap, that every row holds the same effective column count once spans are counted, and that no cell extends outside the table box: the checker flags all three as DOC-03, and a ragged row usually means a merged cell was missed or a row was split.
- Treat a merged or spanning cell as a cell with its full span recorded, not as two cells or as a missing cell: record the row span and column span on the cell, and confirm the row counts still agree after the span is counted.
- Check numeric alignment inside table cells before you trust a number from a table, because a right-aligned number read into the wrong column becomes a wrong value attached to the right label: confirm each numeric cell sits under its header's box, and reject the table when a number's box overlaps the neighbouring column.
- Keep the table header inside every extracted row, because a row without its header is a set of numbers with no meaning, and a downstream answer cannot cite a header it never received.
- Test table extraction with a table you built yourself: a table with a merged header cell, a wrapped cell, and a number in every cell, run through the extractor, and confirm every cell lands in its row and column with its header attached.

## Link every figure to its caption

- Link every figure to its caption before the document enters the index, because an uncaptioned figure cannot be cited, and a figure cited to the wrong caption is worse than no figure at all.
- Check that each figure has a caption on the same page whose text starts with "Figure", "Fig." or the Arabic "شكل" and whose box lies within the pre-registered caption distance of the figure's box: the checker flags a figure with no such caption as DOC-04, with a default distance of 40 points that you set for your documents before the run and record beside the result.
- Link by caption id when the distance rule cannot decide, for example when two figures sit close together: record the caption id on the figure, and the checker accepts the link even when the caption sits further than the distance threshold, whatever its text says.
- Check that the caption describes the figure it is linked to, by reading the caption text against the figure: the checker can only test that a caption exists and sits nearby, and a caption that describes the wrong figure passes the check, so a human reads a sample of linked pairs on every new document type.
- Record a figure with no caption as uncaptioned in the ingestion log, instead of dropping it silently: a dropped figure is a gap nobody can see, and a logged one is a gap the team can close.

## Run the layout check

- Run the checker on the parsed layout JSON, not on the PDF: the checker reads blocks, tables, figures and captions with their boxes, and it cannot run OCR or parse a PDF itself.
- Pre-register the OCR confidence floor and the caption distance before the run, and record them beside the result: the script defaults are 0.80 for confidence and 40 points for caption distance, and those defaults are floors in the script, not measured optima, so set them for your documents instead of accepting them blindly.
- Treat a block below the confidence floor as a warning, not a failure: the checker flags it as DOC-05, and you re-run OCR on that block or have a human read it, because low-confidence text is where OCR errors hide.
- Treat a block with no confidence value as unchecked, not as passing: the checker warns about it as DOC-05, and you record a confidence for every block or treat the blocks as unchecked.
- Read the DOC-07 summary in the output for the counts the verdict rests on: blocks, pages, tables, figures, and blocks below the confidence floor.
- Remember what a passing run does not prove: the extracted text can still be wrong, the reading order can still be wrong in ways the checker cannot see, and a caption can still describe the wrong figure. A passing run means only that the implemented checks passed.

## Measure voice and streaming delivery

- Measure time to first token on every voice or streaming agent, because a slow first token feels like silence to the user even when the full answer is fast: record the time from the end of the user's utterance to the first audible output for voice, or to the first streamed token for text, and report the p50 and p95 beside the run id they came from.
- Measure time to first token on the deployment target, not on a developer machine, and on the same network conditions the users have, because a local measurement hides the latency the users actually feel.
- Pre-register the time to first token thresholds before the run, and record them beside the result: no threshold in this skill is a default, because an acceptable first token depends on the product, so write the p50 and p95 limits down before you measure and judge the run against them.
- Measure barge-in handling whenever the agent speaks while the user can interrupt, because a voice agent that cannot be interrupted talks over its user: record the barge-in detection latency from the moment the user starts speaking over the agent to the moment the agent stops, and report its p50 and p95 beside the run id.
- Measure the false barge-in rate alongside the detection latency, because an agent that stops for every background noise is as broken as one that never stops: count the interruptions the agent treated as barge-in that were not the user speaking, divide by all detected interruptions, and report the rate beside the latency.
- Measure the recovery time after a barge-in, from the moment the agent stops to the moment it answers the interruption, because a fast stop followed by a long silence still feels unresponsive: record it beside the detection latency on the same runs.
- Test barge-in with real interruptions, not with scripted pauses: speak over the agent mid-sentence, at different volumes and with different background noise, and confirm the agent stops, hears the interruption, and answers it instead of resuming the old sentence.
- Keep the voice measurements separate from the document measurements: time to first token and barge-in say nothing about layout quality, and a clean layout says nothing about whether the agent feels responsive.

## Check before you ship

- Confirm the layout check passes on the ingested documents, and the DOC-07 summary counts are beside the release.
- Confirm every figure is linked to its caption or logged as uncaptioned, and every table's rows agree in effective column count once spans are counted.
- Confirm a multi-column sample was read in column order by a human, not only by the checker.
- Confirm the time to first token p50 and p95 and the barge-in detection latency, false barge-in rate and recovery time were measured on the deployment target, with pre-registered thresholds, for any voice or streaming agent in the release.
- Confirm the limits are stated in the release notes, including which pages, tables or figures were dropped or left unchecked.

## Available connectors

- Use `muse.connector_search` to find other connectors and `muse.skill_search` to find related skills.
- If nothing here fits, look on the web for a maintained API or MCP server and set it up with your agent's custom-connector skill, or build a custom connector.
