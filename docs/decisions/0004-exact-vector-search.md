# 4. Vectors are compared one by one, with no index

**Decision.** Each question is compared with every passage that the person can read. There is no HNSW or IVFFlat index.

**Why.** An approximate index looks for near neighbours first and applies the access rule afterwards. For someone who can read only a few documents, most of the neighbours are thrown away and good passages are missed. Comparing everything takes a few milliseconds at 9,000 passages and misses nothing.

**What an audit measured at ten times the size.** With 92,410 passages the vectors took 592 milliseconds and the words took 1,469 (medians, 4 processors, on a busy computer). At 9,241 passages they took 47 and 138. So the search by words becomes too slow first, and it needs an index of its own. See [bm25.md](../bm25.md).

**Change this when** a workspace passes about 50,000 passages. Then add an HNSW index with pgvector's iterative scan, and measure how much it misses for the person with the fewest documents.
