# 5. A light PDF reader in place of Docling

**Decision.** PDFs are read with pypdfium2 and about 100 lines of our own code, which finds headings from bold lines and removes repeated headers and footers.

**Why.** The plan named Docling. It brings in PyTorch and several models, and takes seconds for each page. Our reader went through 126 real government PDFs in 3.5 seconds. The middle document lost 1.5% of its words, and those were headers and footers.

**What we gave up.** Docling understands complex tables, scanned pages and columns. Our reader does not. A page with no text layer gives an error instead of an empty document.

**Change this when** scanned documents or wide tables matter.
