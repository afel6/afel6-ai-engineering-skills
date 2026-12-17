# Confirmation, error recovery and the phone line

Speech recognition will mishear some of what matters. Design the conversation so a mishearing is caught before it costs anything, and so the user can always get out.

## Confirm critical entities by read-back

- Critical entities are the values an action depends on: amounts, dates and times, account, booking and phone numbers, addresses, names, and the action itself ("cancel", "transfer").
- Read each one back in a fixed, verbalised form and get an explicit yes before you act: "That's a transfer of two hundred fifty dollars to the account ending four two one seven, on March fourth. Shall I go ahead?" (`references/tts.md` for how to say it.)
- Scale confirmation with risk: an explicit yes for money, bookings and anything hard to undo; an implicit confirmation ("Booking a table for four...") for low-risk steps, where the user can still say "no, five".
- Confirm the value the system will use, after normalisation and lookup, not the raw transcript: "ending four two one seven", not "4217-ish".
- On "no", ask for that one value again instead of starting over, and offer another way to give it (keypad digits, spelling, a text message link).
- Log the read-back and the user's answer beside the turn; a disputed action is settled from that record.

## Recover from errors

- **No input** (silence): reprompt once with a shorter question, then offer options or a human. Never repeat the same prompt word for word.
- **No match** (heard, not understood): say what you understood if anything, then narrow the question ("Was that a new booking or a change?").
- **Low confidence:** use the recogniser's confidence and your entity checks (a date in the past, an account that does not exist) to ask a confirming question instead of acting.
- **Escalate** after repeated failures on the same step, on request ("agent", "representative", "human") at any point, and on signs of frustration; hand the human the transcript, the collected values and the reason, so the user does not start again. The count of failures before escalation is a house setting; record it and tune it on real calls.
- **Correction words:** "no", "wait", "I said" mid-turn usually mean the user is correcting the last value; treat them as barge-in (`references/architecture-and-turn-taking.md`).
- Keep the agent's state machine, step caps and human handoff in `agent-production`; this file covers how they sound.

## Telephony specifics

- **Narrowband audio.** Calls over the public phone network arrive as 8 kHz G.711 audio; a G.722 SIP leg or a WebRTC leg can be wideband (`references/asr-and-normalisation.md`). Tag the rate you actually receive, and evaluate and tune on each rate as its own slice.
- **Keypad (DTMF) input.** Offer keypad entry for digits on phone calls (card and account numbers, PINs, menu choices). It is exact where speech is not, and it keeps sensitive digits out of speech transcripts; confirm how your platform delivers the tones and keep them out of recordings where they encode secrets.
- **Network effects.** Packet loss, jitter and silence suppression cut words and fool VAD; carrier delay adds to every turn, so measure latency over the real carrier path.
- **Transfers and holds.** A warm transfer to a human passes the context; tell the caller before hold music or a transfer, and test what the recogniser does with hold music and ringing.
- **Outbound calls.** Answering-machine detection decides between a person and a voicemail greeting; test it, because a wrong guess either talks over a person or leaves a message cut in half. In the US, the FCC's Declaratory Ruling FCC 24-17 (released 8 February 2024) confirms that the TCPA's rules on artificial or prerecorded voices cover AI-generated voices, so such calls need the called party's prior express consent unless an exemption applies. A call that advertises or telemarkets with an artificial or prerecorded voice needs prior express written consent, to a wireless number or to a residential line (47 CFR 64.1200(a)(2) and (a)(3)).
- **Recording disclosure.** Say at the start of the call that it is recorded and why, before recording starts (`references/accessibility-and-privacy.md`).
- Carrier and vendor setup (numbers, SIP trunks, media streams, call recording settings) belongs to a telephony or vendor skill; this file covers what to design and measure on top of it.

## Sources

FCC Declaratory Ruling FCC 24-17, CG Docket No. 23-362; 47 CFR 64.1200. Verify current legal requirements against official sources before implementation.
