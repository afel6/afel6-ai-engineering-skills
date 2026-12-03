# Launch Security Checklist

Use this skill before any launch, in any project and any domain. It is the pre-launch gate, built on the 18 security settings named by Ryan Naghib, plus generic legal basics and copycat protection. A launch is blocked until every item below is ticked or explicitly waived with a written reason. Not every item fits every product: items that only apply when the product has that surface — public signup, user sessions, redirects, uploads, storage buckets, payments, a custom domain — say so in the item itself. Everything else is mandatory.

## Accounts and passwords

- Confirm every new email address before the account can be used.

- Check new passwords against leaked password lists, and refuse any password that appears in a leak.

- Set a minimum password length, and enforce it at signup.

- Put CAPTCHA on signup, not just on login — only if the product has public signup.

- Log users out automatically after a set number of days — only if the product has user sessions.

## Abuse and fraud

- Restrict redirects to your own domain, and refuse redirects anywhere else — only if the app sends redirects.

- Set an alert for signup spikes, so a sudden flood of accounts is noticed the same day — only if the product has public signup.

## Data and storage

- Lock storage buckets so only signed-in users can read and write them — only if the product uses storage buckets.

- Cap upload sizes, so one upload cannot fill your storage — only if the product accepts uploads.

## Keys and code

- Limit every API key to your own domain or app ID, so a stolen key is useless elsewhere.

- Run secret scanning on the repo, so a key that slips into a commit is caught.

- Protect the main branch, so no one can push to it directly or bypass review.

- Turn on alerts for outdated packages, and treat each alert as a task with a deadline.

- Keep one list of every key and where it lives, and update it whenever a key is added, moved or removed.

## Team and access

- Give each teammate their own login, and never share one account between people.

- Remove access as soon as someone leaves.

## Registrar and domain

- Lock the domain registrar, so the domain cannot be transferred or changed without your approval — only if the product has a custom domain.

## Legal basics

- Publish a privacy policy and terms of use before launch, and link them where users sign up.

- State plainly what data you collect, why you collect it and how long you keep it.

- Run fraud checks with your payment provider from the first transaction, and never launch with them switched off — only if the product takes payments.

## Copycat protection

- Make copying detectable, by keeping proof of authorship for your code, text, images and brand.

- Keep dated records of what you built and when, so you can prove you made it first.

- Monitor for clones of your product, name or content, and act on any copy you find.

## Launch night run order

- Freeze code changes, and run the full checklist against the exact build you will ship.

- Tick every item, or record a written reason and an approver for each waiver.

- Test signup, email confirmation, login and logout as a new user, and confirm CAPTCHA appears on signup — only if the product has accounts.

- Test a payment end to end with the fraud checks on, and confirm a bad card is refused — only if the product takes payments.

- Test a redirect, an oversized upload and an unauthenticated bucket read, and confirm each one is refused — test each surface the product has, and skip the ones it does not have.

- Confirm the privacy policy and terms are live and linked from signup.

- Watch the signup spike alert and the error log through the first hours after launch, and keep a rollback ready — the spike alert only if the product has public signup.

## Waivers

- Treat an unticked item with no written waiver as a blocked launch.

- Record the written reason, the risk it accepts and the approver for every waiver, and keep it with the launch record.

## Available connectors

- Use `muse.connector_search` to find other connectors and `muse.skill_search` to find related skills.

- If nothing here fits, look on the web for a maintained API or MCP server and set it up with your agent's custom-connector skill, or build a custom connector.
