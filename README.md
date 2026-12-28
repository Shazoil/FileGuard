# CipherVale FileGuard 6

A Windows file integrity monitor built with Python and PySide6.

**What happens when a changed file is restored?** The current scan matches the baseline again. FileGuard keeps both observed changes in the session history so you can investigate what happened between scans.

| Detect | Investigate | Verify |
| --- | --- | --- |
| SHA-256 content checks and Windows change notifications | Filter by severity, filename and change type in Qt | Check authenticated baselines and completed logs before exporting |

![Dashboard with simulated changes](FileGuard-Qt.png)

## Run from source

Install Python 3.15 x64 with Tk, then run Install-Qt.cmd once and Start.cmd to launch. The isolated .qt-env uses PySide6 Essentials. Run the commands below from the source folder.

## Display and compatibility

The Qt 6 frontend draws at native display density. Windows controls the caption with dark mode requested. V3–V5 authenticated baselines still require the original folder path, Windows account and key. Browse to the original folder before verifying. The app starts maximized.

## Investigate an event

Click a severity total or use the severity menu to filter the table. Filter by change type or search by filename, time, source or reason. The severity totals and ring reflect search and change type across all priorities. Click the ring to clear the severity selection. Home clears all filters. The timeline covers the last 60 UTC minutes of session events and the total includes the entire session, independent of filters. The table shows the latest 1,000 matching events. Double-click a row for full hashes. Stop monitoring to export the complete session, including filtered-out events.

| Priority | What triggers it |
| --- | --- |
| High | Added or modified .locked or .encrypted file, or a deletion or selected executable/script change in a batch of at least 10 changes |
| Medium | Remaining deletions, executable/script changes and other events in a batch of at least 10 |
| Low | Other additions and edits |

Priority is a review heuristic. A file extension alone cannot identify malware. V3 events without a severity appear as Unrated in exported reports.

## 60-second demo

1. Create a baseline for the included demo folder. Save it outside demo.
2. Start monitoring with that baseline. Add a regular text file and wait for Low.
3. Create an empty file called sample.locked. Confirm the High count rises. This is a harmless filename demonstration.
4. Delete sample.locked and wait for Medium. Filter by its name to see both events. Delete the text file too. Baseline differences return to zero while session events remain.
5. Stop, export HTML and open Search history. Keep reports private because they include local paths.

## Rebuild the portable app

Run Install-Qt.cmd first. Use a clean source extraction with 64-bit CPython 3.15 including Tcl/Tk, and MinGW-w64 gcc on PATH. Run python build.py. The build copies runtime components and compiles launcher.c. It then runs FileGuard.exe --self-test using temporary data. The test checks isolation from the installed Python, dashboard controls, file verification, severity filtering, search and report export. Build output is in dist/FileGuard. Run python -m unittest -v separately for the backend suite.

## Project map

| Module | Responsibility |
| --- | --- |
| fileguard.py | Recursive scan, baseline creation, comparison and CLI |
| monitor.py | Windows notifications, severity rules, session logging and HTML |
| integrity.py | Windows key protection and record authentication |
| dashboard.py and history.py | Live investigation and search across saved sessions |
| test_fileguard.py and smoke.py | Backend and packaged dashboard tests |

## PowerShell
    python fileguard.py create demo demo.json
    python fileguard.py verify demo demo.json
    python -m unittest -v

Verification returns 0 for unchanged, 1 for changes and 2 for input or scan errors. Each change prints a JSON array with status, relative path, previous hash and current hash. The session log and HTML export contain full hashes. Comparisons use all 64.

## Scope
Start from a trusted folder. Keep the original baseline somewhere protected such as read-only external storage. Protect your Windows account and keep independent backups. The baseline contains paths and hashes, so keep it private.

This checks regular file contents. It skips links and Windows reparse points, ignores permissions and empty directories, and reports renames as deletion plus addition. Scan quiet folders because the scan is not an atomic snapshot. Investigate unexpected results before creating another baseline.

## Live demo
Select Start monitoring and open your baseline. Use a writable directory outside the watched tree for the baseline and session logs. In the demo folder, create an empty file named example.ps1. Wait for Added, then delete it. Baseline differences should return to their previous value while Total session events retains both entries. Stop and choose Export HTML with a new filename. Keep the app running while monitoring. No background service is installed.

## How to explain the design
- fileguard.py streams file contents into SHA-256. A baseline maps each relative path to a digest. Comparing the union of paths detects additions and deletions. Two different digests at the same path mean modification.
- monitor.py subscribes to Windows directory changes before the initial scan. A signal triggers another recursive scan after a short delay to group writes. A periodic rescan runs after about 30 seconds of quiet. If signals are unavailable the app polls every three seconds. This favors simplicity over speed on large folders.
- The first comparison is against the selected baseline. Later events compare consecutive scans. The dashboard also compares the latest scan to the original in-memory baseline. Restoring content clears the difference while preserving the history.
- dashboard.py keeps scanning on a worker thread and passes results to Qt through a queue. The app writes UTC JSON Lines records beside the baseline. HTML export escapes filenames. Reports cover one session, including any initial differences.
- Ten or more changes in one comparison, selected executable or script extensions, and .locked or .encrypted suffixes trigger review flags. Legitimate software updates can trigger them too. A flag does not establish malware or identify who made a change.
- Windows balloon notifications use built-in Windows PowerShell and show counts only. While one helper is active (about six seconds), extra popups are suppressed. Windows notification settings may silence them. The dashboard and log still record observed changes.
- Store protected copies separately. Rapid changes reversed between scans may be missed. If reading a file fails, the live monitor records the error and retries. The app never automatically deletes or quarantines monitored files.

## V3-compatible trust model and history
Create a new baseline only after reviewing your files. V1/V2 baselines and logs have no authentication data and cannot be verified in V6. Keep older files separately. V6 will not upgrade or overwrite them.

When creating the first baseline, FileGuard generates a random 32-byte secret. Windows DPAPI protects it under the current user at %LOCALAPPDATA%\CipherVale\FileGuard\v3.key. Keep that file and the original Windows profile. Losing them could make existing baselines and logs unverifiable. The ZIP contains no key.

Each baseline carries an HMAC-SHA-256 over canonical JSON. Each session starts with an authenticated header. Every following record uses the previous tag as part of its authenticated input. Verification requires an authenticated closing record. Content edits, reordering and truncation fail verification. JSON whitespace and field order do not affect authentication. Logs and baselines are readable plaintext.

After stopping monitoring, click Search history and select the directory containing FileGuard-*.jsonl. Search by event, filename, folder or UTC date. Multiple terms must all match. Select a row to export its entire session. Excluded sessions lists up to 20 failures including unfinished sessions. Reopen history to refresh. Export verifies again. HTML files themselves have no authentication.

Demo tamper detection by copying a closed log as FileGuard-test.jsonl and editing an event path in the copy. Reopen history. The copy should appear under Excluded sessions while the original remains searchable.

This detects unauthorized record edits under the assumption that the key remains trusted. It cannot detect deletion of an entire session, replacement with an older authentic file or actions by software with access to the same account and key. It does not provide independent proof of authorship. Keep backups outside the monitored computer.

## Runtime components

This local build uses dynamically linked Qt for Python (PySide6 Essentials and Shiboken6 6.12.1) and Qt Core, Gui and Widgets. Distribution metadata is beside the app. See https://code.qt.io/cgit/pyside/pyside-setup.git/ and https://code.qt.io/cgit/qt/qtbase.git/ for upstream sources.

## Author

Muhammad Shazil · [Shazoil](https://github.com/Shazoil)
