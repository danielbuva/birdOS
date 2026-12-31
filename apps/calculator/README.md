# Calculator

A pocket calculator. One row under Tools.
State: **tested on a computer and in isolated ARM64 guest fixtures.** The
[display and keys](../../kernel/rocknix/tests/test-calculator-screen-size.py)
and [first-picture work](../../kernel/rocknix/tests/test-calculator-first-picture-budgets.py)
have checks at 720 x 480, 640 x 480 and 720 x 720. These checks do not
establish a handheld or installed-build result. Uses the [app kit](../kit/README.md).

- The arrows choose a key and A presses it. Y or START is =, X deletes the last character, SELECT clears.
- `X` and `/` come before `+` and `-`. Brackets work, `2(3+4)` is 14, and open ones close by themselves.
- `200+10%` is 220, as on a phone. `50%` alone is 0.5.
- A result can be worked on: an operator goes on with it, a number starts again.
- Twelve digits, in the processor's ordinary floating point. It is not for money to the last cent in large sums.

Nothing is saved, and nothing runs when it is closed.
