# Worked example: supersession of amended filings

## Example from one project

An SEC-filings ingest: 10-K filings arrive as documents and land as chunks in a store that retrieval reads. The same method applies to any feed where a later delivery can restate an earlier one. Other shapes this skill was written against: a clinical lab-results feed where two clinics send results that must never mix, and an OCR page ingest where scanned pages become text rows. Every number attached to these examples is illustrative, not measured.

### Identity key and supersession

- For filings, the identity key is the company, the base form type and the fiscal period end, for example cik, form_type_base and fiscal_period_end, not the filing id.
- Treat an amendment as a supersession, not as a second version. A 10-K/A, or a filing with a newer filing date for the same company and period, supersedes the earlier filing, so the earlier filing must never sit beside the restatement in the retrieval pool. Keep the superseded filing quarantined, and record the supersession in the run manifest with the company cik, the base form type, the fiscal period end, the superseded filing id and the superseding filing id, and count the superseded filing's rows in rows_quarantined.
- Record each supersession as one entry in the manifest's supersessions list, with the company cik, the base form type, the fiscal period end, the superseded filing id and the superseding filing id. Count the superseded filing's rows in rows_quarantined, so rows_quarantined is at least the number of superseded filings on the run. A supersession with no manifest entry is invisible to the checker, and a superseded filing that is not quarantined can still reach retrieval.

### Failure mode

- A restated filing shows as two different figures for the same fact, with the older figure winning the ranking. Look at whether the store holds both the original filing and its amendment for the same company and period. A dedupe key of filing id lets both through, because the amendment has a different id and a different hash, so check the identity key and the supersession record before trusting either figure.

### Worked check

- Load a fictional original 10-K and then a 10-K/A for the same company and fiscal period, with different filing ids and different text. The store must hold only the restated version, the original must be quarantined and absent from the retrieval pool, and the run manifest must record the supersession. Query the store for that company and period and confirm only the restated filing comes back, because a dedupe key of filing id lets both through and the older figure can then outrank the restated one.

### What the manifest checker cannot see

- The checker cannot see a supersession the pipeline never recorded: two filings for the same company and period with no supersessions entry pass the checker, so the detection itself still needs the identity key check above and a human reading the manifest.
