# 13. A larger model for the search by meaning

**Decision.** The search by meaning uses arctic-m (Snowflake Arctic Embed M v1.5, compressed to 8 bits) in place of bge-small. The second sort stays MiniLM on the best 40 passages. Its score now also counts how close a passage is in meaning, times 10. The search by words stays.

**Why.** Questions in everyday words were the weak point. We looked at each miss: 10 of 13 right passages were not among the best 40, so the second model never saw them. In the other 3 it saw them and gave nearly every passage the same low score. arctic-m brings more right passages into the best 40, and closeness decides where the second model cannot.

**How strong the case is.** It only just meets the rule. On 137 open questions the first eight have a right passage for 116, and it was 113: 6 questions fixed and 3 broken, and the rule asks for a net of 3. The weight of 10 was chosen on the same questions. Weights from 5 to 20 give the same 116. In everyday words 21 of 30 are found in the first ten, and it was 18. That is 70%, and the target is 75%. Documents asked for by their code did not get worse: 132 of 135, and it was 128.

**What we gave up.** Every database needs new vectors, and they take twice the space. A load makes them one text at a time, because this compressed model gives another vector when other texts stand in the same batch. That made the first load slower: about 11 minutes on a busy computer.

**The graph keeps bge-small.** Its limits for "close in meaning" were set with that model. It works after a load on the computer that loads, and never on the live server, so the server has no third model.

**What we saw too late.** gte-small, a model as small as the old one, did better with far more closeness: 122 of 137, with 10 fixed and 1 broken. That way was found at the very end, as the best of about 200 on the same questions, so it is not in use.

**The questions that were put aside show the gain.** 20 questions in everyday words were run once, after the choice: 12 and not 8 have a right passage in the first eight, and none was lost.

**Change this when** the sealed questions do not show it. Then go back to bge-small, which needs a new migration and a new load. Try gte-small first when there are new questions to test it with.

All figures are in [search-phase-3.md](../search-phase-3.md).
