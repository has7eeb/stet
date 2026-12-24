# 10. Plain rules build the graph, and doubt is not shown

**Decision.** Facts, links and disagreements are found by rules in plain code. A pair that the rules cannot decide is stored as "unclear" and is not shown to anybody. The graph lives in the same PostgreSQL database.

**Why.** Every warning can name the rule and the two sentences behind it. The job costs nothing and takes seconds, so it can run after each load. A wrong warning costs more trust than a missing one: the first version called 1,095 pairs a conflict, and of 50 read by hand about 2 were. The rules now leave 4, and 2 of them are right.

**What it costs.** Two sentences with different words are missed. Of 28 planted pairs, 19 are shown and 5 more are stored as "unclear" or as "same meaning". Warnings of the label "replaced" are right in 29 of 38 cases (76%), which is below the target of 80%.

**Also tried.** A free local model that judges whether two sentences contradict each other (`cross-encoder/nli-deberta-v3-xsmall`, 284 MB) halved the wrong conflicts of the first version. The rules alone now remove far more, so it was left out. It can still be added as a judge.

The larger local model that checks answers was then tried on the pairs that the rules leave open. It would have added 15 warnings, 4 of them right, so it was left out too.

**Change this when** a judge that reads both sentences is allowed and paid for. The place for it exists: `Judge` in `src/stet/graph/compare.py`.
