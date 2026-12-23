# 5. A light PDF reader in place of Docling

**Decision.** PDFs are read with pypdfium2 and about 100 lines of our own code, which finds headings from bold lines and removes repeated headers and footers.

**Why.** The plan named Docling. It brings in PyTorch and several models, and takes seconds for each page. Our reader went through 126 real government PDFs in 3.5 seconds. The middle document lost 1.5% of its words, and those were headers and footers.

**What we gave up.** Docling understands complex tables, scanned pages and columns. Our reader does not. A PDF with no text at all is refused, and a single page with no text is reported in the log.

**Corrected after the audit.** The first version removed any line that held only a number, because it looked like a page number. In 10 documents this also removed the end of a real sentence, such as the "2006" of "Public Contracts Regulations 2006". Page numbers are now removed only from the top and bottom margins.

**Change this when** scanned documents or wide tables matter.
