# Phase 2 M2: local mock UI walkthrough

Verified against `phase2/private-library`, baseline commit `32f5bd2`, with the
2026-10-19 Playwright server-isolation repair. This walkthrough uses invented
data only. It needs the already-installed dependencies; none of these commands
installs or downloads anything.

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
| Library `/` | Read the count, use **Load more**, open **Filters**, change Workflow, Intent, Content or Conflicts, then Reset. | Default shows 25 of 612 visible items (620 invented items, eight removed). Pages contain 25 items. At 200 displayed items the UI asks you to refine. Removed items can be included explicitly. |
| Search, within Library | Enter `sqlite` and select **Search**. Try `nonexistentsynthword`, then **Clear search and filters**. | Matching items, an honest no-results state, then the default list. Search is part of Library; there is no separate Search navigation tab. |
| Details | Open an item. Read source text, **Captured details**, **Links and media**, and expand provenance. Try Content → Metadata only. Try Conflicts → Has conflicting revisions and **Show this revision**. | Source and user information stay distinguishable. Metadata-only items show limited context. Revision selection changes the displayed mock text. Remote media is not fetched. |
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
emulation as verification on a physical phone. Owner visual acceptance of the
150-image gallery remains pending.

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
report is regenerated. Expected suite disposition is 193 passed and 40 existing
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
product behavior; it is not evidence of persistence in M2. The mock writes no
browser storage and makes no `/api` calls. No real credentials, private data,
live Turso, learning provider or production security boundary is tested here.
