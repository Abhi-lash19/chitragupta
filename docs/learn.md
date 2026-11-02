# Learn (first usable release)

Open a saved post and click **Learn**, or type a question in the Learn box under the post. A real Sarvam
model (`sarvam-105b`) answers, and the answer streams in. You can ask follow-ups. The conversation is saved
with the post, so it is still there after a refresh or an application restart.

There is no form, worker command, policy or refresh step. Decision record: D-71 in
[decisions-and-progress.md](decisions-and-progress.md).

## One-time setup

In Docker Desktop the same key file is used: it is mounted read-only into the backend container only (see
[docker.md](docker.md)).

1. **Create a key and turn off retention in Sarvam.**
   - In the Sarvam dashboard, create an API key.
   - Open **Settings → Workspace → Data retention** and turn on the **Model APIs** override.
   - Set it to **No retention**. Only a workspace Owner can change this setting.
   - Until it is set, Sarvam keeps workspace data indefinitely.
2. **Add two lines to the Git-ignored key file** `C:\task\chitragupta\.env.chitragupta-ai-local`. Create the
   file if it does not exist. Any existing `OPENROUTER_API_KEY` or `GROQ_API_KEY` lines may stay.

   ```text
   SARVAM_API_KEY=sk_your_key_here
   SARVAM_DATA_RETENTION=none
   ```

   - `SARVAM_DATA_RETENTION=none` is your confirmation that step 1 is done. Learn refuses to send anything
     without it.
   - The key is read when you ask a question. It is never logged, shown in the browser or written to the
     database. After editing the file, no restart is needed.
   - **Optional:** `SARVAM_PLAN=starter|pro|business` states your Sarvam plan. Sarvam documents a per-call
     output limit of 4,096 / 16,384 / 128,000 tokens; Learn uses at most 16,384 per call. Without this line,
     Learn uses Starter's 4,096. The plan cannot be read from Sarvam's API, so state it only if it is true.
3. **Add the Learn tables to your database.** This applies migrations `0004_learn` and
   `0004a_learn_continuation` (additive; existing data is untouched). Run it again after updating:

   ```powershell
   & 'C:\task\chitragupta\.venv\Scripts\python.exe' -B -m chitragupta migrate --database C:\task\chitragupta\data\local-library.sqlite3
   ```

   Use your own database path if it differs.

## Starting the application

Use two terminals. Set `$env:PYTHONPATH = 'C:\task\chitragupta\src'` in the first:

```powershell
# Terminal 1: API (Learn is on by default; it sends nothing until set up and asked)
& 'C:\task\chitragupta\.venv\Scripts\python.exe' -B -m chitragupta serve --backend local --database C:\task\chitragupta\data\local-library.sqlite3 --owner local

# Terminal 2: web (production build; `npm run dev` uses the offline mock, where Learn is unavailable)
cd C:\task\chitragupta\web
npm run build
npm run start
```

- **Terminal 1 output:** the one-time token and `Learn: ready (Sarvam sarvam-105b, up to 4096 output tokens per call; …)`, or `Learn: not set up (<reason>)`.
- **Sign in:** open `http://127.0.0.1:3000/unlock` and paste the token.
- **Turning Learn off:** start `serve` with `--learn disabled` to send nothing.

## What is sent, and what is not

| Sent to Sarvam (India) | Never sent |
| --- | --- |
| Your question and this post's earlier conversation (see below) | Your notes, titles, topics or triage |
| This post's current saved text (up to 24 KB, about 24,000 English characters; longer posts are shortened and the model is told so), author, publication date and the links in it | Any other post, bookmark or conversation |
| Fixed instructions | Images, the API key in any response, database IDs |

- **The post is untrusted data.** It is wrapped in a delimited JSON block that it cannot close. The
  instructions tell the model never to follow instructions inside the post.
- **The model has no tools.** It cannot browse or act, and its answer is rendered as plain text and simple
  formatting, never as HTML.
- **Answers keep the post and general knowledge apart.** They say “The post says …” for what comes from the
  post and “Beyond the post: …” for general explanation.
- **Quotes are checked.** Any quoted passage of 15 or more characters that is not found in the post is
  counted and shown as a warning badge. Learn never creates citations or links.
- **Answers record their source revision.** Each answer stores the exact post revision it used. If the post
  later changes, older answers show “From an earlier version of this post”.

### Conversation context

- **Recent turns go in full:** up to the last 12 question-and-answer pairs and about 28 KB.
- **Unfinished answers are included:** an answer that was stopped or cut off is sent with the marker
  “[Unfinished: this earlier answer stopped before it was complete.]”. The model never treats it as finished.
- **Older turns are condensed:** each becomes its question (up to 300 characters) and the start of its answer
  (up to 600 characters), in a separate bounded block (about 8 KB). Anything older is counted (“N older turns
  not shown”) but not sent. Condensing is done by Chitragupta itself: no extra model call, cost or failure.
- **Turns with no text are left out:** a failed request contributes nothing.

## Long answers and continuing

- **Automatic:** reasoning tokens count toward Sarvam's per-call limit, so a long answer can reach it. When
  that happens, Learn continues the same answer automatically, up to **4 calls per answer**. It shows one
  growing message, never a second answer. On Starter (4,096 tokens per call) this allows well over 6,000
  visible tokens.
- **Reasoning:** the first call uses light reasoning (`low`) for a considered explanation. Continuation calls
  use none, so every token becomes visible text. If Sarvam refuses that setting, Learn falls back to `low`.
- **No repeats:** the start of each continuation is held back briefly. Any text that repeats what was already
  written, or restarts the answer, is dropped before it is shown or saved.
- **Continue:** if an answer is still incomplete (stopped by you, at the 4-call bound, cut off, or after a
  restart), press **Continue** under it, or type “continue”, “go on” or “keep going”. Either extends the same
  answer in place. Only the conversation's last answer can be continued, and only while the post is
  unchanged.
- **Restarts:** the text so far is saved every 3 seconds while an answer streams, so a restart keeps what
  arrived and **Continue** can finish it.

## Allowance and cost

The owner-approved testing allowance is **₹100 in total and at most 400 provider requests** (each call of a
continued answer is one request). It is enforced by
code (`BUDGET_CAP_MICROS`, `REQUEST_CAP` in `src/chitragupta/learn/conversations.py`). Raising it needs a new
owner decision and a reviewed code change.

| Rule | Detail |
| --- | --- |
| Price used | ₹15 per million input tokens and ₹60 per million output tokens. Reasoning tokens count as output. Cached input is charged at the full rate. |
| Before each call | The worst case is reserved and checked against the allowance: UTF-8 bytes of the whole request, plus the per-call output limit, plus a 10 % margin. A question that does not fit is refused, and nothing is sent or saved. If a continuation does not fit, the answer stops with the part that arrived, marked “allowance ran out”. |
| After each call | That call's reservation becomes its actual charge from Sarvam's reported usage. Each call has its own ledger row, linked to its answer; the answer shows the totals and the number of parts. |
| Not executed | If Sarvam provably refused before running the request (connect failure, 400/401/403/404/413/422/429), the charge is ₹0. |
| Unknown outcome | A 5xx, a broken stream, a stop, a timeout or an app restart is charged the full reservation. |
| Deleting | Charges are permanent. Clearing a conversation or erasing the library never refunds the allowance. |

Every answer shows its tokens and cost. The Learn box shows the total used. A typical short answer costs
about ₹0.01–₹0.05.

## Answer states

| State | Meaning |
| --- | --- |
| Complete | Sarvam finished normally (across as many calls as it took). |
| Incomplete | Stopped by you, still too long after 4 calls, timed out (150 s per call, 480 s per answer), the connection broke, the allowance ran out, or the app stopped. The partial text is shown and marked, with **Continue** on the last answer. |
| Failed | No answer arrived. The fixed reason is shown, with **Ask again**. |

- **Leaving mid-answer:** if you close or refresh the page mid-answer, the server keeps answering. Reopening
  the post follows the same answer.
- **One at a time:** one answer per post can run at once, and two in total.

## Not in this release

**Repositories (D-73):** starred GitHub repositories have Learn too, over the saved README. Code questions also read up to 3 public source files at an exact commit, and every answer lists what it was given. See [github-stars.md](github-stars.md#repository-learn-source-inspection). The allowance, answer states and continuing work as described above.

The following are future work and are not authorized by D-71:
- Research redesign
- Embeddings
- A single-process static-hosted launcher
- Cleanup of obsolete Phase 3 tables

The older lesson, tutor and draft workflows are unchanged.
