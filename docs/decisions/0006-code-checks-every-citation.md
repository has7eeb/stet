# 6. Code checks every citation, and a sentence without proof is removed

**Decision.** The model replies with sentences and quotes in a fixed format. Ordinary code then looks for each quote in the passage it names. A sentence is shown only when all its quotes are found word for word, all its numbers are in a quote, it gives no verdict that no source gives, and it says "not" only when a quote does. The page shows the words of the document at that position, not the model's copy of them.

**Why.** A second model that checks the first can make the same mistake. A text search cannot be talked into anything.

**What this does not prove.** It proves that the words exist. It does not prove that the sentence understood them. A "not" that the sentence leaves out is not caught. The page therefore always shows the quote next to the sentence, and Phase 3 measures how often a sentence and its quote disagree.

**Why there is no "you comply" or "you fail".** Whether a company meets a rule depends on facts that may not be in the documents. Stet shows the limit and the figure side by side and leaves the decision to a person.
