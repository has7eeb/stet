# 9. The same search, with a shorter second sort

*The model for the search by meaning was changed later: see [decision 13](0013-a-larger-model-for-the-search-by-meaning.md). The rest still holds.*

**Decision.** The search stays as it was in Phase 2: by words, by meaning with bge-small, and a second sort with MiniLM. The second sort now reads the best 40 passages and not the best 50.

**Why.** We compared 101 ways on 117 open questions, with a rule that was written before: a part must win at least three questions more than it loses in the first eight, or be cheaper and lose none. Only the shorter second sort passed. It won one question, lost none and has a fifth less to read. With 30 passages three questions were lost.

**What we gave up.** The model arctic-m without the search by words found 107 of 117 in the first ten, against 103, and 8 of 10 questions in everyday words, against 6. It lost 8 of 135 documents that were asked for by their code, it won two questions in the first eight and not three, and it needs new vectors in every database.

**What is still missed.** The target for everyday words is 75%. On the open questions we have 60%.

**Change this when** the sealed set shows the same weakness with everyday words. Then try arctic-m first, or let a paid model write the question in other words.

All figures are in [search-phase-3.md](../search-phase-3.md).
