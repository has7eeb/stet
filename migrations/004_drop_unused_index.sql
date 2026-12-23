-- PostgreSQL applies the access rule to a passage before it looks at its words, because a text search could otherwise
-- give hints about hidden passages. So it never uses this index for a person's search. It was 7 MB and slowed loading.
DROP INDEX stet.passages_words;
