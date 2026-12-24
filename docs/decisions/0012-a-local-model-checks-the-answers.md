# 12. A local model checks the answers, and no paid one

**Decision.** Every sentence of an answer is checked by an open model on our own server, beside a few hard rules. There is no paid second check. `PaidCheck` stays in the code for measurements only, and the server cannot use it.

**Why.** On the pairs put aside, the local check keeps 142 of 145 right sentences (98%) and removes 162 of 172 wrong ones (94%). The targets were 90% and 85%. It costs nothing for each answer, it works when the budget is used up, and no text goes to a second place. Rules alone missed both targets.

**What it cannot do.** On 126 sentences that a model wrote as real answers, it kept 87% of the right ones and found only 4 of 12 faults. Nearly all of those faults were a limit that stands in another line of the document. The local check does not see that line. A paid one that reads the same text would not see it either, so the remedy is tried first in the instructions of the writer.

**What we gave up.** About 235 MB of memory at the highest point and 810 MB when nothing happens, 562 MB more in the compressed image (about £0.03 a month), about 1.3 seconds for each answer, and 11 seconds more after a start. All of it is in [hosting.md](../hosting.md).

**The paid check was compared on 24 December 2026, and it did not do better.** The rule was written before: it comes back only if, on the 126 written sentences, it finds at least three faults more than the local one and keeps at least as many right ones. Claude Haiku 5.5 alone found 6 of 12 faults, two more, and kept 93 of 114 right ones, eight fewer. Together with the rules it found 8 and kept only 66. So the pairs put aside were not sent any more. The comparison cost 2 cents.

**When this would change.** With a model that passes the same rule on the same sentences, and at least 85% on the pairs put aside.

All figures are in [answer-checks.md](../answer-checks.md).
