# 2. The database decides who can read a passage

**Decision.** Row-level security filters every row before the search sees it. The live server signs in as `stet_app`, which can only read, owns nothing and cannot skip the rules. Each request sets the person and the workspace for one transaction. If nothing is set, no rows come back.

**Why.** Filtering in application code means that one forgotten `WHERE` leaks a document. Filtering after the search is worse: the ranking has already used the hidden text, and the number of results gives it away.

**Details worth knowing**
- The access group is part of the foreign key from passage to version to document. A passage can never have a different group from its document.
- Membership is read at the time of the question, so removing a person works at once.
- People, workspaces, groups and sources are protected too. The name of a source can be a secret.
- "Not found" and "not allowed" give the same reply, byte for byte.
- A file with no access rule is refused when it is loaded. There is no default.

**The limit of this.** The rules decide who can open a passage. They do not stop a person from copying what they are allowed to read, and they do not prove who the person is. In this demonstration signing in is simulated.

**The login of the server must be guarded.** `stet_app` tells the database who is asking, and the database believes it. Someone who steals this login can name any person and read every document, but cannot change one. In a real company the database should check a signed token from the sign-in service itself.
