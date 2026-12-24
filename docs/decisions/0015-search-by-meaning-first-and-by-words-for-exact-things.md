# 15. Search by meaning first, and by words for exact things

**Decision.** A question is searched by its meaning, and the second model puts the best 40 passages in order, together with closeness. The search by words (BM25) runs only when the question can ask for something exact: when it holds a number, as every code does ("ABC 05/11"), or words in quotation marks. Both models stay.

**Why.** The rule was written before the comparison: the simplest way becomes the standard one if it loses at most two more questions than it wins in the first eight, and loses no document that is asked for by its code. Five ways were compared on 251 questions with an answer. All are open or used by now, so nothing here is a sealed result. A lead of two questions can be chance: the new way is as good as the old one, not better.

| Way | First eight, of 251 | Won, lost against before | Codes as in the title, of 135 | Won, lost | Passes |
|---|---|---|---|---|---|
| Before: words and meaning, then the second model | 218 | | 132 | | |
| Meaning only | 215 | +8, -11 | 118 | +1, -15 | no |
| Meaning, and words for a code | 214 | +7, -11 | 135 | +3, -0 | no, by one question |
| Meaning, then the second model | 220 | +3, -1 | 123 | +0, -9 | no |
| **Meaning, then the second model, and words for a code** | 220 | +3, -1 | 132 | +0, -0 | **yes** |

With the code in another form ("ABC 12" for "ABC 012") the chosen way finds the same 87 of 132 as before.

**Exact phrases needed one more condition.** The rule did not ask about them. We made 96 questions of the kind *Where does it say "five words in a row"?* from phrases that stand in one document only. Before, 72 had the right passage in the first eight, and with the chosen way 40. So quotation marks start the search by words too. The review then showed that a code in small letters was not seen as one. So any number starts it now, which is one simple condition in place of a search for codes. Both were changed after the comparison, and that is why they are told here on their own. The table does not change: 220 of 251 and 132 of 135. Rare names did not get worse: 39 of 39.

**What it does not bring.** It is one search less, and not much more. The search by words took 45 ms in the middle, and the second model takes 1.3 seconds. No code could be deleted, because questions with a code still need the search by words and the merging.

**Why the second model stays.** Without it the rule is missed by one question. With it 12 more questions are found and 6 are lost, the right passage stands first in 163 and not 154, and codes in another form are found in 87 and not 76.

**Hidden passages.** Both searches still run as the person who asks, inside the same database rules. The leak tests are unchanged and pass.

**Change this when** the fresh questions of Phase 3.1 lose more than two questions net against the old way, or when people search for exact words without quotation marks.

All figures are in [search-phase-3.md](../search-phase-3.md#phase-31-is-a-simpler-search-good-enough).
