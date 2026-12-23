# ROADMAP.md

The milestones and tasks of Chrono FTP. Status: done, next, open, postponed.

## Milestone 0: project start

1. Repository, documents, rules, layers and first tests: done (0.0.1).

## Milestone 1: browse with colours

1. Main window with the fixed left and right side: done (0.0.3).
2. Copy the Breeze icons of D-028, with their licence file: done (0.0.4).
3. Connection list with colours, connection dialogs: done (0.0.5).
4. Common connection layer, SSH connection, capability detection: done (0.0.5).
5. Tabs in the connection's colour, each with its own local and remote folder: done (0.0.5).
6. FTP connection: done (0.0.5).

Result: connect to and browse a real machine, with the colours working.

## Milestone 2: everyday copying

1. Speed test of `rsync` over SSH with a large file, against FTP: closed by the owner. On this computer `rsync` and SFTP were measured.
2. Transfer queue with progress and throttling: done (0.0.5).
3. Remote rename, move, copy and delete: done (0.0.5).

Result: replaces the reference program for everyday copying.

## Milestone 3: the rest of the scope

1. Recursive owner, group and permissions, measured on a throwaway folder with a few thousand files: done (0.0.5); 5,000 files took under a tenth of a second on this computer.
2. Search on the remote: done (0.0.5).
3. Terminal launch: done (0.0.5).
4. One-time import of a session list: done (0.0.5), checked by the owner with a real export.
5. The folder `packaging/` for the first installer: done (0.0.48). The `.deb` and the `.rpm` are built and tried in bare containers; since 0.0.66 the `.deb`, the `.rpm` and the Windows setup are on the GitHub releases.
6. Compare local and remote files: done (0.0.6), as Synchronize.

## Milestone 4: daily use

1. Test of the real window against a real test account: done (0.0.6).
2. Drag and drop between the sides and from a file manager: done (0.0.6).
3. Sorting, keys, right-click menus, remembered sizes: done (0.0.6).
4. Buttons per side, path line, count line, rights, link target, filter, status bar: done (0.0.6).
5. Edit of a server file in the person's own program: done (0.0.6).
6. Rename, delete and new folder on this computer: done (0.0.6).
7. Leftovers of a dropped transfer tidied; links in a target tree kept; names that are not valid UTF-8: done (0.0.6).
8. The connection colour in the terminal: done (0.0.6).
9. The most height for the file lists: one top row, one button row per side, the queue under a separator, hidden when idle unless pinned: done (0.0.7).
10. One login window with user and password: done (0.0.8).
11. The colour of a connection is optional, off for a new one: done (0.0.9).

## Milestones 5 to 21: the full counterpart

One milestone per block of the private `FEATURES.md` (D-001, OR-13), in the order of [[D-054]]. The size of each block is an estimate (small, medium, large, huge), not a measurement.

5. FA, the main window split into modules: done in 0.0.11.
6. FB, transfer options: done in 0.0.12.
7. FC, the queue: done in 0.0.13.
8. FH, navigation, medium: done in 0.0.34. A clickable path, bookmarks, location profiles, the same folder on the other side, synchronized browsing, and remembered starting folders (D-055 to D-058).
9. FM, Properties and server actions, large: done in 0.0.37. Properties on both sides and for several files, a rights editor, owner and group lists, links, Duplicate and Copy To on the server, a new file, a new folder with rights, installing your key, changing the server password, the file manager, and the terminal in the folder shown (D-060 to D-063).
10. FP, program-wide, medium: done in 0.0.38. Preferences with pages and confirmations, a session log, a server information window with free space, cleaning up stored data, the About window (0.0.35, D-059) with its licence, and an update check on request (D-064 to D-068).
11. FQ, looks, small: done in 0.0.39. File colours by mask, thumbnails, and a customisable toolbar (D-069 to D-071). The look, dark, light or the desktop's: done in 0.0.49 (FQ-04, D-105).
12. FG, selection and keys, large: done in 0.0.40. Type-ahead, selection keys, a keyboard-driven two-pane mode, the full key set, size format, column menu, natural sort, path in the title, clipboard copies, and selection totals (D-072 to D-080).
13. FD, masks, large: done in 0.0.41. One filter engine for include and exclude by name, path, size and date; text mode with line-ending conversion; file name conversion; transfer presets; selecting by mask; a filter window with history (D-081 to D-087).
14. FE, hashes and sizes without a shell, small: done in 0.0.42. Checksums through the shell, SFTP's check-file or FTP's HASH, and Compare Contents with them; size and checksum tabs in Properties; folder sizes in the file list (Shift+Space).
15. FF, synchronize, huge: done in 0.0.43. Directions and modes, the criteria with the reported date precision, a checklist of every planned action before Start, moved files, deletes that are named and asked for, masks, Start through the queue, remembered choices, Mark Differences in both lists, and two folders on this computer (D-038 changed, D-091 to D-096).
16. FI, tabs and workspaces, medium: done in 0.0.45. A tab dragged to another place and that order kept, the middle mouse button, files dropped on a tab, the tab keys, Rename Tab, Duplicate Tab, Reconnect, Disconnect and Close Tab, a list of all tabs, the folder a tab names, workspaces, and copy and paste between tabs (D-098 to D-100).
17. FJ, the connection list, medium: done in 0.0.47. Folders in the list as part of a connection's name, dragging into a folder and out of one, the open folders kept, Open Every Connection in This Folder, a note per connection, the settings a new connection starts with, typing that jumps to a connection, reading this computer's own SSH settings with what it refuses and why, the host keys already trusted, Open an Address… and Copy the Address (D-101 to D-103).
18. FK, SSH options, large: done in 0.0.53. A connection carries its own SSH options: an SFTP server command such as sudo with the protocol version and the packet and queue sizes, the timeout, IPv4 or IPv6, compression and the address to go out from, a proxy (SOCKS4, SOCKS5, HTTP CONNECT or a command on this computer), a jump host with its own login and key, the SSH agent with forwarding, the server's own questions, a certificate, a password the server says has expired, the order of the algorithms with the rekey limits, and the host key window with all three fingerprints, a key trusted for one run and a key pinned to one connection. The import of this computer's own SSH settings takes them over and refuses far less (D-106).
19. FW, Windows, huge: started in 0.0.54; the whole suite passes there since 0.0.57. Chrono FTP runs on Linux and on Windows from one set of files (D-107). Done: one place that knows which computer this is and what it calls things (`src/chrono_ftp/core/platforms.py`), the folders for settings, state and other programs' data per computer, a file kept to its owner by what the computer can promise, a path from the person's own SSH settings in this computer's own form, the file manager and the terminal of this computer with a reason naming what is missing, a symbolic link asked of the computer once and greyed with its reason where it refuses, each side's path bar showing a path its own kind of computer's way, and the Windows setup (`packaging/build_windows.ps1`, `packaging/chrono-ftp.iss`, `build-release.bat`, the icon from the program's own SVG). Open: the rest of the suite on Windows, measured file by file — the transfer suites, the hashes, the bookmarks and the window files fail in groups, and `tests/test_transfers.py` hangs there, which ends the whole run because the twenty-second limit has no alarm to fire on Windows. 0.0.56 added the terminal on Windows (D-108), a time limit that stops one test instead of the run, and two real faults: asking whether a process runs by signalling it, which ends it on Windows, and flushing a file to the disk through a handle that may only read, which Windows refuses. About 190 tests still fail there, now grouped by cause: tests that give the local side a POSIX path, tests that need what only a POSIX computer has (the markers for which already exist), and the stand-in server answering as this computer rather than as the POSIX server it stands in for. One cause was found and gone in 0.0.55 — a test's own settings folders stood inside the folder the test hands the program to show, so the program's `config` folder appeared in the file list the test looked at — which also fixed the ten tests that were failing on Linux; the suite on Windows has not been measured again since, and that is the next step. Also open: what should open as a terminal on Windows, which is a feature of its own. 0.0.57: the whole suite passes on Windows in one go (2467 passed, 243 skipped with their reasons, 0 failed), three real faults of the program on Windows went (two spellings of one folder, two homes, a part note under another spelling), and the project reaches the Windows twin with the private `push-to-development.sh`. Open: an rsync installed on Windows would get that computer's paths, and the installer is still to be tried by the owner. 0.0.58: a server that answered and then ended the login is told as it is, over SSH and FTP (D-111). Still open: an rsync installed on Windows gets that computer's paths, and the installer is still to be tried by the owner.
20. FL, FTP and server details, medium: done in 1.0.72. Encryption None, Implicit TLS or Explicit TLS, with the person asked once when a server has no TLS; active or passive mode, the passive address and the ports of active mode; MLSD or LIST, LIST -a, ACCT, TLS reuse, versions and a client certificate; a keepalive per connection; reconnecting during a transfer and when idle (Settings > Connections); the server's time difference; UTF-8 for names; resolving and following links (D-118, D-119). In 1.0.73: keepalive Off still checks every 30 seconds, and MLSD listings resolve links.
21. FN, find and edit, large: done in 1.0.74 (D-120, D-121). A richer find window on every connection, robust edit watching, editors per file type. The built-in text editor (FN-04) was dropped by the owner (Q157).
22. FO, shell tools and keeping a folder up to date, large: done in 1.0.75 (D-122, D-123, D-124). A second shell session, a console window, a command line, custom commands, commands after login, and keeping a remote folder up to date.

## Language and the General settings (the owner's ask of 2026-11-29)

23. Language support: done in 0.0.60. Every text the person sees can come in another language through gettext files that PoEdit edits; the chosen language loads at the start, a missing or broken one gives US English, sentences with a number have their own forms, and the template is made from the code (D-112).
24. Settings, General: done in 0.0.61. Language, Theme, UI scaling and Row height at the top of the General page; the whole program scales together, 50 % to 200 %, on Linux and Windows; every list and tree has Compact, Normal or Roomy rows; the settings window's list keeps its width (D-113).
25. Windows and dialog boxes, button icons, Noto Sans and the language at once: done in 0.0.65. Windows remember their size and place, true dialog boxes are fixed and centred, every title bar has only a close button; on Linux the buttons carry the program's icons; text in Noto Sans grows exactly with every 5 % step; a language picked shows at once everywhere (D-114, D-115).
26. The language switch redone: done in 0.0.66. A change of language sets every text that came from `_()` again from `_()`; the text on screen is never read, data is never translated (D-115).
27. The About window and updates: done in 1.0.67. The About window of every Chrono program; Check for update and the automatic check find, download and install a newer version through the installer this copy came from (D-116, D-117).
28. Windows open where they were left: done in 1.0.68. A window keeps its place with Qt's own saved geometry, so it no longer opens higher by its title bar each time (D-114).
29. Restart after an update: done in 1.0.69. Restart starts the installed program (D-117).
30. A version to try Restart: done in 1.0.70.
31. The application icon: done in 1.0.71. `art/chrono-ftp.svg` is the application icon; every build makes the package's icon and the Windows icon from it.
32. A narrow window, the tabs and the icons in the lists: done in 1.0.76. The top toolbar gives way instead of holding the window wide, the active tab shows its whole name, and the icons of the lists and trees have the colour of the text (D-125, D-126).
33. The buttons beside the tabs: done in 1.0.77. New Tab and All Tabs lose their texts with the toolbar, All Tabs has a triangle, and the name of a tab never makes the window wider (D-125).
34. asyncssh 2.25: done in 1.0.79. Chrono FTP needs it from now on; old servers that know only the old form of RSA keep working (D-127).

## Overview

| Item | Description | Status |
|---|---|---|
| M0.1 | Repository, documents, rules, layers and first tests | done in 0.0.1 |
| M1.1 | Main window with the fixed left and right side | done in 0.0.3 |
| M1.2 | The Breeze icons, with their licence file | done in 0.0.4 |
| M1.3 | Connection list with colours, connection dialogs | done in 0.0.5 |
| M1.4 | Common connection layer, SSH connection, capability detection | done in 0.0.5 |
| M1.5 | Tabs in the connection's colour, each with its own local and remote folder | done in 0.0.5 |
| M1.6 | FTP connection | done in 0.0.5 |
| M2.1 | Speed test of `rsync` over SSH against FTP | closed by the owner |
| M2.2 | Transfer queue with progress and throttling | done in 0.0.5 |
| M2.3 | Remote rename, move, copy and delete | done in 0.0.5 |
| M3.1 | Recursive owner, group and permissions | done in 0.0.5 |
| M3.2 | Search on the remote | done in 0.0.5 |
| M3.3 | Terminal launch | done in 0.0.5 |
| M3.4 | One-time import of a session list | done in 0.0.5 |
| M3.5 | The installer packages (`packaging/`) | done in 0.0.48 |
| M3.6 | Compare local and remote files (Synchronize) | done in 0.0.6 |
| M4.1 | Test of the real window against a real test account | done in 0.0.6 |
| M4.2 | Drag and drop between the sides and from a file manager | done in 0.0.6 |
| M4.3 | Sorting, keys, right-click menus, remembered sizes | done in 0.0.6 |
| M4.4 | Buttons per side, path line, count line, rights, link target, filter, status bar | done in 0.0.6 |
| M4.5 | Edit of a server file in the person's own program | done in 0.0.6 |
| M4.6 | Rename, delete and new folder on this computer | done in 0.0.6 |
| M4.7 | Dropped transfers tidied, links kept, names that are not valid UTF-8 | done in 0.0.6 |
| M4.8 | The connection colour in the terminal | done in 0.0.6 |
| M4.9 | The most height for the file lists, the queue hidden when idle | done in 0.0.7 |
| M4.10 | One login window with user and password | done in 0.0.8 |
| M4.11 | The colour of a connection is optional | done in 0.0.9 |
| 5 | FA, the main window split into modules | done in 0.0.11 |
| 6 | FB, transfer options | done in 0.0.12 |
| 7 | FC, the queue | done in 0.0.13 |
| 8 | FH, navigation | done in 0.0.34 |
| 9 | FM, Properties and server actions | done in 0.0.37 |
| 10 | FP, program-wide: preferences, session log, server information, About, update check | done in 0.0.38 |
| 11 | FQ, looks: file colours, thumbnails, toolbar, dark and light | done in 0.0.39 and 0.0.49 |
| 12 | FG, selection and keys | done in 0.0.40 |
| 13 | FD, masks and filters | done in 0.0.41 |
| 14 | FE, hashes and sizes without a shell | done in 0.0.42 |
| 15 | FF, synchronize | done in 0.0.43 |
| 16 | FI, tabs and workspaces | done in 0.0.45 |
| 17 | FJ, the connection list | done in 0.0.47 |
| 18 | FK, SSH options | done in 0.0.53 |
| 19 | FW, Windows: one set of files for Linux and Windows | started in 0.0.54 |
| 20 | FL, FTP and server details: encryption, active or passive, keepalives, reconnect, time difference, encoding, links | done in 1.0.72, completed in 1.0.73 |
| 21 | FN, find and edit: richer find window, edit watching, editors per file type (FN-04, the built-in editor, dropped) | done (1.0.74) |
| 22 | FO, shell tools and keeping a folder up to date | done |
| 23 | Language support through gettext | done in 0.0.60 |
| 24 | Settings, General: language, theme, UI scaling, row height | done in 0.0.61 |
| 25 | Windows and dialog boxes, button icons, Noto Sans, the language at once | done in 0.0.65 |
| 26 | The language switch redone | done in 0.0.66 |
| 27 | The About window and updates | done in 1.0.67 |
| 28 | Windows open where they were left | done in 1.0.68 |
| 29 | Restart after an update | done in 1.0.69 |
| 30 | A version to try Restart | done in 1.0.70 |
| 31 | The application icon from `art/chrono-ftp.svg` | done in 1.0.71 |
| 32 | A narrow window, the tabs and the icons in the lists | done in 1.0.76 |
| 33 | The buttons beside the tabs | done in 1.0.77 |
| 34 | asyncssh 2.25, and old servers | done in 1.0.79 |
