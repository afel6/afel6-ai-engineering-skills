# Real World Testing

Use this skill whenever the user tests an app before shipping it, in any project and any domain. The interruption list below comes from Ryan Naghib, and his video about vibe coding an app. His example is a shopping app called Closetloop, and a checkout for a vintage denim chore jacket priced at 64 dollars. The demo worked, and real life broke it. Test the app against real life, not against the demo.

## Test the interruptions real life throws at a checkout

- Interrupt a payment with an incoming call, and confirm the payment state survives the call.

- Cover the Pay button with an incoming text, and confirm the user can still reach the button and pay.

- Fail Face ID with no passcode option, and confirm the user can still complete the purchase another way.

- Swipe back by accident during signup, and confirm the signup data is kept instead of reset.

- Leave the app to copy a two factor code, and confirm the code is still valid on return.

- Switch to another app and let the system kill the app, and confirm the progress is restored on return.

- Lock the app with Screen Time, and confirm the user sees a clear message instead of a dead screen.

- Let the AirPods die during audio playback, and confirm the audio does not blast out loud in a quiet place.

- Interrupt a recording with an alarm, and confirm the recording is kept instead of lost.

- Activate Low Power Mode during a task, and confirm the task still finishes.

- Let the phone die at 1 percent during a save, and confirm the save is either complete or cleanly rolled back on restart.

- Return to the app three days later, and confirm the page still loads instead of showing a dead page.

- Interrupt a checkout, then retry the payment, and confirm the payment provider's records show exactly one charge for the order. A retry that passes while two charges sit in the provider's records is a failure, not a pass — check the idempotency key or the provider's charge list, not just the success screen.

## Test on a real phone, not only an emulator

- This section applies only when the product ships on a phone. A web-only product skips it entirely and runs the web equivalents from the selection rules in the pre-release gate below.

## Test a web app in a mobile browser

- A web product used on phones still needs interruption coverage, even though it ships no phone app — a phone running a browser is a web platform, not a phone-app platform, so these cases run for web products too and are never skipped as phone checks.
- Interrupt a save with an incoming call in the mobile browser, and confirm the save is either complete or cleanly rolled back on return, with no lost data.
- Close the browser tab after payment submission — after the user has submitted the payment, not before — reopen it, and confirm the payment provider's records show exactly one charge for the order — the same one-charge rule as the phone checkout, checked in the provider's records, not on the success screen. Close it after submission on purpose: an interruption before submission can correctly yield zero charges, so a tab closed earlier proves nothing about the charge.
- Drop the network on mobile data during a task, and confirm the task either completes when the connection returns or fails with a clear message and no lost or half-written data.

- Run the full flow on a real phone before shipping, and treat emulator only results as untested.

- Drive a real Android phone with an automated testing tool in the style of Google's Artemis open source tool, so taps and flows run on real hardware.

- Test on low battery, weak signal and low storage, because those are the conditions real users meet.

- Test with real accessories connected, such as headphones and a watch, and confirm the app behaves when they disconnect.

- Test after the phone restarts, and confirm the app opens to a working state with no lost data.

## Fix generated interface and code that feels cheap

- Replace every placeholder text with real copy before shipping, and search the build for placeholder words.

- Make spacing, type sizes and colours consistent across screens, and fix the screens that drift from the rest.

- Rewrite generic copy in the voice of the product, and cut sentences that could belong to any app.

- Add an error state for every action that can fail, and say what went wrong and what to do next.

- Add an empty state for every list that can be empty, and say what the user can do there.

- Add a loading state for every action that takes time, and never leave the user staring at a frozen screen.

- Make every button do something visible, and remove or wire up every button that does nothing.

## De-slop the interface: 20 checks that an AI built it

The checklist below comes from Aidan Murphy's video about AI slop sites, built on "unslop" by Damir Sokolovsky. An AI-built site is recognisable by that combination, so check the interface against all twenty before shipping. His worked example is a fictional site, Squirrelify: the slop headline is "Supercharge Squirrel Watching With AI", and the fixed headline is "Know every squirrel in your yard by name" — specific, about one real thing, instead of hype about AI.

- Kill the purple gradient.
- Use no gradient text.
- Lose the glow.
- Delete the glossy blob.
- Put no emoji in the navigation.
- Drop the pill badge above the headline.
- Say what the product actually does, in plain words.
- Cut the hype words.
- Stop centring everything.
- Give the page one main button, not three.
- Show no fake reviews.
- Space everything on a 4-point grid.
- Do not make every corner a pill.
- Pick a font that is not Inter.
- Ditch the stat banner.
- Use no tiny all-caps labels.
- Do not put an icon box in every card.
- Make each card say something real.
- Stop the bouncing animations.
- Give the page one thing worth looking at — one bright moment.

The twenty above are looks — an opinionated visual-quality rubric, not engineering requirements. The functional tests in this skill are the requirements; the twenty are taste, and taste is optional. AI-built interfaces also fail accessibility, and the same slop causes it — glowing blobs and low-contrast grey-on-grey text almost always fail WCAG contrast ratios.

- Run a Lighthouse accessibility audit before shipping as a first pass, and fix the contrast failures it reports. The WCAG AA thresholds are 4.5:1 for normal text, 3:1 for large text, and 3:1 for non-text interface components and graphical objects — do not judge everything by 4.5:1.
- Run the automated contrast and de-slop check in examples/real-world-testing/wcag-deslop-check.mjs against the page before shipping: it prints pass, fail or manual per check and exits non-zero on any failure, and the proof is the script output saved beside the run record, not a claim that the page was checked. The three taste checks stay manual — the script reports them as manual and never passes them by itself. The pure logic is unit-tested in wcag-deslop-check.test.mjs, which runs with no browser, and the fixtures fixture-slop.html and fixture-clean.html in the same directory prove the script fails a sloppy page and passes a clean one.
- Check every grey-on-grey pair by hand: muted body text, placeholder text and secondary labels are where AI-generated interfaces fail contrast most.
- Make sure every interactive element is reachable and usable by keyboard alone, and that focus is visible.
- Lighthouse is a first pass, not proof of accessibility — automated checks cover only part of WCAG. Test with a screen reader and do a recorded manual review before you claim the interface is accessible.

## Make copying detectable and provable

- Keep dated records of the original work, so you can prove what came first.

- Add small unique details to screens and copy that a copy would carry over.

- Check suspected copies for those details before acting, and record what matches.

- Collect screenshots and dates as evidence before contacting anyone about a copy.

## Run the pre-release gate on the selected platforms

- Select the checks by supported platform and feature before you run the list, and write the selection down beside the result. A web-only product skips the phone-app checks — no Face ID, no Screen Time, no AirPods — but a web product users open on phones still gets the incoming-call test, run in the mobile browser from the mobile-browser section above; a web product never used on phones skips it. A web-only product runs the web equivalents instead, such as a dropped connection during a save and a browser tab closed mid-checkout. A product without payments skips every payment check, including the interrupted-checkout charge check. A product without accounts skips the signup checks. A check that does not apply is marked not applicable with the reason, not passed by default.
- Run the selected interruption list on the selected platforms — a real phone for the phone checks, a browser for the web checks — and record a pass or a fail for each check.

- Block the release when any check fails, and fix the failure before running the list again.

- Repeat the run after every fix, and confirm the fix did not break a check that passed before.

- Ship only when every selected check passes on its platform, and record the device or browser beside the result — the phone model and system version for phone checks, the browser and version for web checks. A web-only product never has to pass a phone-app check, because the phone-app checks were never selected for it — the incoming-call test in a mobile browser is a web check, not a phone-app check.

## Available connectors

- Use `muse.connector_search` to find other connectors and `muse.skill_search` to find related skills.

- If nothing here fits, look on the web for a maintained API or MCP server and set it up with your agent's custom-connector skill, or build a custom connector.
