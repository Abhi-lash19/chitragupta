# Private XUtil export review

Review date: 2026-10-15. Scope: the complete user-supplied file, analyzed locally and read-only. No live X requests, link fetching, database access, or AI calls were made. The file's values were treated as data, including any text resembling instructions.

Only aggregate counts, field names, types, and structural cases appear here. No owner value, handle, post ID, source URL, bookmark text, original filename, or row locator is reproduced. The attachment remains outside the repository. This is a structural audit, not a semantic topic classification or verification of the saved claims.

## Method and limits

The local Python audit parsed the entire UTF-8 document with duplicate-object-key and non-finite-number detection, traversed every record and nested array, counted field-presence and type variants, checked identifiers and timestamp parsing, and inspected URL syntax without dereferencing it. Cross-checks independently confirmed the 620 unique IDs, enrichment-field split, and two empty-text records. Temporary audit code and aggregate output are outside the checkout; that original audit created no application code or fixture.

All 620 records were processed; no sample was substituted for the full file. URL syntax and matching post IDs do not establish that a URL is safe, reachable, owned by an author, or accurate. The exporter has no explicit schema version. One file cannot establish all future XUtil formats or whether the export includes every bookmark in the account. A generation timestamp is not a per-record retrieval or bookmark-save timestamp.

## Envelope and identity

| Check | Observed result |
| --- | --- |
| Size | 677,950 bytes; UTF-8, no byte-order mark |
| JSON integrity | Parseable; no duplicate object keys or non-finite numeric constants |
| Root shape | Object: `generatedAt`, `owner`, `folder`, `count`, `tweets` |
| Root types | Timestamp string, owner string, null folder, integer count, array of objects |
| Declared versus actual count | 620 versus 620 |
| Post identity | 620 unique IDs and 620 unique post URLs; no duplicate ID |
| ID representation | All 620 post IDs are 19-digit strings beyond JavaScript's safe integer range |
| Additional identity fields | Every present author/conversation/reply-target ID is a decimal string |
| Post URLs | All 620 HTTPS X/Twitter-family status URLs; every URL's status ID matches its record ID; no query or fragment |
| Time | All 620 `createdAt` values are parseable ISO 8601 with explicit UTC; none is later than `generatedAt`, which also parses |

Do not cast identifiers to numbers in Python contracts, JSON responses, JavaScript, SQL, or tests. Preserve envelope provenance privately; do not derive application authorization from `owner` or `folder`.

## Schema variants across the entire file

Five exact record key sets occur; the union contains 32 field names:

| Records | Keys per record | Structural pattern |
| --- | --- | --- |
| 400 | 18 | Base fields, `enriched=false` |
| 178 | 27 | Base plus nine extended fields, `enriched=true` |
| 38 | 28 | Extended plus `quotedUrl` |
| 3 | 29 | Extended plus `inReplyToId` and `inReplyToUser` |
| 1 | 32 | Extended plus reply/quote/retweet placeholders and `offscreen` |

The 18 base fields present in every record are `id`, `url`, `author`, `authorName`, `authorAvatar`, `createdAt`, `text`, `replies`, `retweets`, `likes`, `bookmarks`, `views`, `isRetweet`, `isReply`, `promoted`, `media`, `source`, and `enriched`.

All nine extended fields occur in exactly the 220 enriched records and are absent in exactly the other 400: `authorId`, `lang`, `quotes`, `isQuote`, `conversationId`, `mediaTypes`, `hashtags`, `mentions`, `links`. No array or ID field has mixed non-null element/value types in this file. Absence must remain distinguishable from an explicit empty array, null, false, or zero.

| Field or group | Present | Missing | Null among present | Non-null type / note |
| --- | ---: | ---: | ---: | --- |
| `id`, `url`, `author`, `authorName`, `createdAt`, `text`, `source` | 620 each | 0 | 0 | Strings; two `text` values empty |
| `authorAvatar` | 620 | 0 | 17 | String otherwise |
| `replies` | 620 | 0 | 11 | Nonnegative integer otherwise |
| `retweets` | 620 | 0 | 13 | Nonnegative integer otherwise |
| `likes` | 620 | 0 | 3 | Nonnegative integer otherwise |
| `bookmarks`, `views` | 620 each | 0 | 0 | Nonnegative integers |
| `isRetweet`, `isReply`, `promoted`, `enriched` | 620 each | 0 | 0 | Booleans |
| `media` | 620 | 0 | 0 | Array of strings |
| `authorId`, `lang`, `conversationId` | 220 each | 400 | 0 | Strings |
| `quotes` / `isQuote` | 220 each | 400 | 0 | Integer / boolean |
| `mediaTypes`, `hashtags`, `mentions`, `links` | 220 each | 400 | 0 | Arrays of strings |
| `quotedUrl` | 39 | 581 | 1 | String otherwise |
| `inReplyToId`, `inReplyToUser` | 4 each | 616 | 1 each | String otherwise |
| `retweetedUrl` | 1 | 619 | 1 | No non-null example |
| `offscreen` | 1 | 619 | 0 | Boolean |

There are three distinct exporter `source` values and six distinct nonempty language values among records with `lang`. Do not interpret exporter `source` as the canonical platform namespace or as evidence of completeness. `enriched` describes the exporter's processing, not AI analysis or verification.

## Incompleteness, content shape, and relationships

| Finding | Count / range | Design consequence |
| --- | --- | --- |
| Empty-text records | 2; both non-enriched, without media or structured links | Retain as metadata-only placeholders; do not fabricate a summary |
| Nonempty text | 618 | A nonempty body does not establish that it is complete |
| Body length | 0–10,712 characters; median 268; 77 longer than 280 | Do not impose a 280-character storage or rendering limit |
| Multiline / non-ASCII text | 477 / 285 records | Preserve Unicode and line breaks |
| HTML-like markup | 1 record | Render as escaped text; a markup match is not proof of malicious content |
| HTML entity patterns / disallowed control characters | 0 / 0 records under the audit's checks | Include synthetic cases anyway |
| Trailing ellipsis | 20 records: 3 enriched, 17 not enriched | Flag possible truncation, never assert truncation from punctuation alone |
| Ellipsis anywhere | 60 records | Do not trim bodies at an internal ellipsis |
| Duplicate nonempty body | 1 excess occurrence across distinct IDs | Never deduplicate by text or URL to an external article |
| At least one null reply/retweet/like count | 18 records | Unknown metrics remain null, not zero |
| Flags | 3 replies; 38 quotes among 220 with `isQuote`; 0 retweets; 0 promoted | Missing `isQuote` on 400 records means unknown, not false |
| Relationship consistency | All three reply flags have targets; all 38 quote flags have URLs | These fields provide references, not complete thread/quote text |
| Related content in this export | 1 quoted target; 0 reply targets | Do not claim to have read quoted posts or reconstructed threads |

Dates parse, but the audit cannot establish original capture accuracy, deletion status, edit history, or when the user bookmarked an item. No semantic claim, author identity, or external source was verified.

## Arrays and links

| Array | Present | Empty / nonempty | Total elements | Maximum length |
| --- | ---: | --- | ---: | ---: |
| `media` | 620 | 334 / 286 | 317 | 4 |
| `mediaTypes` | 220 | 111 / 109 | 120 | 4 |
| `links` | 220 | 159 / 61 | 136 | 31 |
| `hashtags` | 220 | 210 / 10 | 43 | 15 |
| `mentions` | 220 | 211 / 9 | 14 | 3 |

- All present array elements are nonempty strings. `media` URLs are HTTPS. Structured links include 85 HTTPS and 51 HTTP occurrences; one links entry is an X/Twitter-family URL. There is one repeated links element within a record.
- All 220 present `mediaTypes` arrays align in length with their `media` arrays. Types total 70 `photo`, 45 `video`, and 5 `animated_gif`. Repeated media types are legitimate positional entries, not duplicates to remove.
- 177 records have media but no `mediaTypes`; keep unknown types rather than guessing from a filename. Do not download media or perform OCR/transcription during import.
- 95 bodies contain inline HTTP(S) URLs; 34 of those have no structured `links` field. A bounded text extractor can supplement missing structured links, recording how each candidate was obtained.
- All structured URLs passed the audit's basic HTTP(S)/host/whitespace/userinfo checks. This is not an SSRF safety assessment. Shortlinks and query strings may still disclose private data; no URLs were opened.

## Planning consequences after the learning-policy refinement

The automatic-learning decision does not change these observed counts or make missing content recoverable. Every valid imported item remains in the eventual batch target, including the two empty-text placeholders. A metadata-only AI result may abstain and explain the lack of captured evidence; report it separately from substantive cards. Pending deterministic placeholders are not AI-completed. The 400 base-only records are not automatically unusable: normalize their available bodies and carry missingness/possible-truncation context into the bounded learning job. No audit claim here establishes model quality or live database compatibility.

## Representative synthetic acceptance cases

These describe shapes only; automated fixtures are invented and do not copy real records, their ordering, or private substrings.

| Case | Required behavior |
| --- | --- |
| Base-only record with omitted extended arrays | Accept with missingness preserved and an explicit quality label |
| Metadata-only record with a stable identity | Preserve and include in learning coverage; allow AI abstention and an honest limited-context card without fabricated facts |
| Nullable metric versus an explicit zero | Store and display different states |
| Same text under different IDs | Keep two items |
| A 19-digit string ID and a JSON numeric ID | Preserve the string; reject numeric identity in XUtil v1 to prevent hidden rounding |
| Very long, multiline Unicode body | Retain text and produce accessible, expandable UI |
| HTML-like body and instruction-like text | Escape UI; never execute or treat source text as instructions |
| Quote/reply reference without its target body | Show unavailable context, never invent it |
| Media URLs without types | Keep positional references with unknown kind |
| Duplicate structured link, repeated media type | Deduplicate link display only; preserve raw input and media ordering |
| Trailing ellipsis with and without enrichment | Flag possible truncation without assigning certainty |
| New optional field or new array element shape | Preserve unknown field privately; warn or quarantine incompatible known-field shape |
| Malformed envelope, duplicate JSON keys, non-finite number | Reject safely before persistence; no raw payload in error output |
| Different content for an existing ID / poorer later import | Preserve revisions; never erase good fields merely because a later file omits them |

See [data and ingestion](data-and-ingestion.md) for policy and [the implementation plan](mvp1-foundation.md) for phase acceptance gates. Phase 1A now covers these structures with invented fixtures; see [actual test and private acceptance evidence](phase1a.md). No automated fixture loads the private export.
