# Real World Testing

Use this skill whenever the user tests an app before shipping it, in any project and any domain. The interruption list below comes from Ryan Naghib, known as @ryannaghib, and his video about vibe coding an app. His example is a shopping app called Closetloop, and a checkout for a vintage denim chore jacket priced at 64 dollars. The demo worked, and real life broke it. Test the app against real life, not against the demo.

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

## Test on a real phone, not only an emulator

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

## Make copying detectable and provable

- Keep dated records of the original work, so you can prove what came first.

- Add small unique details to screens and copy that a copy would carry over.

- Check suspected copies for those details before acting, and record what matches.

- Collect screenshots and dates as evidence before contacting anyone about a copy.

## Run a pre-release test on a real phone

- Run the whole interruption list on a real phone, and record a pass or a fail for each check.

- Block the release when any check fails, and fix the failure before running the list again.

- Repeat the run after every fix, and confirm the fix did not break a check that passed before.

- Ship only when every check passes on a real phone, and record the phone model and system version beside the result.

## Available connectors

- Use `muse.connector_search` to find other connectors and `muse.skill_search` to find related skills.

- If nothing here fits, look on the web for a maintained API or MCP server and set it up with [Custom Connectors and MCPs](/opt/muse/skills/custom-connector-setup/SKILL.md), or build a custom connector.
