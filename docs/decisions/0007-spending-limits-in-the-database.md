# 7. The database holds the spending limits

**Decision.** Before each call to the paid model, a database function sets aside the most that the call could cost. If that would pass the limit for the day or the month, the answer is no and the model is not called. After the call, the real cost replaces the amount set aside. The live server can run the function but cannot read or change the limits.

**Why.** An alert by email arrives after the money is gone. A counter in memory starts again at zero with every restart, and two servers would each have their own. A lock in the database means that two questions at the same moment cannot both spend the last of the money.

**Details worth knowing**
- One question can pay for one call. The client's own automatic retries are off, because a retry is a second call that nobody set money aside for.
- After a timeout or an error inside the service, the full amount stays counted, because the call may have been charged. Only a clear refusal gives the money back.
- Money counts for the moment it was set aside. A question asked just before midnight cannot spend money that the new day never sees.
- One token is at least one byte, so the number of bytes is a safe upper limit for the number of tokens.
- When the limit is reached, people still get the closest passages.

**The second line of defence** is the monthly limit in the Claude Console, which the account owner sets.
