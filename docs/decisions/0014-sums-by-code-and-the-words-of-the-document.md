# 14. Code works out sums, and the document speaks where a sentence was removed

**Decision.** Two things can stand in an answer now that the model did not write.

1. **A sum.** The model names two figures and one of seven operations. Code finds both figures, works out the result and shows the whole line. The model never writes the result.
2. **The sentence of the document.** When a written sentence does not pass the check, the sentence that it quoted takes its place, word for word and with a line that says so.

**Why sums.** Seven of the 40 sealed questions about the ferry company needed a sum, and all seven failed. The rules were right to stop them: a result that stands in no document has no proof. Two figures that do stand in a document, and one operation, are proof enough.

**Why the words of the document.** Ten answers that had lost a right conclusion were looked at: nine sealed ones and one from the demonstration. In eight of them the sentence held a name or a number that its quote does not have, mostly from the question or from the title. In one, code found a condition of the quote that the sentence did not have. In one, the local model did not confirm the sentence. The quote itself had been found each time, and it was thrown away with the sentence.

**What we did not do.** We did not make a rule softer. A second paid call to write the sentence again would cost money and could fail in the same way. The quote is there already, costs nothing and cannot be wrong about its own document.

**What it costs.** An answer can now hold a sentence that does not fit the question exactly. So it is marked, it is never counted as a sentence of Stet, and an answer that has nothing else is still called "no answer".

**What a sum cannot do.** One operation on two figures, without rounding and without a chain. No division. It refuses a figure with "up to", "at least" or "about" in front of it, because the result would look more exact than the document is. Code knows that both figures stand there. It does not know that they are the right two, so the line shows both with their sources.

**A sum needs a checked sentence.** At first a sum could stay when its sentence was removed. The review by Codex showed why that is wrong: "a child ticket costs £40" was removed, and "£40 × 2 = £80" stayed. So a sum is only shown when, for each figure of a document, a sentence that passed both checks names it and quotes its place. One sentence per figure is better than one for both: the second check often refused a sentence that joins two documents. The rule costs some right sums, and a wrong price is worse than a missing one.

**When this would change.** If a paid run shows that the model often names the wrong figures, or that readers take the words of the document for an answer.

The details are in [answer-checks.md](../answer-checks.md).
