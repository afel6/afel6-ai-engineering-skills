# Dialects, routing and choosing engines

## Dialect inventory

Arabic speech is a family of spoken varieties beside one written standard. Inventory what your users speak from your own traffic, recordings or recruitment, and name the slices the same way in every eval.

| Group | Where it is spoken | What to test |
| --- | --- | --- |
| MSA (Modern Standard Arabic) | News, speeches, read text, formal calls | The baseline most engines know best; few users speak it in conversation. |
| Gulf (Khaliji) | Saudi Arabia, Kuwait, UAE, Qatar, Bahrain, Oman | Saudi Najdi and Hijazi as their own slices if you serve Saudi users; English loanwords. |
| Egyptian | Egypt | Its own spellings in transcripts (no standard orthography). |
| Levantine | Syria, Lebanon, Jordan, Palestine | Arabic-English and, in Lebanon, Arabic-French mixing. |
| Iraqi | Iraq | Its own slice; do not fold it into Gulf or Levantine without measuring. |
| Maghrebi | Morocco, Algeria, Tunisia, Libya | Arabic-French mixing and loanwords; test each country you serve. |
| Others | Sudan, Yemen and more | Add a slice for each one you serve. |

The public challenges show how hard dialect identification is. MGB-3 ran a five-class task (Egyptian, Levantine, Gulf, North African, MSA); MGB-5 moved to 17 country-level dialects, as an MGB-5 system paper describes the task (Miao and McLoughlin, arXiv:1912.09003).

## Routing

- One model for every dialect: simplest; keep it while every required slice meets its limit.
- Dialect identification, then a model per dialect: worth it only when one model fails a dialect another model handles. Dialect ID is a classifier with errors of its own: measure its confusion matrix on your audio, then measure end-to-end WER and CER with routing against without, on the same slices. Route only when routing wins.
- Known dialect first: an account's region, the user's earlier calls or an explicit choice beat detection. Fall back to the general model when detection is unsure.
- Keep the routing decision in the logs beside the transcript, so a bad slice can be traced to a wrong route.

## Code-switching

- Mixing languages inside one sentence is normal: Gulf and Levantine speakers mix English, Maghrebi and many Lebanese speakers mix French. It is a slice (`code_switch`), not noise.
- Decide in the transcription guide how a borrowed word is written: in the script it was spoken in (email), or transliterated (ايميل). Give the other form as a second reference, because engines do both.
- Check that an engine keeps Latin words Latin when your references do: a transliterated word costs a whole word in WER and most of its characters in CER.
- For TTS, decide how English and French words in an Arabic reply are pronounced (as in the source language, or adapted) and test brand names and product terms with native listeners.

## Choosing ASR and TTS

1. Collect audio from your real channel (phone, app, car), with consent that covers evaluation (`references/privacy-and-consent.md`).
2. Transcribe it with your guide, adding second references where dialect spelling varies.
3. Run every candidate on the same audio and segmentation, and record its settings (language set to Arabic or detected, model version, any custom vocabulary).
4. Score every candidate with one config: `python "${CLAUDE_SKILL_DIR}/scripts/arabic-asr-eval.py" pairs.jsonl --config eval-config.json`.
5. Compare two candidates on the same utterances with the paired method in `evals-and-testing` before you call one better.
6. Then weigh streaming support, latency, cost, custom vocabulary, and where audio is processed and stored.

Public results shortlist candidates; they do not choose for you:

- The Open Universal Arabic ASR Leaderboard (Wang, Alhmoud and Alqurishi, arXiv:2412.13788; Interspeech 2025) runs open Arabic ASR models zero-shot on multi-dialect test sets (SADA, Common Voice 18.0, MASC clean and noisy, MGB-2) and reports WER and CER. The authors report that every model they ran does best on MSA and clearly worse on dialects such as Egyptian and Khaliji, and they warn that recording conditions differ between datasets (the authors' own evaluation).
- MGB-2 (Ali and colleagues, arXiv:1609.05625) is broadcast speech from Aljazeera programmes with lightly supervised transcriptions; it tells you about broadcast audio, not about phone calls.
- Whisper (Radford and colleagues, arXiv:2212.04356) and MMS (Pratap and colleagues, arXiv:2305.13516, ASR and TTS for 1,107 languages) report results per language. A result for "Arabic" from either does not tell you a dialect's result on your channel; measure it.
- Judge TTS with native listeners per dialect: a fixed list of names, numbers, dates and domain words; pronunciation and diacritisation errors marked per item; and whether the voice sounds like the dialect the user spoke. Re-transcribing TTS audio with your ASR and scoring CER is a cheap regression check between TTS versions, not a quality score.
