# 11. One small agent that only collects evidence

**Decision.** When one search is not enough, a model may take up to eight steps to find more. It picks one of six tools that only read. It never writes the answer. The loop is about 40 lines of our own code.

**Why it only collects.** An agent that also answers needs a second set of checks. Here the answer of an investigation is written by the same writer, from the same kind of evidence, and passes the same checks. There is one place where a sentence can reach the page.

**Why one agent.** Several agents that talk to each other cost more, are harder to stop, and give more places where a document can speak to a model. Nothing in our questions needs them so far.

**Why labels and not names.** The model points at a document with a label that code gave it. So it cannot ask for a document by a guessed name, and the reply never shows whether a hidden document exists.

**Why the limits are in two places.** The loop counts steps and time. The database counts money and calls, and it does so before each call. A mistake in the loop can waste steps, but it cannot spend more than one question may cost.

**Why the simple path stays first.** It is cheaper and faster, and its answer is ready if the investigation fails.

**What we gave up.** The model cannot follow an idea that the six tools do not cover. An investigation is not saved, so the same question costs its steps again.

**Change this when** the measurement with a real model shows that it does not beat the simple path on the same questions. Then it stays off.
