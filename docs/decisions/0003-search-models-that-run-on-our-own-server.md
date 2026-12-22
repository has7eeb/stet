# 3. The search models run on our own server

**Decision.** Two small open models run on the processor with ONNX Runtime. BGE Small (English, v1.5) finds passages by meaning. MiniLM (L6, trained on MS MARCO) then reads the question with each of the best 50 passages and puts them in order.

**Why run them ourselves.** There is no charge for each question, no document text leaves the server during a search, and the results do not change when a company updates its service.

**Why these two.** We compared two embedding models and three rerankers on the 40 practice questions, never on the final ones. This pair found the right passage in the first ten for all 36 questions that have an answer. The next best pairs found 35. With so few questions, one more or one less proves nothing, so simplicity decided: this pair needs no extra code. Together the two files are 226 MB. A smaller pair exists and would be the next one to try if memory became a problem. The first choice, Ettin, was published in a form that made us rebuild its last three layers by hand.

**What we gave up.** Larger paid models are likely to rank better. Both models read English only, and each reads at most 512 pieces of words at a time. That is why passages are about 160 words.

The figures for every model are in [evaluation.md](../evaluation.md).
