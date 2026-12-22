# 8. No RAG framework

**Decision.** The search, the merge, the prompt and the checks are plain Python functions. LangChain, LlamaIndex and Haystack are not used.

**Why.** The parts that matter here are the access rule inside the query, the money set aside before the call and the check after it. A framework hides exactly these steps. The whole path from question to answer is about 600 lines and can be read in one sitting.

**What we gave up.** Ready-made connectors for other databases and models.
