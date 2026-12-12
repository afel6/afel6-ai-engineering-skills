# Approval tests

Run each against the harness (or the reference store) and keep the evidence.

- Widened approval: replay a captured approval with one field changed (actor, target, action) and confirm the harness refuses it.
- Amount: capture an approval for a 50 USD refund, change only the amount to 500 USD, and confirm refusal.
- Sequential replay: run the approved action once, then replay the same approval unchanged; confirm refusal, because the first use consumed it.
- Simultaneous use: start two parallel requests carrying the same approval id, hold both open until both have been presented, and confirm only one is honoured and the downstream record shows exactly one effect. Keep the winning and the refused request ids in the test evidence so a failed run can be diagnosed from the evidence, not only from the count. A race between two uses is still a second use.
