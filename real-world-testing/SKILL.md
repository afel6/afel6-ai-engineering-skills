---
name: real-world-testing
description: "Use when writing a pre-release manual QA pass for a mobile app or mobile-web checkout: incoming calls, app kill, low battery, dropped network, retried payments that must charge once, real-device runs, a per-platform pass/fail record. Optional add-on: generated-UI polish, de-slop and WCAG contrast checks. Not for automated browser suites (ecc:e2e-testing) or LLM evals (evals-and-testing)."
---

# Real World Testing

Run a pre-release QA pass that breaks a mobile app or mobile-web checkout the way real life does, then record pass or fail per platform.

## Payment safety

- Run every payment retry and double-charge check in the payment provider's test mode, with its test cards and test API keys. Never use live keys or a real card.
- Check "charged once" in the provider's test dashboard. Example: Stripe test mode accepts the test card 4242 4242 4242 4242 (any future expiry, any CVC) and works only with test API keys. Check your provider's docs for its own test cards.

## Interruptions to test on a checkout

Confirm the stated result for each:

- Incoming call during payment: the payment state survives.
- Incoming text covers the Pay button: the user can still reach it and pay.
- Face ID fails with no passcode option: the user can finish the purchase another way.
- Accidental swipe back during signup: the signup data is kept.
- Leave the app to copy a two-factor code: the code is still valid on return.
- Switch apps and let the system kill the app: progress is restored on return.
- Screen Time lock: the user sees a clear message, not a dead screen.
- Bluetooth headphones die during audio: the audio does not blast out of the speaker.
- Alarm interrupts a recording: the recording is kept.
- Low Power Mode starts mid-task: the task still finishes.
- Phone dies at 1 percent during a save: the save is complete or cleanly rolled back on restart.
- Return after three days: the page still loads.
- Interrupt a checkout, then retry the payment (test mode): the provider's test dashboard shows exactly one charge for the order. Two charges with a success screen is a fail. Check the idempotency key or the charge list, not the success screen.

## Test on a real phone

- Run the full flow on a real phone before shipping. Treat emulator-only results as untested.
- Drive a real Android phone with an automated device-testing tool, so taps and flows run on real hardware.
- Test on low battery, weak signal and low storage.
- Connect real accessories (headphones, a watch) and disconnect them mid-use.
- Restart the phone and confirm the app opens to a working state with no lost data.
- This section applies only when the product ships as a phone app. Web-only products use the next section.

## Test a web app in a mobile browser

A web product opened on a phone is a web platform. Run these cases for it; do not skip them as phone-app checks.

- Interrupt a save with an incoming call: the save is complete or cleanly rolled back, with no lost data.
- Submit the payment (test mode), then close the tab, reopen it and check the provider's test dashboard: exactly one charge for the order. Close the tab after submission on purpose. Before submission zero charges can be correct, so an earlier close proves nothing.
- Drop the network on mobile data during a task: the task completes when the connection returns, or fails with a clear message and no lost or half-written data.

## Run the pre-release gate

- Select the checks by supported platform and feature before you run, and write the selection beside the result.
  - A web-only product skips the phone-app checks (Face ID, Screen Time, headphones) but still runs the mobile-browser section on phones.
  - A product without payments skips every payment check. A product without accounts skips signup checks.
  - Mark a check that does not apply "not applicable" with the reason. Never pass it by default.
- Run the selected checks on their platforms (real phone for phone checks, browser for web checks) and record pass or fail for each.
- Block the release when any check fails. Fix it, then run the list again, and confirm earlier passes still pass.
- Ship only when every selected check passes. Record the device beside each result: phone model and system version, or browser and version.

## Generated-UI polish

Read references/ui-deslop.md when the QA pass also covers generated-UI polish.

Scripted contrast and de-slop check (Needs Node.js, plus Playwright installed where the script can import it: `npm install --prefix "${CLAUDE_SKILL_DIR}" playwright`, then `npx playwright install chromium`. A plain `npm install playwright` in the project, as the script's own message suggests, is not found when the skill is installed outside the project, such as in ~/.claude/skills):

```sh
node "${CLAUDE_SKILL_DIR}/examples/real-world-testing/wcag-deslop-check.mjs" <page-url> [--json]
```

It prints pass, fail or manual per check.

- Exit 0: every automated check passed.
- Exit 1: a check failed, or part of the page was not checked. That covers text the script cannot judge (it sits on a picture, or its colour is in a notation the script does not read: it reads hex, rgb(), oklch(), oklab() and color(srgb ...)) and a page with more than 5,000 visible elements or text elements. Each such element is printed as manual with the reason. Check those by hand.
- Exit 2: nothing was checked. The page did not load, the server answered with an HTTP error status (400 or above), the page showed no visible text (blank, or the app did not render), Playwright is missing, or the command line was wrong.

Exit 0 counts only when the per-check results were printed. No output at all means the check did not run: record it as not run, never as a pass. Save the output beside the run record.

The script was tested here with unit tests and a stand-in browser only, not with Chromium: run it on the two fixtures first (see references/ui-deslop.md) and expect exit 1 on the slop page and exit 0 on the clean one.
