# Where the documents come from

Stet uses public documents and invented documents. It uses no private, client or personal data.

## Public documents

| Set | Documents | Publisher | Licence |
|---|---|---|---|
| Government buying policy | 190 | GOV.UK (Cabinet Office and others) | Open Government Licence v3.0 |
| Government tender notices | 55 | Find a Tender | Open Government Licence v3.0 |
| Employment guides | 20 | GOV.UK | Open Government Licence v3.0 |

Contains public sector information licensed under the [Open Government Licence v3.0](https://www.nationalarchives.gov.uk/doc/open-government-licence/version/3/).

- `scripts/fetch_public.py` downloads them. `data/public/manifest.json` gives the address, the date and a fingerprint of each one.
- Email addresses and phone numbers in the usual UK and international forms are found by pattern and removed before a document is saved, even when they are public on the original page. A form that the pattern does not know would stay.
- The unchanged pages are kept in `cache/` on the computer that fetched them. That folder is never committed.
- The text is a copy from December 2026. Use the original page for real decisions. Each document in Stet links to it.

## Invented documents

Halvenstow is an invented maintenance and cleaning company. Its policies, contracts, emails, messages, board papers and people are all made up, and every one is marked as invented on the page. Real companies have similar names. There is no link with any of them.

- The text is in `data/halvenstow/`, one Markdown file for each version. `scripts/build_halvenstow.py` turns it into real PDF, Word, email, chat, wiki and table files, so the readers are tested on real formats.
- `data/halvenstow/answer-key.yaml` lists 40 planted facts: old copies of a rule, real conflicts, rules that cover different contracts, changes that have not started, and plans that must not be used as proof. A test checks that each quote is in its file, word for word.
- `scripts/make_routine_records.py` makes 64 ordinary records, so that the important files have to be found among dull ones.
