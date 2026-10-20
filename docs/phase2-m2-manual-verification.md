# Phase 2: local walkthrough (mock UI and the real local app)

Sections 1–6 cover the M2 development mock UI. Section 7 runs the real M5 stack:
production Next.js in front of `chitragupta serve` and a disposable local SQLite
library, loaded with the invented `synthetic-620` export. Since D-55 the UI uses
the warm editorial theme and shows allowlisted post images. This walkthrough uses
invented data only. It needs the already-installed dependencies; none of these
commands installs or downloads anything.

## 1. Check the checkout and prerequisites

Open a Windows PowerShell terminal and run:

```powershell
Set-Location 'C:\task\chitragupta'
git branch --show-current
git status --short
git log -1 --oneline
Set-Location '.\web'
node --version
node -e 'for (const n of ["next", "react", "@playwright/test", "typescript"]) console.log(n, require(n + "/package.json").version)'
```

The branch must be `phase2/private-library`. Local changes from this repair are
expected; do not discard them. The verified runtime was Node `22.14.0`, Next
`16.4.2`, React `19.3.1`, Playwright `1.63.0`, TypeScript `5.9.3`. Missing modules
mean stop and report the prerequisite. Node `24.21.0` remains an owner-managed
upgrade requirement before M5/M6 acceptance; this guide does not install it.

Check port 3000 without stopping anything:

```powershell
$listeners = @(Get-NetTCPConnection -State Listen -LocalPort 3000 -ErrorAction SilentlyContinue)
foreach ($listener in $listeners) {
    Get-CimInstance Win32_Process -Filter "ProcessId = $($listener.OwningProcess)" |
        Select-Object ProcessId, Name, CommandLine
}
if ($listeners.Count -gt 0) {
    throw 'Port 3000 is occupied. Locate its original terminal and identify the server before proceeding.'
}
```

If the process belongs to an application you started, use **Ctrl+C in its own
terminal** when you intend to stop it, then repeat the check. Do not kill an
unidentified process. If process inspection is denied, report that rather than
assuming the port is free. The earlier failure came from a broken existing
Next.js server on this port; a successful `/learning` response alone did not
prove the detail page worked.

## 2. Start the application

In that terminal, from `C:\task\chitragupta\web`:

```powershell
Remove-Item Env:CHITRAGUPTA_E2E -ErrorAction SilentlyContinue
$env:NEXT_TELEMETRY_DISABLED = '1'
npm.cmd run dev
```

Leave this terminal open. Wait for **Ready** and the local URL. The first visit
to a route may take several seconds to compile. This is the development mock UI;
no FastAPI process, database, token or private export is needed. `npm.cmd run
start` is a different production path and is not the M2 mock walkthrough.

Open a second PowerShell terminal:

```powershell
Set-Location 'C:\task\chitragupta'
Start-Process 'http://127.0.0.1:3000/'
```

Keep browser navigation local. Source-link buttons can open external sites;
do not activate them for this offline walkthrough.

## 3. Walk through the screens

| Screen | What to try | Expected result |
| --- | --- | --- |
| Library `/` | Read the count, use **Load more**, switch the **All / Inbox / In progress / Archived** view, open **Filters**, change Intent, Content or Conflicts, remove a filter chip, then Reset. | Default shows 25 of 612 visible items (620 invented items, eight removed). Pages contain 25 items. At 200 displayed items the UI asks you to refine. Removed items can be included explicitly. |
| Search, within Library | Enter `sqlite` and select **Search**. Try `nonexistentsynthword`, then **Clear search and filters**. | Matching items, an honest no-results state, then the default list. Search is part of Library; there is no separate Search navigation tab. |
| Details | Open an item. Read source text, **Captured details**, **Links and media**, and expand provenance. Try Content → Metadata only. Try Conflicts → Has conflicting revisions and **Show this revision**. | Source and user information stay distinguishable. Metadata-only items show limited context. Revision selection changes the displayed mock text. Synthetic media use reserved `media.example.net` addresses that a manual run does not allowlist, so details state that this source is not displayed; automated runs answer that host locally to exercise images. |
| Triage, within Details | In **Triage and notes**, enter a made-up title, intent, comma-separated topics, workflow and note; select **Save triage**. Navigate back to Library using the app, then return. | **Saved.** appears; edits remain during this page session. Notes are not included in search. A full browser reload restores the original mock dataset. |
| Removal, within Details | Select **Remove from library**, return to Library, enable **Show removed items**, reopen it and select **Restore to library**. | The visibility changes in memory; the mock item is recoverable through the removed-items filter. |
| Import `/import` | Use the synthetic file below, review counters and notes, acknowledge quarantined records if shown, then select **Import … records**. | Staged → Committing → Completed, with simulated history. The preview is canned and does not describe the file's actual records; Library items are not really imported. |
| Learning `/learning` | Open Learning from navigation and inspect a detail-page Learning card. | **Learning is not enabled**. No provider calls, automatic categories, generated knowledge cards or paid processing. |
| Data `/data-controls` | Inspect counts; select **Erase library…**; try an incorrect phrase, Escape or Cancel. Reopen, type `erase my library`, and select **Erase everything**. Navigate to Library, then refresh. | Incorrect text keeps confirmation disabled; cancel changes nothing. Confirmation clears this in-memory mock. Library becomes empty; refresh restores the synthetic dataset. This does not verify real erasure. |

Create only this invented import file in the second terminal:

```powershell
Set-Location 'C:\task\chitragupta'
New-Item -ItemType Directory -Path '.\web\.cache\manual-m2' -Force | Out-Null
Set-Content -LiteralPath '.\web\.cache\manual-m2\synthetic-export.json' -Value '{"tweets":[]}' -NoNewline -Encoding ascii
```

In Import's file picker select
`C:\task\chitragupta\web\.cache\manual-m2\synthetic-export.json`.
The mock intentionally never parses file contents. Its fixed 620-record preview
uses file-size parity to select whether to show quarantine handling. Even this
empty JSON example therefore displays synthetic counts. Use no real export.

For explicit error/empty states, enter these URLs in the address bar (a full
navigation selects a new scenario):

```text
http://127.0.0.1:3000/?scenario=empty
http://127.0.0.1:3000/?scenario=loading
http://127.0.0.1:3000/?scenario=unavailable
http://127.0.0.1:3000/?scenario=unauthenticated
http://127.0.0.1:3000/?scenario=rate-limited
http://127.0.0.1:3000/import?scenario=upload-too-large
```

The loading scenario deliberately never resolves. Return to
`http://127.0.0.1:3000/` with a full reload to reset the scenario and edits.

## 4. Check phone and desktop layouts

In Edge or Chrome press **F12**, then **Ctrl+Shift+M**, select **Responsive**, and
enter the dimensions below. This emulates a phone viewport on your computer;
it does not expose the loopback server to a physical phone.

| Width × height | Expected layout |
| --- | --- |
| 360 × 800 and 390 × 844 | Bottom navigation; filter sheet; stacked detail sections. |
| 768 × 1024 | Header navigation tabs. |
| 1024 × 768 | Left navigation sidebar; filters still open as a sheet. |
| 1440 × 900 | Left navigation plus a persistent Library filter panel. |
| 320 × 800 | Extra reflow check: no page-level horizontal scrolling. |

At each size open Library, Details, Import and Data confirmation. Check readable
text, no horizontal page overflow, reachable bottom content, uncut controls,
and long/unbroken source text. Use Tab and Shift+Tab to check visible focus;
Escape should close dialogs and return focus to the opener. Do not interpret
emulation as verification on a physical phone. The owner approved the reworked
165-image V15 gallery (D-57) and continues the local check here.

## 5. Run the existing automated checks, if desired

These use installed packages only. Playwright now owns port **3100**, refuses
an existing listener there, and uses `.next/e2e`; the manual server uses port
3000 and `.next/dev`. Do not run two Playwright suites at once.

```powershell
Set-Location 'C:\task\chitragupta\web'
node -e 'const fs=require("fs"), p=require("playwright-core").chromium.executablePath(); console.log(p); if(!fs.existsSync(p)) process.exit(1)'
if ($LASTEXITCODE -ne 0) { throw 'Cached Chromium is missing. Stop; do not download it.' }
npm.cmd run typecheck
if ($LASTEXITCODE -ne 0) { throw 'Typecheck failed.' }
npm.cmd run lint
if ($LASTEXITCODE -ne 0) { throw 'Lint failed.' }
npm.cmd run test:e2e -- --project=mobile-390 --grep=item-typical --workers=1 --output=.cache/manual-m2-focused
if ($LASTEXITCODE -ne 0) { throw 'Focused test failed; inspect its error context and trace.' }
npm.cmd run test:e2e -- --output=.cache/manual-m2-regression
if ($LASTEXITCODE -ne 0) { throw 'Regression suite failed; preserve the report and artifacts.' }
```

The output directories preserve the original `test-results` failures. The HTML
report is regenerated. Expected suite disposition (2026-10-20) is 221 passed and 59 existing
viewport-scoped skips; skips are not passes. Never update screenshot baselines
just to make a failure disappear. A port-3100 conflict should stop the run before
any test, without reusing or terminating the occupying process.

## 6. Stop and understand the limits

Return to the terminal running `npm.cmd run dev` and press **Ctrl+C**. If Windows
asks **Terminate batch job (Y/N)?**, enter **Y** for this terminal's command.
Playwright shuts down its own server after tests. Neither action is a reason
to stop an unrelated process.

The M2 client is an in-memory simulation selected in development. App navigation
preserves its changes; reload/new tab creates a fresh mock. Search uses simple
case-insensitive substring matching of every word, not production SQLite FTS.
Import, conflict responses, authentication errors and erasure are simulated.
UI copy about local storage, permanence or successful import describes intended
product behavior; it is not evidence of persistence in M2. The mock makes no
`/api` calls; its only browser-storage write is the D-55 image opt-out when you
change it. In development the mock unlock page accepts only the invented token
`synthetic-launch-token-not-a-secret`. No real credentials, private data, live
Turso, learning provider or production security boundary is tested here.

## 7. Run the real local app (M5)

This uses a new, disposable library database under your temp folder and the
invented export. Never point it at a real export in this walkthrough (O8 is
separately gated). Ports 8000 and 3000 must be free (section 1 shows the check).

**Terminal A: prepare and start the API.** From `C:\task\chitragupta`:

```powershell
Set-Location 'C:\task\chitragupta'
$env:PYTHONPATH = 'src;.'
$env:PYTHONDONTWRITEBYTECODE = '1'
$py = 'C:\task\chitragupta\.venv\Scripts\python.exe'
$demo = Join-Path $env:TEMP 'chitragupta-demo'
New-Item -ItemType Directory -Path $demo -Force | Out-Null
& $py -B -c "from pathlib import Path; from chitragupta.windows_security import protect_private_path; protect_private_path(Path(r'$demo'))"
& $py -B -m tests.synthetic620 export "$demo\synthetic-620.json"
& $py -B -c "import sys; from chitragupta.cli import main; sys.exit(main(['migrate', '--database', r'$demo\library.sqlite3']))"
& $py -B -c "import sys; from chitragupta.cli import main; sys.exit(main(['serve', '--database', r'$demo\library.sqlite3']))"
```

`serve` never migrates. It verifies the database, binds `127.0.0.1:8000` and prints
**One-time local launch token** once. Keep the terminal open; the token works for
one browser session. To get a new token, stop with **Ctrl+C** and run the last line again.

**Terminal B: build and start the web app.** From `C:\task\chitragupta\web`:

```powershell
Set-Location 'C:\task\chitragupta\web'
Remove-Item Env:CHITRAGUPTA_E2E -ErrorAction SilentlyContinue
$env:NEXT_TELEMETRY_DISABLED = '1'
npm.cmd run build
npm.cmd run start
```

Open `http://127.0.0.1:3000/`. The library shows **Your session has ended**; choose
**Unlock** and paste the token. Then:

| Step | Expected result |
| --- | --- |
| Import → select `%TEMP%\chitragupta-demo\synthetic-620.json` → **Import 620 records** | 620 checked, 0 quarantined; **Import completed. 620 new items added.**; history shows the run. |
| Library: search `zephyrquill`, then `quokkadb tagged` | 3 and 5 matches; operators such as `NEAR(` are treated as text. |
| Open an item → **Triage and notes** → save; reload the page | The triage persists after reload; the private note is not searchable. |
| Images | Synthetic media use reserved `media.example.net` addresses, which a normal build does not allowlist, so details say their source is not displayed. Real X images (`pbs.twimg.com`) display lazily; Data → **Post images** turns them off. |
| Data → **Erase library…** → `erase my library` | All 620 items erased; the library is empty. **End session** returns to Unlock. |

Stop both servers with **Ctrl+C** in their own terminals, then delete the demo folder:

```powershell
Remove-Item -LiteralPath (Join-Path $env:TEMP 'chitragupta-demo') -Recurse -Force
```

**Automated integrated run.** `npm.cmd run test:integrated` builds Next into
`.next/e2e-prod`, starts it on port 3200 and `serve` on 8100 over a fresh temporary
database (ports must be free), runs the whole chain on one worker and deletes the
database afterwards. It also rebuilds the normal `.next` build for its bundle scan and
briefly starts a second server on port 3201 against an unused API port (8199) to
check that an unreachable API logs nothing private. Ports 3200, 3201, 8100 and 8199
must be free. Expected (2026-10-20): 105 passed. If the API in Terminal A is stopped,
`/api` calls answer a fixed `503 database_unavailable`, which the UI maps to the
unavailable state the mock matrix covers (not browser-tested against a stopped API). See [M5 evidence](phase2-m5-verification.md).
