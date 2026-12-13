# Generated-UI polish and de-slop checks

Optional taste rules for AI-generated interfaces. The functional QA checks in SKILL.md are the requirements; these are taste, and taste is optional.

## Fix interface and code that feels cheap

- Replace every placeholder text with real copy; search the build for placeholder words.
- Make spacing, type sizes and colours consistent across screens.
- Rewrite generic copy in the product's voice; cut sentences that could belong to any app.
- Add an error state for every action that can fail: say what went wrong and what to do next.
- Add an empty state for every list that can be empty: say what the user can do.
- Add a loading state for every action that takes time.
- Make every button do something visible, or remove it.

## De-slop: 20 checks that an AI built it

Credit: the checklist follows Aidan Murphy's video on AI slop sites, built on "unslop" by Damir Sokolovsky. Example: the slop headline "Supercharge Squirrel Watching With AI" becomes "Know every squirrel in your yard by name" (specific, one real thing).

1. Kill the purple gradient.
2. Use no gradient text.
3. Lose the glow.
4. Delete the glossy blob.
5. Put no emoji in the navigation.
6. Drop the pill badge above the headline.
7. Say what the product does, in plain words.
8. Cut the hype words.
9. Stop centring everything.
10. Give the page one main button, not three.
11. Show no fake reviews.
12. Space everything on a 4-point grid.
13. Do not make every corner a pill.
14. Pick a font that is not Inter.
15. Ditch the stat banner.
16. Use no tiny all-caps labels.
17. Do not put an icon box in every card.
18. Make each card say something real.
19. Stop the bouncing animations.
20. Give the page one thing worth looking at.

## Accessibility

Slop often fails accessibility too: glow and grey-on-grey text fail WCAG contrast.

- Run a Lighthouse accessibility audit first and fix the contrast failures. WCAG AA thresholds: 4.5:1 normal text, 3:1 large text, 3:1 non-text components and graphics.
- Run the scripted check from SKILL.md and save its output beside the run record. Checks 7, 18 and 20 stay manual: the script reports them as manual and never passes them.
- How the script reads contrast: the text colour is faded by its alpha and by the opacity of the element and its ancestors, see-through backgrounds are blended down to the first solid colour or the white page, and a gradient is judged at its worst colour stop. Text on a picture is not judged: it is printed as manual and the run exits 1.
- The glow check (3) flags a coloured or light shadow, not an ordinary dark drop shadow. The stat-banner check (15) reads class and id names, and the icon check (17) needs two or more cards. All de-slop checks are heuristics.
- Check grey-on-grey pairs by hand: muted body text, placeholders, secondary labels.
- Make every interactive element reachable by keyboard alone, with visible focus.
- Lighthouse and the script cover only part of WCAG. Test with a screen reader and record a manual review before claiming the interface is accessible.
- The fixtures next to the script (`${CLAUDE_SKILL_DIR}/examples/real-world-testing/fixture-slop.html` and `${CLAUDE_SKILL_DIR}/examples/real-world-testing/fixture-clean.html`) show it fails one and passes the other.
- The script's unit tests sit next to it and need Node.js but no browser: `node --test "${CLAUDE_SKILL_DIR}/examples/real-world-testing/wcag-deslop-check.test.mjs"`. `${CLAUDE_SKILL_DIR}/examples/real-world-testing/README.md` says how contrast is worked out and lists the exit codes.
