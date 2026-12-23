# DEVLOG.md

Append-only log, one entry per completed task, newest last.

## 0.0.1 (2026-11-07): project start

The repository, the documents, the rules, the layers, the private push tools and the first tests. No program function yet.

## 0.0.2 (2026-11-07): the owner's answers

Actions that need a shell (D-027), the grey tab of a dropped connection, the tab bar above both sides, Breeze icons (D-028), and the license AGPL-3.0 only. Still open: the three questions in `STATUS.md`.

## 0.0.3 (2026-11-07): the main window

The window test plugin, `core/colours.py`, the main window with the tab bar above both sides, the local side with folder tree and file list, the grey right side. Comparing by size and date works on every connection; only `sha256sum` needs a shell (D-020, D-027).

## 0.0.4 (2026-11-07): Breeze icons, and OR-16 removed

The icons of D-028 with their licence file and `ui/icons.py`; no button uses them yet. OR-16 is gone: server work stays out of the window, pure window actions stay in it (D-022).

## 0.0.5 (2026-11-07): the first working version

Milestones 1, 2 and 3 in one go, on the owner's word to continue without stopping. Measured on this computer with a throwaway tree: chmod over 5,000 files in 0.04 s; rsync 276 MB/s; SFTP 121 MB/s before the switch to asyncssh's pipelined copy.

## 0.0.6 (2026-11-07): daily use

One shared file list on both sides, with buttons per side after the owner's picture of the goal, drag and drop, Edit, Synchronize, local actions, tidying of leftovers, and names that are not valid UTF-8. The real window ran against a real test account over the network: every step passed at about 100 MB/s. A real SSH server on this computer confirmed that a link deep in a target tree stays a link and that a name that is not valid UTF-8 can be listed, fetched and deleted.

## 0.0.7 (2026-11-07): height for the file lists

One top row and one button row per side; the queue under a separator, hidden when idle unless pinned, and open after a failure. In a window 800 pixels high the lists went from about 410 to 661 pixels with the queue hidden.

## 0.0.8 (2026-11-07): the login window

User and password in one window; a connection without a user asks before its first try; a typed user is kept once the server accepted it.

## 0.0.9 (2026-11-07): the colour is optional

A new connection has no colour; a tick in the Connections window switches it on. A live connection without a colour looks like the left side, with a neutral tab and the normal terminal colours; not connected stays plain grey.

## 0.0.10 (2026-11-07): FTP listings without OPTS MLST

The listing asked the server for a list of details first, which a real server refused with 500, and that was read as having no MLSD at all. A refusal of that request is now ignored: the listing goes on, and a server that has the option still sends rights and owner.

## 0.0.11 (2026-11-07): block FA, the main window in parts

`ui/mainwindow.py` went from 1,285 lines to about 270: every group of actions moved, unchanged, into a module of its own (D-041); a syntax-tree comparison confirmed that all 115 methods, functions, classes and numbers are the same. The unstable test of the sessions file had two causes: four tests ended when the file arrived, before its transfer had ended, so closing the window asked a question nobody answered; and a thread could still answer a deleted window. The tests now wait for the end of their transfers, and a closed window takes no more answers (D-042). Twenty runs of the sessions file in a row passed without a warning.

## 0.0.12 (2026-11-10): block FB, transfer options

The transfer window before every upload, download and drop, with Transfer settings for one transfer and the defaults in Settings (D-043); resume from part files with notes, kept and tidied by rule, with names of our own within 255 bytes (D-044); the overwrite question, whose answers hold only for the file as the person saw it, on both ways (D-045); dates, rights, only new and updated, count first and move, greyed where a server can't do them. rsync is preceded by a look-over wherever a file is asked about, runs in a process group of its own, and is never fed a file name as progress. Pipes, sockets, devices and links to folders are never sent, fetched or replaced as files, and are told, never left out in silence.

Twenty-one review rounds: the first twenty found real faults, among them a rename onto a link that let rsync replace the kept file, a fallback after rsync could not log in that replaced a file changed after the question, a last-moment save that the replace removed, part files lost or left without a note, a picked item gone from the server that made an empty folder here, and test children and server threads that outlived their tests. Each fault came with a test that fails on the code before it; surviving mutants of the review rounds are killed by tests, the few that remain are equivalent. Round 21 found nothing real; its two untrue texts (a link to a place that can't be opened, and a server that refuses to tell about a file) were fixed.

Still open: the known limits of the transfers in `STATUS.md`; `TransferQueue.close()` does not wait for its thread (block FC); the live test on the SFTP test account without a shell has not run for this version.

## 0.0.13 (2026-11-11): block FC, the queue

Queue control per item (D-046): pause and resume keeping what arrived, move up and down, run now, retry, stop and Stop All, delete, a speed limit per item that holds at once (rsync starts again with it), finished items that leave after a while, an error that goes on or pauses the queue, and `TransferQueue.close()` that waits for every thread and lets nothing reach the window afterwards. When the queue is done (D-047): stay, disconnect, close, suspend or shut down, once, after a countdown, held back by unsent edits. Several transfers at once (D-048): a scheduler thread and a thread per item, a login per FTP item, never two items on the same place, one question at a time with an answer for all carried over, the speed limit shared, and a server that takes no more logins making an item wait calmly; the fake SSH server of the tests now leaves no thread or descriptor behind. One large file in parts (D-049): up to four logins writing their own ranges into one part file, as one item, with the ranges noted for a resume.

Many review rounds over the three parts; every real fault came with a test that fails on the code before it, among them a job started twice while its previous run still ended, two items left waiting for good after logins refused at the same moment, a later item overtaking an earlier one on its place, an FTP login after a broken-off file that failed instead of waiting, and a split part that gave up after a few drops spread over a long file. Live tests passed on the real FTP test account (three transfers at once both ways, a download in parts) and on this computer's SSH server (a file in parts both ways).

Still open: the known limits of the transfers in `STATUS.md`; the live test on the SFTP test account without a shell has not run for this version.

## 0.0.14 (2026-11-10): the program icon

Chrono FTP has its own icon, made by the owner in the style of the Chrono programs: a blue square, a white folder with the letters FTP and the orange clock. The program ships it (`src/chrono_ftp/ui/resources/chrono-ftp.svg`, in the package data) and sets it for every window, the taskbar and Alt+Tab; the windows tell the desktop they belong to the start-menu entry `chrono-ftp`. A test checks that the icon draws its blue, white and orange.

Still open: the first installer must install the icon (`packaging/` does not exist yet).

## 0.0.15 (2026-11-10): the connections window keeps its size and place

The size and place of the connections window are kept in the window file with the main window's sizes, when the main window closes; a run that does not open it keeps the place it had. A saved place on a screen that is gone is brought back onto a screen by Qt. Two tests: after a restart, and after a run without the window.

## 0.0.16 (2026-11-10): a splitter in the connections window

The list of connections and the fields of the selected connection have a splitter between them; a wider window widens the fields. Its place is kept in the window file with the size and place of the window. A test: the splitter is where it was after a restart.

## 0.0.17 (2026-11-10): the connections window as the reference program

Import… and Export… (greyed until export exists, with a hover text) under the list; Connect, Duplicate and Delete in the right-click menu of a connection; New, Save and Connect under the fields. The row of five buttons under the fields is gone, so the fields side shrinks to about 300 pixels instead of 492. Duplicate saves a copy named "… (copy)" with its password, selected and ready to be renamed (D-050). Tests for Duplicate, the menu, the buttons under the list and the narrow fields.

## 0.0.18 (2026-11-10): the buttons of the connections window on one line

The fields side had its own top and bottom margin and the list side none, so its buttons stood higher than Import… and Export…. Both sides now start and end at the same height; a test checks that all five buttons stand on one line.

## 0.0.19 (2026-11-10): Import… and Export… side by side

Export… stands right next to Import… on the left under the list of the connections window, instead of at the right edge; a test checks it.

## 0.0.20 (2026-11-10): room between the splitter and the labels

0.0.18 meant to keep the left margin of the fields side, but read it before the layout was on its widget, where it is 0, so the labels touched the splitter. The margin is now the style's own; top and bottom stay 0, so the buttons stay on one line. A test checks the room.

## 0.0.21 (2026-11-10): an eye in the password fields

The password fields of the connections window and the login window have an eye (the Breeze icons view-visible and view-hidden) that shows or hides what was typed. It appears only while the field holds typed text; an emptied field, also when another connection is chosen, hides the password again. A stored password is never in the field, so it can never be shown. Tests in `tests/ui/test_ui_passwordeye.py`.

## 0.0.22 (2026-11-10): no hole in front of New Tab

An empty tab bar kept 123 pixels free for its scroll arrows, a hole in front of New Tab. The tab bar now shows only while it holds a tab; the row keeps the height of a tab, so nothing below it jumps. A test checks both.

## 0.0.23 (2026-11-10): bigger icons in the side bars

The icons of the navigation and action bars of both sides are 24 pixels instead of 18. The icons are now also drawn at 24 and 48 pixels, so they stay sharp. The general bar and the queue bar stay at 18. A test checks the size.

## 0.0.24 (2026-11-10): the tabs and New Tab on one line

The tab bar had a fixed height of two text lines and drew its tabs at its top, while New Tab stood centred in the row, so New Tab sat lower than the tabs. The tab bar now has its own height and stands centred in the row; the row keeps the height of two lines. A test checks that a tab and New Tab share one centre line.

## 0.0.25 (2026-11-10): one Chrono FTP, one tab per connection, and Save changes?

A second start of Chrono FTP brings the running one to the front through a local socket per user and ends; a socket left behind by a crash is removed (D-051). A connection that already has a tab is switched to instead of opened again. Connect in the connections window with unsaved changes, or a typed password, asks "Save changes to …?": Save saves and connects, Don't Save connects with the saved connection and shows it again, Cancel changes nothing. Tests for each.

## 0.0.26 (2026-11-10): Connect on an open connection uses its new settings

0.0.25 only switched to the tab of a connection that was already open, so new settings had no effect (the owner's correction). Now changed settings log in again in that tab, after asking about its running transfers; the same settings only switch, and reconnect a dropped connection (D-051, its older wording kept). Four tests.

## 0.0.27 (2026-11-10): Edit in the right-click menu of a tab

A right-click on a tab shows a menu with Edit, which opens the connections window with that tab's connection selected; Save and Connect there log in again with the new settings (0.0.26). Edit is greyed with a hover text when the connection is no longer in the list; beside the tabs there is no menu. Two tests.

## 0.0.28 (2026-11-10): a proper menu on a tab

The right-click menu of a tab was as narrow as its one short entry. It now has the width of a normal menu (22 average characters), its entry has the Breeze icon document-properties, and it says "Edit settings…".

## 0.0.29 (2026-11-10): menus that leave the keyboard free, and a proper look

On X11 an open menu held the whole keyboard, so the owner's screenshot shortcut did nothing. Every right-click menu (file lists, queue, tabs, connections window) now opens through `open_menu` in `src/chrono_ftp/ui/menus.py`, which lets go of the keyboard once the menu is open and keeps the mouse; tried first on the tab menu, where the screenshot of the open menu worked (D-052). Menus have Chrono Mail's look: a border, padding and roomy items. Four tests.

## 0.0.30 (2026-11-10): the connection colour is back, and a visible menu border

Since 0.0.29 the right side stayed grey on a live connection, with the text in the colour's readable shade: the menu style sheet was set on the whole program, and with it the file list kept its first background. `open_menu` in `src/chrono_ftp/ui/menus.py` now gives the style to each menu; `theme.apply` sets none. The menu border was the bevel colour, almost the colour of the window; it is now `MENU_BORDER` (#4a5157) in `src/chrono_ftp/core/colours.py` (D-052). Two tests, both failing on 0.0.29. Review round 2 fixed: settings files written escaped, so a folder name that is not valid UTF-8 is kept, and no .tmp left on a failed write; the path field keeps the real path, never the no-access note, survives a refresh while typing, and gives the focus back to the list; folders typed in the bookmarks window are read as in the path field; a partly damaged bookmarks file is set aside once; a deleted connection forgets its own bookmarks; Reconnect uses the connection as saved now; a move up because a folder went away is no step; bookmark keys never take a standard key binding or a Ctrl key lists use. Still open: the window sizes that come back at their defaults after a restart.

## 0.0.31 (2026-11-10): the connections window starts on the last connection

The connections window started on the top item of its list. The connection that goes live is now written at once to `last_connection` in `settings.json`, and at start the window selects it, scrolls it into view and shows its fields; a deleted or renamed one leaves the window as before, and the settings window keeps the value (D-053). Four tests, all failing on 0.0.30. Still open: the window sizes that come back at their defaults after a restart.

## 0.0.32 (2026-11-10): Enter connects

In the connections window Enter did not connect, and a focused button such as Import… took Enter itself. Connect is now the default button and no other button takes Enter, so Enter in the list, in a field or on a focused button connects the selected connection (D-050). Four tests, all failing on 0.0.31. Still open: the window sizes that come back at their defaults after a restart.

## 0.0.33 (2026-11-10): a dark right side while not connected

Without a connection the right side was light grey (#8a8f94) with dark text. It is now plain dark grey, the darker row colour of the left side (#151c1c), without alternating rows, with light text and the usual selection; the tab of a dropped connection keeps its light grey as `NOT_CONNECTED_TAB` (D-007). One test changed, failing on 0.0.32; the tab tests follow the new name. Still open: the window sizes that come back at their defaults after a restart.

## 0.0.34 (2026-11-12): block FH, navigation

The plain path field of each side became a clickable path (`ui/pathbar.py`): folder parts, a field to type in on a click on the empty part or Ctrl+L, the focused side highlighted, user@host as hover text on the right, shortened from the left (D-055). Bookmarks and location profiles in `bookmarks.json` (`config/bookmarks.py`): Ctrl+B, the Open folder window of Ctrl+O (`ui/openfolder.py`), a Bookmarks button per side, Location Profiles on the top bar, and one window to organize them with an optional key per bookmark (`ui/bookmarksdialog.py`); a damaged file is set aside, an unreadable one never overwritten (D-056). Ctrl+. and synchronized browsing per tab (`engine/browsing.py`, `ui/windownavigation.py`), which makes a missing folder after a question and turns itself off with its reason (D-057). A local starting folder and "Remember the last folders" per connection; a starting folder that is gone says so calmly (D-058). New tests: `tests/test_config_bookmarks.py`, `tests/ui/test_ui_navigation.py`, opt-in `tests/ui/test_ui_live_navigation.py` (run on this computer's SSH server), and new cases in `tests/test_config_connections.py`; the test of a gone starting folder answers its message now. Review round 1 fixed: a typed path (Ctrl+L) read from the folder shown on both sides as Ctrl+O reads it, and told when it leads nowhere; a connection saved with its tab open reaches that tab; bookmark keys need Ctrl, Alt or a free F-key; a step whose parent folder is missing turns synchronized browsing off at once, a refused folder gives the server's reason; a remote typed path is kept only once it opened; an ended connection turns synchronized browsing off; a click on a path part gives that side the focus; an & in a name stays in menus; another window taking the focus keeps the typing; a step the person moved on from is forgotten; and the test of two tabs on one login opens two differently named connections. Review round 3 fixed: a relative local starting folder is read from the home folder; a dropped tab's path can't be typed in or clicked; a set-aside copy is private and made once for the same damage; Ctrl+L while typing keeps what is typed. Still open: the window sizes that come back at their defaults after a restart.

## 0.0.35 (2026-11-12): the About window

F1 opens "About Chrono FTP" (`ui/aboutdialog.py`): the icon, the version, what the program is and the license, with Close; Enter and Escape close it (D-059). The version comes from `pyproject.toml` through `core/appinfo.py`, because the record of a source install still said 0.0.5. F1 is a program key, so a bookmark can't take it. Tests: `tests/ui/test_ui_about.py`.

## 0.0.36 (2026-11-12): the version in the title bar

The main window's title is "Chrono FTP" and the version (D-059). The question about a missing local folder took the main window's title, so it is now given the program's name. Test: `tests/ui/test_ui_about.py::test_the_title_bar_shows_the_version`.

## 0.0.37 (2026-11-12): block FM, Properties and server actions

Properties (F9) works on both sides and on several files (`ui/propertiesdialog.py`, `engine/properties.py`), with the rights editor of `ui/rightseditor.py` and `engine/rights.py`: boxes with "leave as it is" where the files differ, an octal field and Copy. On the server a change is one `chown` and one `chmod` of exactly the boxes set (`u+rw,u-x,…`, never `=`), with `-R` and `X` for folders that read, shown and confirmed first; without a shell the protocol sets each file's own rights; owner and group come from `getent` or the listing, and a typed name is checked. On this computer it runs on a thread of its own and never follows a link (D-060). The New Folder window can set rights. Link… (Alt+F6) makes and re-targets links on both sides; Duplicate… and Copy To… (Shift+F5) copy on the server with `cp`, SFTP copy-data or FTP SITE CPFR and CPTO, detected, and are greyed with their reason elsewhere; the copy is no longer a shell-only action (D-061, D-027 changed). Install My Public Key and Change Password in the menu of a tab (`engine/keyinstall.py`, `connections/passwordchange.py`, `SshConnection.change_password`); no password is ever shown or logged, and the stored one is replaced (D-062). New File (Shift+F4), Open in File Manager (Ctrl+Alt+E), and the terminal in the folder shown, which stays open where that folder can't be entered (D-063). The window part is `ui/windowproperties.py`; `ui/changedialog.py` is gone. New tests: `tests/test_server_actions.py`, `tests/ui/test_ui_properties.py`, opt-in `tests/test_live_serveractions.py` (run on this computer's SSH server); `tests/fakeservers.py` gained an SSH server whose commands the test answers (a passwd stand-in) and an FTP server with SITE CPFR and CPTO. The session, file list and queue tests follow the new names. Still open: the window sizes that come back at their defaults after a restart. Review round 1 fixed: rights for everything inside go through `find`, files first and folders deepest first, never `X`, which gave Run to files; this computer gives the same result and lists a tree whole before it changes it, reporting what it can't read; a key comment beyond ASCII is kept; a link led elsewhere is replaced in one step or put back, never lost; a server copy that fails halfway is removed; owner and group names of directories are accepted. Review round 2 fixed: a link that leads nowhere is a taken name for every copy and link, so cp's clean-up can't remove it; the temporary names of a link led elsewhere are random, and only what the call made is removed; Copy To goes on after a refusal, says what was and was not copied, and reads ~ and relative folders as the path bar; a refusal about authorized_keys is shown, never taken for a missing file; passwd that never says it is done, or a talk that breaks off, gives a calm, true message instead of "no shell". Review round 3 fixed: every action of block FM whose connection was lost while its window was open says nothing was changed; a temporary file this computer can't make (New File, key install) and a file manager that can't start are told calmly; a line lost after both new passwords says the server may have taken the new one; OK waits while the octal field holds no complete number; F9 says it reads the names and a second F9 waits; a half copy with closed folders gets its owner's rights back before it is removed, and one that stays is said. Review round 4 fixed: only the touched boxes change, also for everything inside (D-060 changed); rights without a shell go on after a refusal and say what kept its rights; the server's names get 10 seconds and then the listing's names with a note; a password that is a common word no longer garbles the server's answer; Enter in a name or the octal field moves on; texts that need widgets are made on the window's thread, and this computer's users and groups are read off it; a link change that can't tidy up says what remains. Review round 5 fixed: a date out of range shows as unknown in Properties; the name lists only suggest, any name of valid form goes; a name that is not valid UTF-8 is kept unchanged and a garbled one is never sent; without a shell and with unknown rights the window asks for a whole rights value before OK; passwd gets 60 seconds per answer. Review round 6 fixed: "Give folders Run" is off at first and gives Run only for the Read boxes switched on, and "inside" alone changes nothing; for root the current password is not asked.

## 0.0.38 (2026-11-12): block FP, program-wide

Settings got pages on the left (`ui/settingsdialog.py`): General, Panels, Transfers, Queue, Confirmations, Log, with the new choices in `config/settings.py`: three confirmations, the double-click on a file, the automatic refresh of the right side, the sort order and columns per tab, and the log's level, size and kept logs; an older file still loads (D-064). The session log (`connections/sessionlog.py`, `core/logrules.py`, hooks in `ssh.py` and `ftp.py`, `ui/logwindow.py`) writes per connection to the state folder in three levels and never a password, key or FTP's PASS line (D-065). Server Information (`engine/serverinfo.py`, `server_info` and `free_space` of the connections, `ui/serverinfodialog.py`) with free space through statvfs@openssh.com, `df` or AVBL (D-066). Clean Up Stored Data (`engine/cleanup.py`, `ui/cleanupdialog.py`), also the terminal's colour schemes (D-067). The About window shows the licence and checks GitHub on request (`engine/updatecheck.py`, `core/appinfo.py`, D-068). The window part is `ui/windowprogram.py`. New tests: `tests/test_program.py`, `tests/ui/test_ui_program.py`, opt-in `tests/test_live_serverinfo.py` (run on this computer's SSH server); `tests/conftest.py` gives every test a state folder of its own and watches the real one. Review round 1 fixed: a private key over several lines of output is cleaned whole; with the log off nothing is computed; the login never fails on the log; a zero block size gives unknown space; passwords are removed before the connection list, which stays when the store can't be reached; the automatic refresh redraws only on a change and says a failure once; closed log windows are freed; Server Information starts afresh on each open; a double-click download on a dropped tab says why. Review round 2 found nothing real. A later review fixed: the automatic refresh writes one summary line to the log, its listing only at Debug; it waits while a drag runs from or onto either side; the Log window takes new lines in batches. Still open: the window sizes that come back at their defaults after a restart.

## 0.0.39 (2026-11-13): block FQ, looks

File colours by mask (`core/masks.py`, `core/filecolours.py`, `ui/colourrules.py`, the Colours page of Settings): the first rule that fits colours a row's text and background on both sides, the selection drawn over it; on the right only while the connection is live, the connection's colour staying the rest (D-069). Thumbnails (`engine/thumbnails.py`, `ui/thumbnails.py`, `read_file` of the SSH and FTP connections, `Worker.idle` and `others_waiting`): a Thumbnails button per side and per tab, the file list with tall rows, the files in view fetched into memory one at a time, giving way to browsing, transfers and every request of the person; limit and mask on the Panels page (D-070). Toolbars (`ui/toolbars.py`): one right-click menu on every toolbar and the top row, to hide toolbars, choose small, medium or large icons, text under a chosen button and the standard layout, kept in `settings.json` at once (D-071). The window part is `ui/windowlooks.py`. New tests: `tests/test_looks.py`, `tests/ui/test_ui_looks.py`, opt-in `tests/ui/test_ui_live_looks.py` (run on this computer's SSH server); the settings page test follows the new Colours page. Still open: the window sizes that come back at their defaults after a restart.

## 0.0.40 (2026-11-13): block FG, selection and keys

Type-ahead in the file list (`ui/filelist.py`, `engine/listing.py`): the first name from the cursor on that starts with what was typed, Tab and Shift+Tab to the next and previous, Backspace, Escape or a 1.5-second pause, a beep where nothing fits, the typed text in the side's status line (D-072). Selection keys and a Select submenu: Ctrl+A, Ctrl+I, Ctrl+Shift+A, Select the Same Extension, Restore the Previous Selection, Insert; the two-pane selection mode (`selectionCommand`, `acting_entries`, Space, a drag of the focused file); This File Only for upload or download, Edit, Delete and Properties (D-073). The key set (`ui/windowselection.py`): F6 as a move to the other side, Shift+F6 on the server, Ctrl+F3 to Ctrl+F9, Alt+Left and Alt+Right, Ctrl+R, Ctrl+Shift+C, Ctrl+Alt+H, Find Files on Alt+F7 or Ctrl+F by the key set; all in PROGRAM_KEYS (D-074). Size formats, natural sort with folders first by name, sorting by extension, the column header menu (D-075). The status line of each side with selection totals and clickable hidden and filtered counts (`SideStatus`, D-076). The drop-down of Back and Forward with several steps at once, and of the path field (D-077). Clipboard copies and the path in the title bar (D-078). The right-button drag with Copy Here, Move Here and Cancel, the right-click menu waiting for the button to come up; left-button drag and drop unchanged (D-079). Pause Automatic Refresh and Clear Cached Listings in the menu of a tab (D-080). The transfer window can start with Move ticked, and a move without that window always asks first. New tests: `tests/test_listing.py`, `tests/ui/test_ui_selection.py`; the count line, a free bookmark F-key and the tab menu tests follow the changes. Still open: a real right-button drag on the desktop tried by hand; the window sizes that come back at their defaults after a restart.

## 0.0.41 (2026-11-13): block FD, masks

One mask engine (`core/masks.py`): include and exclude around a `|`, folder patterns, patterns with a path, size and date conditions with absolute and relative dates, calm faults with their place; the file colours and thumbnails keep their meaning (D-081). Masks in transfers (`transfers/conversion.py`, `transfers/filebyfile.py`, `transfers/queue.py`): a file mask, skip hidden files and skip empty folders, neither counted nor sent and told; rsync gets the exact list of what passes after a look-over (D-087). Text mode: binary, text or automatic, the line endings converted on this computer into a file of our own, the size checked against the converted copy, never continued, split or appended, file by file beside rsync (D-082). Name conversion: case and characters other systems can't hold, renamed items file by file beside rsync (D-083). Presets (`core/presets.py`, `ui/presetseditor.py`, the Presets page, the transfer window) with rules on host, user and folders (D-084). Select and unselect by mask on Num+ and Num− (D-085); the filter window with history and Clear, its mark next to the path, per tab for both sides (`ui/maskfield.py`, `ui/maskdialog.py`, `ui/pathbar.py`, D-086). Edit's saves and Compare's rows go exactly as they are (`plain`). New tests: `tests/test_masks.py`, `tests/test_transfer_masks.py`, `tests/ui/test_ui_masks.py`, opt-in `tests/test_live_masks.py` (run on this computer's SSH server); the settings page and Select submenu tests follow the new Presets page and items. Still open: the known limits in `STATUS.md`; a real Num+ on a keypad tried by hand. Review round 1: a retry or resume compares a converted text with the size it really has at the target; `~` in a preset folder rule is the home folder of its side, and a rule ending in `/*` fits that folder itself; the number pad's + and − never start finding a name and say why where greyed; Select by Mask with only a part after the `|` chooses every file but that; a fault in the greyed text mask no longer holds OK back. Review round 2: two items of one transfer whose names become one never write over each other (the later is left out, its source kept, also on a move and beside rsync); the converted copy of an upload is 0600 in a 0700 folder; mask fields never complete from the history. A fault since 0.0.12 found while making a test steady: after a broken-off FTP upload the program kept the part, and said "what arrived is kept", while the server had not yet taken in any of it; a part is now kept and told only where the server holds something of it (`FileWay._part_holds_bytes`), and the test of a source that can't be read here allows the other true outcome. Review round 3: the items the person picked always go, the mask deciding only inside a picked folder (D-081, D-087); with Folders too what a mask leaves out leaves folders out too (D-085); the converted copy of a fetched text is noted as ours and a leftover one is tidied the next time (D-082).

## 0.0.42 (2026-11-13): block FE, hashes and sizes without a shell

One checksum function (`engine/checksums.py`) takes the best way a connection offers, detected: the shell's `md5sum` to `sha512sum` in one command line for many files, each file read through standard input so no name comes back; SFTP's check-file where the hello names it (`ssh.py` keeps the hello's extension names, which asyncssh drops); FTP's HASH with OPTS HASH, or XSHA256 and the like (`ftp.py`); every answer checked, another algorithm refused; files on this computer read in pieces (D-088). Compare Contents in the Synchronize window runs the checksum step through it, so it works without a shell where the server computes checksums; same content leaves a row out, other content goes to the later side (D-027 changed for this step, D-088). Properties has a Size tab (`engine/sizes.py`: one `find -printf` with `awk` on the server for all folders where the shell has them, else the listings; links never followed; "at least" where something can't be read) and a Checksum tab (the algorithm last chosen, the files inside folders, Copy as the `*sum` tools write) on both sides (D-089). Shift+Space, or Calculate Folder Sizes in the menu of a list, counts the selected folders into the Size column on a thread of its own per side, stoppable from the status bar; Shift+Space never types or marks (`ui/windowsizes.py`, `ui/filelist.py`, D-090). A long command on the server ends when stopped (`run_stoppable`). Server Information names the checksums a server computes. New tests: `tests/test_hashes.py`, `tests/ui/test_ui_hashes.py`, opt-in `tests/test_live_hashes.py` (run on this computer's SSH server); `tests/fakeservers.py` gained an SFTP server with check-file and an FTP server with HASH and the older commands.

Review round 1 fixed: checksums through the protocol run on an SFTP channel of their own over the same login (`ssh.SftpChannel`) or an FTP login of their own, so the tab never waits, and a stop ends them at once (the FTP control connection is shut down, the next request logs in again); where the FTP server takes no further login the window says calmly that the tab waits; each calculation of Properties and Compare runs on a thread of its own and stops when the main window closes; a count belongs to its tab and folder and stops silently when that tab closes or another shows; while a name is typed Shift+Space types a space; a file the server may not read says so calmly, without the shell's words; answers are split on line ends only (D-088 to D-090 changed).

Review round 2 fixed: a stop ends the whole process group of a command on the server (its shell tells its number first), proven live on this computer; a stopped Compare Contents says so; a checksum channel closed after its connection leaves no coroutine behind; a name with a space is sent quoted after HASH, as the reference program does. Review round 3 fixed: the group is ended only where the command's shell printed itself as its leader, a plain number above 1, in the `kill -TERM -N` form dash, bash and busybox take.

Still open: a check-file or HASH the server started runs on there until the server notices its channel or login closed; D-020 still says the checksum step needs a shell; a real Shift+Space on the desktop tried by hand.

## 0.0.43 (2026-11-13): block FF, synchronize

The Synchronize window became the full synchronize of the reference program. It has a direction (to the server, to this computer, both ways) and a mode: Synchronize copies what is new or newer, Mirror makes the target an exact copy, Timestamps only gives files of the same size the source's date and is greyed with its reason where the server can't set one (D-091). Two files are compared by date (with size), by size, by checksum (the function of block FE, greyed with its reason elsewhere) or by name only, with a choice for upper and lower case; dates are compared at the step the listing reports them in, found from every date the scan saw on the other side, in place of the fixed two-second margin (D-092). A scan can be limited to existing files, to no subfolders and to the selected files, and the mask engine of block FD decides what it looks at, with "Skip empty folders" (D-093).

Below the choices is a checklist of every planned action: a tick, the action, and the size and date of both sides; it sorts by any column, Select ticks everything, nothing or one action, and the line under it says the count and total size per action of what is ticked. Reverse turns the selected rows around, and a delete turns into the copy that keeps the file. A folder that is on one side only has its size counted in the background with the counting of block FE. A file only on the target plus a file of exactly the same size only on the source becomes one row "Move on the server", ticked only where the dates or the checksums match too (D-096). D-038 changed: Synchronize may now delete. A delete row is always shown, "Delete on the other side" decides only whether it starts ticked and is greyed with its reason where it can have no meaning, and Apply names how many items will be deleted, says it can't be undone and asks first (D-094).

Apply goes through the queue: the copies are transfers as any other, and the deletes, the moves on one side and the dates to set are queue items of their own, one per kind and per side, which can be paused, stopped and watched like a transfer; one step that is refused never stops the rest, and the item ends by saying how much was done (`transfers/sidework.py`, D-095). Every choice is kept for next time, and the direction starts from the side that has the keyboard focus; the progress bar of a scan uses the file count of the last scan of the same folder pair. The menu of each list gained Mark Differences, which marks the files of the folder shown that differ from, or are missing on, the other side and copies nothing; the left list's menu also gained "Synchronize with another folder on this computer…", which opens the same window for two local folders and never touches the right side (OR-1).

New modules: `core/synchronizing.py`, `engine/synchronize.py`, `transfers/sidework.py`, `ui/synchronizeoptions.py`, `ui/windowsynchronize.py`; `ui/comparedialog.py` became the checklist window and `ui/windowserver.py` gave Synchronize up. New tests: `tests/test_synchronize.py`, `tests/ui/test_ui_synchronize.py`, opt-in `tests/test_live_synchronize.py`.

Review round 1 fixed: a copy between two folders on this computer replaces the file that is there, as a copy to a server does (the existence check was meant for a move only, so every copy over a changed file failed with a message about a move); the question before a delete names the files and the folders apart, says that a folder is deleted with everything in it, names the files inside where the background count knew them and says plainly where it did not, and names the mask too, so it never says less than it does (`engine/synchronize.delete_warning`, D-094); Reverse of a delete row copies from the side the file is still on, not the side it would be deleted from, so its copy has a source (the earlier test asserted the wrong side); Reverse has no meaning for a move row, so it is greyed with that reason (D-096); a scan can be stopped from the same button that starts it, leaves the rows as they were, leaves nothing running and says so calmly (D-093).

Review round 2 fixed: "Synchronize with another folder on this computer" refuses two folders where one lies inside the other, in either direction and after links are resolved, when they are chosen, so a copy can never write a folder into itself and a mirror can never delete the second folder (`engine/synchronize.why_not_these_two`); the checklist's count per action reads a move's size from the side its file is actually on, so "Move on the server" no longer shows 0 bytes; a background folder count started from the Synchronize window ends when that window closes, not only when the main window does, so no count goes on working on a server where nobody can see or stop it.

Still open: Apply for two folders on this computer runs on a thread of its own instead of the queue, as a queue item needs a connection; `engine/compare.py` is still there for the checksum step of block FE but no longer used by the window; the opt-in live tests of block FF have not been run.

## 0.0.44 (2026-11-13): block FF after the owner's review

The owner read the Synchronize window instead of the changelist, and it failed. "Apply" meant nothing to him; a sync of two folders on this computer could not be aborted at all, because the only thing that could set its stop was the main window closing, and the window was taken away the moment the work started.

One button now does it: it reads **Start**, and while the work runs the same button reads **Abort** (D-097). A sync of two folders on this computer keeps its window on screen while it runs, with a bar and "Doing 3 of 12: <name>"; Abort and closing the window both end it after the file it is busy with, and the window then says what was done and what was not, in words. On a server Start hands the work to the queue, opens the queue panel and says in the status bar how many things went there and that they can be watched, paused and stopped there, so the screen shows where the work went. Every long-running thing in the window has a button on screen that stops it and names what it would stop: the compare button reads Compare Again, Stop Comparing while the scan runs, and Stop Counting Folders while the sizes of one-sided folders are being worked out; Compare Contents reads Stop Comparing Contents while it runs. Each says calmly afterwards what was and was not done, and nothing is left running behind a closed window.

Then every word of the window was read as a person would read it. Columns: "Action" became "What will happen", "Size here"/"Date here" became "Size on this computer"/"Date on this computer", "Size there"/"Date there" name the server or the other folder, "Difference" became "Why". A row that is only shown and never acted on says "Nothing" instead of standing empty. Buttons: "Reverse" became "Act on the Other Side" (which is what it does, for a copy and for a delete alike), "Select" became "Tick Rows", and every button has a hover text in plain words. Choices: the groups became "Which way", "What it does", "When two files count as the same", "What it looks at", "Which files"; each mode and each criterion is now a sentence with a hover text ("They hold the same bytes (both files are read through)"); "Existing files only" became "Only files that are already on both sides", "No subfolders" became "Don't look inside subfolders", "The selected files only" became "Only what is selected on this computer", "Skip empty folders" became "Leave out empty folders". In a window about two folders on this computer the direction said "To the server"; it now says "To the other folder" (OR-1). The line under the list says "12 things to do. Nothing happens until you press Start.", and Start is greyed with its reason while nothing is ticked.

New tests in `tests/ui/test_ui_synchronize.py`: the Start/Abort button with the window on screen, closing the window aborts, Start on a server opens the queue and says so, Start greyed with its reason, the folder counting stopped from its own button, and every word of the window. Each was proved to fail on the code before this round.

A further review of the words: no hover text, message or status line names "Apply" any more (the delete box's hover text still did), nor do the docstrings and module descriptions; the engine no longer writes "Move on the server" where the window names the side. An Abort pressed after the last step had already run said "Aborted: 1 of 1 were done, and 0 were not"; nothing was aborted, so it now says it finished, in the same words as a run that was never aborted. The two stops sat next to each other and both began with "Stop Comparing": the first button now reads "Compare the Folders Again" / "Stop Comparing the Folders" / "Stop Counting the Folders" and the second "Look Inside the Files" / "Stop Looking Inside the Files", so one is plainly about folders and the other plainly about files and they differ at the first word a person reads. A last sweep took out every word only a programmer uses: "walking through" became "going through", "read through" became "look inside", "the source" and "the target" became "the side it copies from" and "the side it copies to", the checksum criterion became "They hold exactly the same thing (both files are looked inside)", and the line while the files are looked inside no longer names the algorithm, which is ours to pick and not a word the person has to know.

A teardown error that came and went in the window tests was run down. `test_connect_with_new_settings_logs_in_again_in_the_same_tab` waited only until the new login was alive, but `_connected` sets `alive` and asks for the first listing in one and the same step, so the test went on with that listing still in flight; its `with ftp_server(...)` block then stopped the fake server under that request, the window said calmly "The connection to the server was lost", and the test plugin's rule that no box may go unanswered failed at teardown, which pytest reports as an error on a test that passed. A probe that ran the body thirty times had work still in flight on 7 of 30 tries, which is why it only showed now and then. The cause is in the tests, not in the program: the window is right to say the connection was lost. `settled_tab` in `tests/ui/test_ui_sessions.py` now waits for a tab to be alive, not connecting and its worker idle, and `connected` and every reconnect in `test_ui_queue.py` and `test_ui_navigation.py` use it; the probe then had work in flight on 0 of 30 tries (AGENTS.md 4.4.4).

## 0.0.45 (2026-11-13): block FI, tabs and workspaces

Tabs: dragged to another place with that order kept per connection (`config/settings.py`, `tab_order`), the middle mouse button closing a tab (Qt's own, now held to by a test), files dropped on a tab with the border that marks the tab that would take them and the reason where one can't, Ctrl+Tab, Ctrl+Shift+Tab and Alt+1 to Alt+9, Rename Tab (kept with the connection), Duplicate Tab, Reconnect, Disconnect and Close Tab in the menu of a tab, the All Tabs button, and the folder a tab names next to its name (D-098). Workspaces in `config/workspaces.py` and `ui/windowworkspaces.py`, from the menu an empty part of the tab row opens, one of them opening by itself at start (D-100). Copy and paste between tabs in `ui/windowpaste.py`: upload, download, the server's own copy within one server, and the way through this computer between two servers as two queue items; a pasted path opens that folder (D-099). Files of this computer pasted into a folder here are copied by Chrono FTP itself, in `ui/localcopydialog.py`, with the copying of `transfers/sidework.py`, the plan of the new `engine/copyplan.py` and the one Start/Abort button of D-097, which was pulled out of the Synchronize window into `ui/startabort.py` so there is one of it. Review round 1 (seven faults): a file pasted onto a folder of its name was written INTO that folder by shutil.copy2 and silently replaced a file inside it, so the plan now refuses a file onto a folder and a folder onto a file; the paste within one server got the same window with Start, Abort and progress (`ui/copydialog.py`, one window for both sides) instead of a silent run; both sides now make a "(copy)" name for a paste into the folder the things came from; Paste is greyed unless the clipboard holds our files or a path that side can really go to, and Ctrl+V on a greyed one says why in the status bar; the window names the file it is busy with from the moment it starts and names everything that could not be copied with its reason; it says before Start which items get a copy name; and the workspaces now count what really happened, refuse a name longer than the file keeps, and fall back on the connections window when a workspace at start opens nothing. Two faults found while building: the middle mouse button already closes a closable tab in Qt, so the handler written for it closed two tabs at once and was removed; and the connections window, which has no field for a tab name, would have written an empty one back over a renamed tab. Still open: a copy of files from this computer to this computer (it would need its own Start and Abort window); the known limits are in `STATUS.md`. Review round 2 (four faults): `copy_on_server(replace=True)` cleaned up with `rm -rf target`, which on a failed `cp` deleted the folder the person had agreed to replace (proved on a throwaway tree: a folder with `precious` in it was gone), and `cp -a dir existing_dir` nested the copy instead of replacing it; a copy that replaces something is now made as `target.chrono-ftp-new`, the old one is moved aside, the copy takes the name and only then is the old one removed, with the same discipline on this computer (`engine/copyplan.put_in_place`); a paste on a server that loses its connection now ends its window and says what was copied, instead of leaving a live Abort that did nothing; a workspace opens the two tabs the person made with Duplicate Tab (`open_another_tab`), so nothing false is said and no tab is lost; and a tab that can't take dropped files says why while they hang over it and when they are let go. Review round 3 (two faults about what the person is told): one sentence served several different failures of a replacing copy, so each step now says what really failed and that what the person had is untouched; and where the copy could not be put in place AND what was there could not be put back, a raw `OSError` reached the person, which is now a sentence naming the `.chrono-ftp-old` name their own data is safe under (OR-23). A copy cut short earlier now says where their file is and to rename it back; that state is a known limit in `STATUS.md`. Review round 4 (the English of sentences with a number): `ui/startabort.py` now builds the end sentences itself (`finished_text`, `aborted_text`) so one thing reads "Finished: the one thing was done.", one of several reads "1 of 2 was done", and an abort before anything ran says so plainly; the copy window says "This could not be" for one and "These" for more; the Synchronize window's line after looking inside the files, its folder counts and Mark Differences read properly for one file and for none; `ui/plaintext.py` gained `counted` and `was`, which every such sentence goes through.

## 0.0.46 (2026-11-13): the folder tree is sorted

The folder tree of the left side showed its folders in the order the file system handed them over, which is not always by name, so
the tree could stand in a jumbled order. Found while running down a test that failed about one run in five
(`tests/ui/test_ui_mainwindow.py::test_the_arrow_keys_pass_through_a_closed_folder_in_the_tree`): the test walked the tree with the
arrow keys and landed on another folder when the order came back reversed. `src/chrono_ftp/ui/localside.py` now sorts the tree by
name, the order the file list beside it already uses. After the fix that test passed fifteen runs in a row.

Still open: `test_another_folder_renamed_to_the_same_name_is_read_anew` in the same file fails about two runs in fifteen while the
machine is busy, and passed fifteen of fifteen on its own. It waits five seconds for the file system to report a rename, so the
deadline is what it depends on; nobody using the program meets this.

## 0.0.47 (2026-11-14): block FJ, the connection list

The list became a tree: a connection whose name holds a slash stands in a folder of that name, folders hold folders, and the saved
file keeps exactly what it kept before. Dragging a connection onto a folder, or out of every folder, goes through the one rename the
connections window already had, so its password, bookmarks and location profiles come along; the open folders are kept with the other
settings, and a folder a connection just moved into stands open. A folder's menu opens every connection in it, in the order the tree
shows them. Each connection has a note of its own, shown under the mouse in the list, and the menu of a connection can make its
settings the ones a new connection starts with, or put that back to empty. Typing letters jumps to a connection, with what was typed
shown under the list and the folder of a match opened. Import gained a second way in: this computer's own `~/.ssh/config`, with every
server found offered with a tick and every server that cannot come over whole unticked and saying why in plain words (ProxyJump,
ProxyCommand, a signed certificate, a key on a card; a Match section or an Include line refuses every server of that file). The host
keys of `~/.ssh/known_hosts` already counted as trusted since 0.0.5; a test now holds that, and that nothing in `~/.ssh` is ever
written. Open an Address… opens a pasted address as a tab that is saved nowhere, its password used for that one login only, and Copy
The Address of a connection and of a file on the server puts the address on the clipboard and shows it first, never with a password in
it. Reading an address and making one live in `core/addresses.py`, the SSH settings in `core/sshsettings.py`, the tree in
`ui/connectiontree.py`, and the two new windows in `ui/addressdialog.py` and `ui/sshimportdialog.py`; all five are tested without a
screen or through the window's own events (D-101 to D-103).

Still open: a real drag of a connection with the mouse has not been tried by hand on the desktop; a
folder exists only as long as a connection stands in it; the import reads `~/.ssh/config` itself only.

After the first review round of block FJ (17 findings, all fixed in the same version): the move of a connection carries the password
first and moves nothing when it can't, and it also carries the connection the window starts on, the remembered tab order and every
workspace; a taken name in a folder says so in its own words; a name with an empty part is refused and the spaces around each part are
trimmed. An address accepts only a plain server name or a server number in brackets and refuses a user name with a space or a control
character, so nothing of an address can reach a command as an option; it always opens a tab of its own, and `may_keep` in
`ui/session.py` is now the one question every writer asks before anything is written under a tab's name, which also closed the password
write of `ui/windowproperties.py`. Copy the Address leaves out a starting folder that is no path from the root. The SSH import works
out ~, $HOME, %d, %u and %h, refuses a server whose setting holds a token it can't work out or whose port is no port, reads "none" as
"not in use", turns a slash in a name into a space, and says apart whether there are no settings, no server or settings that could not
be read; Add says it when no server at all can come over. Every new name follows the program's own style, and `ARCHITECTURE.md` has a
module map for the block.

After the second review round of block FJ (10 findings, all fixed in the same version): a copy of a tab that may not be kept may not
be kept either (`duplicate_tab` and `open_another_tab`), and every action that would write under a tab's name now asks `may_keep` and
is greyed with its reason — Add Bookmark, Add the Current Folders…, Organize Bookmarks and Organize Location Profiles — while a typed
path is simply not kept for such a tab. The move of a connection writes the list before it removes the old password, so a list that
can't be saved moves nothing and the password stays where the connection is. One place now reads a server name in a pasted address:
an international name is worked out to the form the network uses, underscores are ordinary, every part and the whole name are within
their length, the scope after a server number is checked, only ASCII digits are a port, a control character in the folder is refused,
and every cause says its own thing; the user name and the password end at the last @, so a password with a slash in it is read as one.
Typing in the connection list can type a space. In the SSH settings a # starts a comment, as OpenSSH reads it, which also stopped the
words of a comment on a Host line becoming servers of their own, and `IdentityFile none` means no key file.

After the third review round of block FJ (12 findings, all fixed in the same version): a port written with a digit of another language
crashed the reading of the whole settings file, because isdigit is true for such a digit and int cannot read it; only ASCII digits are
a port now, and one server whose settings cannot be read refuses only itself. %h is the server the connection really uses; a setting
too long to read and a name that is no server name refuse their server, the name read by the one place a pasted address uses; a
backslash before a # keeps it. Every refusal is in the person's own words and says what they can do. The import says its three
"nothing was added" cases apart and adds nothing when the list cannot be written. In an address every cause says its own thing, and a
network address goes between square brackets wherever a login is built (`core/addresses.login_text`, used by `transfers/rsyncway.py`),
so a tab from such an address can transfer too. A move asks the connection list, the settings, the workspaces and the bookmarks
whether they can be written before anything is renamed (`config/connections.can_write`), and no write in that chain is swallowed. Every
lookup of an open tab by name skips a tab opened from an address.

After the fourth review round of block FJ (12 findings, all fixed in the same version): an unquoted value of more than one word, and a
value with a character that can't be in it, refuse their server instead of becoming the first word or reaching the login; a bare
network address is a server name in the settings, where no port can follow it; the settings are read once for every server, so a file
of 500 servers and 20,000 comment lines takes 0.13 s where it took 2.4 s. Every refusal names its cause from the one place that reads
a server name, keeps what it echoes short, stands once, and the three a connection by hand cannot mend say what is true. Reconnect,
and the bookmark and profile menus, no longer take a saved connection for a tab opened from an address. The check before a move writes
real bytes and flushes them; the stores that follow a name are written before the connection list and put back when one fails; a typed
password that cannot be kept saves nothing; every sentence about a move that did not happen names the file and says what to do. The
import window's columns are Name and Server.

After the fifth review round of block FJ (14 findings, all fixed in the same version): a setting above the first Host line counts for
every server; every message about a move or a rename that did not go through says what is true, in the words of what the person did,
and names the file that stood in the way; putting a store back writes what stood there before, so no left-over is dragged along, and a
putting back that fails says what is on the disk. Reconnect, Edit in the tab menu, the tab name, the password read from the store, the
Open folder window and the Server Information window ask `may_keep` too. In a pasted address an @ in a folder is a folder, a network
address without brackets and anything but a port after the brackets each say what to do, and the character that makes a name no name is
named. The SSH refusals drop every word a person would not use, name the short-hand or the character they found, and the port refusal
offers the Port row. The sentences about the password store, the bookmarks and a copy left behind say what the person can do. Numbers
read right for one as well as for many.

After the sixth review round of block FJ (15 findings, all fixed in the same version): the paired sentences about a save or a move that
half failed are gone. Three sentences built from facts took their place — nothing changed, something is left under the other name, a
copy of a password is left — each under 25 words, with no advice that can be wrong and nothing that reads untrue when a name is empty.
`rename_stores` now hands back facts and a way to put every store back exactly as it stood, so the old swapped-name undo is gone. A
deleted connection leaves nothing in the order of the tabs and a rename never doubles a name there. An address is read one way only, so
a password with a slash is written %2F; a port given twice says so. In the SSH settings a setting above the first Host line counts for
every server, a network address with a scope is no short-hand, brackets there say to drop them, ~ alone is the person's own home and %%
is one percent sign, and the three refusals Chrono FTP can't mend are one line each with no terminal in them. The mark of a connection
that is in no list moved onto the connection itself, which made the log, the log window and the place in the row of tabs follow.

After the seventh review round of block FJ (9 findings, all fixed in the same version): a tab opened from an address counts as no tab
of a connection that carries the name it was given, so a workspace of that connection opens its own tabs; a deleted connection also
leaves no connection the window starts on; a sentence about a half-failed move names every file that could not be saved and says why
it stopped first; a new connection reads that it was not saved, not that it is as it was; the password store says which call failed;
the leftover-copy box comes after the explanation; a name after Host that is no server name says that; no refusal promises a version
and the import window says "added"; and a slash in a password says how to write it.

After the eighth review round of block FJ (5 findings, all fixed in the same version): an address whose first part can be read as a
server with a port or as a user name with a password is read as neither and says so, which replaced the guess that called a mistyped
port a password; deleting the connection New starts from clears that too; and deleting or copying a connection while the list cannot be
written now changes nothing and says so, where it crashed before (a fix beyond the changelist, OR-15). The refusal of a name that is no
server name lost the SSH keyword and the last "yet" in the block is gone.

After the ninth review round of block FJ (2 findings, both fixed in the same version): the refusal of round 8 is gone again. It turned
away ordinary addresses — `sftp://host:22/reports/bob@mail.txt` and the very address Copy the Address hands out for a connection without
a user name — so the program refused what it had just given the person. An address is now read the one way addresses are built: the user
name and its password before the last @ before the first slash, the port after the colon of the server part, so `sftp://user:12/ss@server/x`
names the server `user` on port 12, which is what it says. Instead of guessing, the window tells the truth at the moment the person acts:
`core/addresses.understood` puts what was read in plain words and it stands under the field in Open an Address… while they type, with the
refusal sentence in the same place and Open greyed with it as its reason. Every sentence the earlier rounds settled for a bad port, a bad
name and the brackets is unchanged. The greyed Export… button says what is true today in place of a promise of a later version.

After the tenth review round of block FJ (2 fixes): the help line asks only for %2F in a password, because an @ in a folder needs no
writing out; and where no user name was read while the folder holds an @, the window says that too, under the server and the port, so a
password someone wrote with a plain slash stands out where the eye lands. Open stays enabled: the address is proper and may be meant.

## 0.0.48 (2026-11-14): the installers

The folder `packaging/` makes the first installers: `dist/chrono-ftp_0.0.48_amd64.deb` (98 MB) and
`dist/chrono-ftp_0.0.48_x86_64.rpm` (100 MB). Nuitka compiles the program with its own Python 3.14 and Qt into one folder inside an
Ubuntu 22.04 container (`packaging/build_linux.sh`, `packaging/build_in_container.sh`), because a program built on an older system
also runs on newer ones and not the other way round, and nFPM packs that folder into `/opt/chrono-ftp` with a symlink in `/usr/bin`,
the menu entry, the icon, the licence and the app information (`packaging/nfpm.yaml`, `packaging/chrono-ftp.desktop`,
`packaging/chrono-ftp.metainfo.xml`). Everything the build needs from outside is fetched once into a builder image and a wheel cache,
so a build downloads nothing. The packages name `rsync` and the SSH client as dependencies, so the person's own package manager
installs what is missing where they see it; no script inside a package runs a package manager itself, and the terminal program and
`xdg-open` stay out and are detected at run time as before. The version, the repository address and the licence of the About window
come from the wheel's own package information, which is copied into the program folder: Nuitka can also compile that information in,
and then the licence text is gone, because it is read from the distribution's files and compiled information has no files (measured in
the builder image). The build checks all three and refuses to make a package without them. Both packages were installed in a bare
Ubuntu 22.04 and a bare Fedora 43 and started as a normal user, which also proved the two names of the SSH client. `./build-release.sh`
runs the whole way and puts nothing on the GitHub release page unless given `--upload` (D-104, `packaging/PACKAGING.md`).

Open: the owner has not installed either package by hand yet, and nothing is on the release page (OR-29).

## 0.0.49 (2026-11-14): the look, dark or light

A **Look** choice on the General page of Settings: The same as my desktop, Dark, or Light. `src/chrono_ftp/core/colours.py` now holds
both looks as two complete sets of the same names, with `use()` putting one in use, so the rest of the program still reads one colour
and nothing comes from the platform (OR-9). Reading the desktop brings in one word, light or dark, through Qt's `colorScheme`, and the
signal beside it is listened to while the program runs, so Follow the desktop follows it, not only at start; a desktop that answers
`Unknown` counts as dark. A change of look is shown at once: `theme.apply` puts the look in use and sets the palette, the menu style is
built each time a menu opens instead of once at startup, and the right side, which keeps a palette of its own, is told again. The icons were the real obstacle: they were tinted when they were made, so every icon already on a toolbar would have kept the
old colour. Instead of putting them all back, an icon now has an engine of its own and draws itself in the colour of the text of the
moment, and what it draws is kept per size and look, so a toolbar draws from memory and never from the file. The colours a person chose
stay exactly as they chose them on both looks; only what is offered first for a new file rule follows the look (D-105, FQ-04).

Six review rounds, each with two fresh reviewers; the last found nothing real. First round: the right side froze the dark look in a palette of its own, so the light
look would have drawn dark rows under dark text; an icon was drawn at too few pixels on a doubled screen; a selected row's icon lost
the tint Qt used to make; and two pictures made once, the lock in the status bar and the colour blocks of the connection list, kept
the old look. Second round: on the light look a live tab without a colour and a dropped tab were nearly the same grey; greyed text was
weaker than in the dark look; and a file rule with only a background took the look's text colour, which could be unreadable. Third round: the Colours page drew such a rule the old way, so it disagreed with the file list, and three
tests could not fail if what they guard were removed; that work also showed the tab loop was dead, because the tab bar works out its
greys while it paints. Fourth round: on the light look the tab of the connection you are on, without a colour of its own, was almost
the window colour, and the background offered for a new file rule was nearly white. Fifth round: dimming only ever darkened, which on
a light window made the tabs you are not on louder than the one you are on, so it now steps towards the window of the look in use; and
three tests were measuring the light look against the dark look's values, a standard the owner never set (OR-33). Sixth round: nothing
real; dimming on the light look now steps towards the window colour itself rather than towards white, so a tab colour paler than the
window steps back instead of forward. Every fix has a test.

Open: the light look has not been seen by a human, and nothing of 0.0.34 onwards has been used by hand on the owner's desktop.

## 0.0.50 (2026-11-14): the Settings window keeps what it does not show

A fault, not a feature. `SettingsDialog.chosen()` built fresh settings out of the fields on its own pages, so every setting the window
has no field for went back to its standard as soon as a person pressed OK anywhere in Settings. Six were lost: the checksum algorithm
of Properties, every choice of the Synchronize window, the counted folder pairs, the order the tabs were dragged into, the open folders
of the connection list, and the connection New starts from; the last connection was patched back by hand in `open_settings`, and the
toolbars and the mask history were each held by the window as a field of their own. The window now keeps the whole `Settings` it was
given and `chosen()` returns it with only the shown values replaced, so no setting it does not show can be lost, now or later. One
setting can change while the window stands open, the connection last live, so `chosen(now)` takes the settings of this moment from the
main window, which replaced the hand-made patch. Three tests: the dialog keeps every unshown value while a shown one changes, the same
through the window itself and in the file it writes, and the values of this moment win over the older ones. All three fail on 0.0.49.

Open: the light look of 0.0.49 has not been seen by a human, and nothing of 0.0.34 onwards has been used by hand on the owner's desktop.

## 0.0.50 (2026-11-14): the README

Documents and pictures only; the version stays. `README.md` became a real front page: what Chrono FTP is, where it stands, what it
does, how to run it from the source, how to take part, the licence of the program and of the Breeze icons. Six pictures of the real
program stand in it, each one twice, dark and light, in a `<picture>` block, so GitHub shows a visitor the look they are reading in.
The pictures are the main window with two servers open and files marked, the queue with three uploads under a speed limit, the
Synchronize window with its checklist, the connection list with folders, colours and a note, Properties with owner, group and
permissions, and the Look choice in Settings. `scratchpad/shoot.sh` (private) takes them: it runs the window tests' own machinery in a
mount namespace of that one run, where /home holds one demo home and /tmp is an empty tmpfs and the project is reached through a bind
mount, so no folder, name or path of this computer can reach a picture (G-1); the pictures themselves are in git under `docs/images/`,
because the README needs them.

Open: the light look has not been seen by a human on a real screen, and nothing of 0.0.34 onwards has been used by hand on the owner's
desktop.

## 0.0.51 (2026-11-14): a tick box can be seen on the dark look

An empty tick box, an empty radio button and an unticked row of a list were all but invisible on the dark look. The cause was measured,
not guessed: the style works the line round them out from the window colour alone — every other colour of the palette was set to a loud
value in turn and not one of them changed that pixel — and it darkens the window, which on a light window gives a grey line and on a
dark window gives back the window itself. It was also the last place where a colour came from the platform instead of from
`core/colours.py` (OR-9). Both looks now carry a `tick_box_edge` of their own, and `OwnTickBoxes` in `ui/theme.py`, a proxy style,
draws that line over what Fusion drew, for `PE_IndicatorCheckBox` and `PE_IndicatorRadioButton`, so it reaches every tick box, every
radio button and the row ticks of a list in one place. Contrast with the window, read off the drawn pixels: 1.11 to 2.62 on the dark look, 1.65 to 2.30
on the light one. The test renders a tick box, a ticked one, a radio button and a list row in both looks and counts the pixels of that look's
own colour; it fails on 0.0.50. The pictures of the README were taken again.

Open: the light look has not been seen by a human on a real screen, and nothing of 0.0.34 onwards has been used by hand on the owner's
desktop.

## 0.0.52 (2026-11-14): an installation that was already there keeps the dark look

The fault: the look of a settings file that names none was worked out as "follow the desktop", so an installation updated from 0.0.48 or
earlier, whose settings file was written before the look existed, turned light by itself on a light desktop. Nobody asked for that.

The fix: such an installation keeps dark. It counts as already there when its settings folder holds `settings.json` or `window.json` —
the first is written when a setting changes or a connection that may be kept becomes the one last live (`_keep_as_last`, which writes
nothing for a tab opened from a pasted address), the second when the window closes. An installation whose stored data was cleaned up, or
whose writes the disk refused, can have neither, and that one counts as new. Only a brand new installation, with neither file, follows the desktop, and
`load_at_start` writes the look it starts with down at that first start: without that write its second start would find the window
places of the first, take it for an old installation and turn it dark by itself. A write that fails is a normal event and the start goes
on (OR-15). A settings file that names a look still keeps what it names; a damaged value gives dark, because the file was there.

Files: `src/chrono_ftp/config/settings.py` (`_was_already_there`, `_standard_look`, `load_at_start`), `src/chrono_ftp/ui/mainwindow.py`
(the start loads through `load_at_start`), `tests/test_looks.py`, `tests/ui/test_ui_looks.py`, `decisions/D-105.md` with the older
wording kept in `decision-details/D-105-details.md`.

Reviewers: the first round found that an installation that never changed a setting and never opened a connection has no settings file at
all, so the marker had to be widened and the first start had to write the look down; the owner approved both. The second round found two
holes in the tests: nothing proved the window loads through `load_at_start` (reverting that one line failed no test, which would bring
the fault straight back), and the start that cannot write was untested. Both are now tested and each fails when its fix is taken out.

Open: after Clean Up Stored Data has removed both files, and nothing has written a settings file since, the next start counts as a new
installation and follows the desktop, which is not written down anywhere as a decision. The light look has not been seen by a human on a real screen, and nothing of 0.0.34 onwards has
been used by hand on the owner's desktop.

## 0.0.53 (2026-11-14): block FK, the SSH options

A connection carries its own SSH options (`core/sshoptions.py`, the `SshOptions` value of `Connection`), with every standard set to what Chrono FTP did before they existed, so a connection from an earlier version logs in unchanged (D-106, FK-01 to FK-08). They are kept and read back in `config/connections.py`, where every value of the file is checked and only what differs from the standard is written; the standards stand there a second time, held to the first by a test, because a reader of untrusted input may not take a value from the thing it reads.

The login is built in one place, `connections/sshlogin.py`, which needs no server: it turns the options into the settings the SSH library is told, splits a proxy command into words before putting the server's name into them, works out what host keys a connection checks against, and offers the algorithm names the SSH software really has. What has to be opened first is opened in `connections/ssh.py`: the socket of a proxy, and the login to a jump host, which is a login of its own with its own key check. `connections/proxy.py` speaks SOCKS4, SOCKS4a, SOCKS5 with a stored login, and HTTP CONNECT itself, so no outside program is needed; it reads a proxy's HTTP answer one byte at a time, because a proxy may send the server's first bytes right behind its own and the socket goes on to the SSH library. The file transfer channel is put together by Chrono FTP only where a server command or a size of the person's own asks for it. A password the server says has expired is asked for by the window and used at the next login, through `PasswordExpired` and `_OurClient.password_change_requested`.

The window: `ui/sshoptionspages.py` holds seven pages beside the connection's own fields, each one scrolling so the fields side can still be made narrow; `ui/hostkeydialog.py` asks about a server that is new, with SHA-256, SHA-1 and MD5 each copyable and three ways of saying yes. A connection's proxy password and jump-host password live in the credential store beside its own (`core/credentials.py`) and follow it through a rename, a copy, a delete and Clean Up. `core/sshsettings.py` takes over every setting of `~/.ssh/config` these options can hold, so the import refuses only a smart card, more than one jump host in a row, and an algorithm list that merely changes the order the person's own SSH program has.

New tests: `tests/test_proxy.py` (a proxy of the test answering as each kind does), `tests/test_ssh_login.py` (real SSH and SFTP servers in the test process, with a server command, a jump host and a pinned key), `tests/test_ssh_options.py`, `tests/ui/test_ui_sshoptions.py`. `tests/fakeservers.py` gained a server that speaks SFTP over a command and one that carries a connection on. 21 mutations of the new code were each shown to fail a test.

Found while building: a proxy's HTTP answer read in blocks swallowed the server's first bytes; an algorithm name the SSH library refuses reached the person as a raw `ValueError`.

Review round 1 (eight faults, two reviewers): the look at an unknown server's host key used a plain direct connection, so the server's name left this computer outside the proxy and a server only reachable through it could never be trusted — it now goes the same way the login does; a jump host's own unverifiable key was shown and remembered as the target server's, and the person could never get past it — the jump host is now asked about as itself; a pinned host key could be defeated by one click, because a mismatch looked like a new server — such a connection now says the key is not the one it trusts and puts no question; SOCKS5 could not reach a server given by name with "the proxy looks the name up" off, which is the ordinary case — this computer now works the address out, and SOCKS4 says so where only an IPv6 address exists; a connection naming a proxy kind but no proxy connected straight out, which is fail-open — it now refuses; the spin boxes accepted sizes the connection file refuses, so one click on an arrow would have set the whole connection list aside at the next start — they snap to the smallest real size; the text fields had no length limit while the reader has one, with the same effect — every field now stops at what the file takes; greying a field wrote over its own hover text and lost it for good, and proxy fields greyed by the chosen way had no reason at all; and a rename that failed on the second or third password left a stray copy under the new name, which a later connection of that name would have inherited.

Review round 2 (six faults, two reviewers): a jump host's key was remembered as a certificate, so it was never found again and that server was asked about at every login, and "Only This Connection" pinned the jump host's key as the connection's own, which then refused the server behind it — where a key is written down is now one function (`remembering`), that answer is greyed with its reason for a key that is not the connection's own server's, and the window names the host a key really belongs to; only one key could be trusted for a run, so a first connection through an unknown jump host to an unknown server could never get through — a tab now holds every such key; the login to the jump host was opened a second time for the look at the server's key and the first was left open and live; the spin box of round one snapped while the person typed, turning 16384 into 46384096, which is a field quietly changing what was typed — it snaps when the typing is done and steps straight from nothing to the smallest real size; a password the server took at the login was never stored, so the next login used the old one, was refused, and asked again; and the import said it took `IdentityAgent` over while silently dropping an agent of the person's own, which would have asked the desktop's agent instead — it is refused with its reason, as is any imported setting longer than the connection file takes. Two smaller ones from the same round: a proxy that took the connection and then said nothing blamed the server, and now names itself after the connection's own waiting time; and a failure while looking at a host key could reach the person as a raw exception, which is now one sentence.

Review round 3 (four faults, one reviewer): a regression of round two sent what an FTP connection asks about — a certificate, and a connection with no encryption at all — to the known hosts, a file `connections/ftp.py` never reads, so such a server would have been asked about at every login, and that same kind could be kept with a connection as a "host key" nothing would ever check; the file transfer version was saved, shown and accepted while the SSH library went on speaking 3, because the version was never passed to its own call; a password the server took at the login was the connection's password only after everything else had succeeded, so a server command that is not there would have lost the person's new password and left another login of that tab using the refused old one; and a line cut short by hand in a trusted-keys file was told as "one of the SSH options of this connection can't be used", with the SSH library's own words in it, which sent the person to a page that has nothing to do with it. The reviewer also named two weak tests, both replaced: one asserted that a version this library never asks for is asked for, and one proved nothing because its server was on 127.0.0.1 either way. Checking the first of those showed that the SSH library refuses to carry a password change over the server's own questions at all, which is now a known limit in `STATUS.md` with what a person can do instead.

Review round 4 (four faults, one reviewer): "Change an expired password at the login" was read by nothing at all, so the tick box did nothing and — worse — every connection behaved as though it were on, which breaks the rule that each option's standard is what Chrono FTP did before it existed; the look at an unknown server's key did not use the connection's own choice of host key types or key exchanges, so a connection held to one kind was shown the server's other key, and trusting that one left the person told at every try that the key had changed, with no way out; a proxy whose name stands for an IPv6 and an IPv4 address failed outright where the address to go out from was of the other kind, instead of trying the next one; and the detail of a failure while reading a server's key reached the person instead of the session log, where the rest of the program puts it. A proxy socket the login never took is now closed instead of left to the garbage collector. One test of round three was replaced: it had locked in the behaviour the tick box was supposed to decide.

Review round 5 (three faults, one reviewer): the bulk transfers of rsync and the terminal both run the SSH program of this computer, which knows nothing of a connection's proxy, jump host, address to go out from or pinned key, so a connection with any of those sent the bulk of a person's files straight out to the server, outside the way they chose — `core/sshoptions.needs_its_own_login` now names exactly the options that decide where a connection goes or whom it trusts, such a transfer goes file by file over the connection Chrono FTP made itself, and the terminal is greyed with its reason; an imported `ProxyJump bastion` took "bastion" for a server name instead of the name of a Host section of the person's own file, so the connection would have gone out to whatever that name happens to stand for, and it now comes over with that section's own server, port, user and key file; and a proxy with no port was saved and then connected to port 0 with a sentence that did not mention the port, so the window now offers the usual port of the kind chosen and a login with none says so.

Review round 6 (one fault, one reviewer): the round-five fix took only the name, port, user and key file of a jump host named by the person's own file, so a bastion that the file says is itself behind a corporate proxy, or behind another bastion, was dialled straight out from this computer — past the very proxy those settings name. Such a jump host now refuses its connection with a sentence of its own, and nothing of it is taken over half; a jump host reached straight out, which is the ordinary shape, still comes over whole.

Review round 7 (no fault in the code; six holes in the tests, each proved by taking the code out and seeing every test still pass): nothing proved that a login really goes through a proxy — the three paths earlier rounds had found faults in (the login itself, the jump host, the look at an unknown server's key) could each be sent straight out with every test still green, so the one rule that matters most here was undefended. `tests/fakeservers.py` gained a SOCKS5 proxy that really carries connections on, and a whole login now goes over it and is seen to: the proxy is asked for the server, or for the jump host alone where there is one, and the jump host is then seen carrying the connection to the server. Also untested and now covered: the login to a jump host being closed when the connection it carried closes, the jump host being told the address to go out from, and every on-or-off option of the connection file being checked as input — with every kind of bad value, and every length limit, now tried against the reader.

Review round 8 (two faults, one reviewer): a key pinned to a connection stays as it was written when the person changes that connection's host or port, which is what anyone does when a server moves, and the login then told them their server had shown another key — the words an eavesdropper would earn; such a pin is now recognised before anything is compared and says which address it was kept for and how to renew it. And a server command, which is there so the work on the server is done as another user (`sudo /usr/lib/openssh/sftp-server`), was not among the options that keep rsync away: the bulk transfers went over the system's own ssh as the plain login user, so files would have been written by the wrong user or the transfer refused outright. It is now in that list, with the reason written down, and two of this block's own tests that had said otherwise were corrected.

Review round 9 (one fault, one reviewer): a connection whose list of algorithms names nothing the server offers — a host key type it does not have, say — was told "The server could not be reached. Please check the host and the port", which sends the person to look at the one thing that was right, while their own list on the Algorithms page was the cause. Such a failure of the SSH library is now caught apart and says that the server accepts none of the algorithms this connection names, or, where it names none, that the two have no way of encrypting in common. The socket a proxy opened is now closed on every path that does not take it over, as the main login already did.

Review round 10 (one fault, one reviewer): the SSH library reads the person's own `~/.ssh/config` by itself unless it is told not to, and applies that file's `ProxyJump`, `ProxyCommand`, `Hostname`, `BindAddress` and `AddressFamily` behind Chrono FTP's back. Reproduced here with a settings file of a test's own: a connection handed a proxy socket still dialled that file's jump host straight out from this computer, outside the proxy, and then failed with a sentence about something else. Every login, the login to a jump host and the look at an unknown server's key are now told to read no settings file: a connection's own pages are the whole truth about how it logs in, and the person's own settings come over through Import, where they see what was taken and what was not. This changes how a connection with no SSH options of its own logs in, for a person whose `~/.ssh/config` holds an entry for its server; this computer has no such file at all, so nothing here is affected.

Review round 11 (one fault, one reviewer): the look at an unknown server's key used this connection's own lists of algorithms, which round four put there so the key shown is the key the login will see — but it did so for a jump host too, whose own login names no such lists. A connection held to one kind of host key could therefore never be shown its jump host's key, and so never connect at all. The look at a jump host's key now names no lists either, exactly as that login does. The lists are the connection's own and reach its own server alone, which is what the Algorithms page says.

Review round 12 (two faults, one reviewer, both reproduced against the fake servers): a server command with a typo in it, or a sudo the account may not use, logged in fine and then started no file transfer — and the person was told "The server could not be reached. Please check the host and the port", which is the one thing that was right; such a failure now names the command and the page it is on. And a jump host that refused its own login was handled as the target server's refusal, so the window asked for the target's user and password, which can never mend it, and nothing named the jump host at all; that is now a failure of its own naming the jump host and its page, and not the kind of refusal the window answers with a login window.

Review round 13 (two reviewers; the first found nothing, the second found four faults and a hole in a test, most of them reproduced): **New did not empty the SSH pages**, so a new connection silently took the last one's pinned host key — which it could never match, so it could never connect — and its jump host and proxy as well; New and Delete now empty those pages, and "Use This Connection's Settings for a New One" carries that connection's SSH options as it carries its host, which is what it says it does. A drag of a connection in the list stored whatever stood in the proxy and jump password fields, although a drag is no save of the fields; only a save from the fields now stores them, a save that fails takes back what it had already written, and a typed password for a proxy or a jump host counts as an unsaved change, so Connect asks about it instead of throwing it away. `ProxyJump ssh://bob@gate:2200`, a form OpenSSH takes, came over with the user name "ssh://bob" and no refusal. Three import refusals said a value "holds more than one word" about a value of one word, which is simply untrue — `Compression maybe`, `ForwardAgent $SSH_AUTH_SOCK` and `AddressFamily inet7` now each say what that setting should be. The test hole: nothing checked that a connection with no SSH options writes none, nor that one with options writes only those; the reviewer proved it by making the writer put all 29 into every connection with every test still passing. Two smaller things from the same round: keeping a key with a connection wrote the tab's own copy over the list entry, reverting anything changed there while the tab was open, and the window for a password the server says has expired greyed "Current password" without saying why.

Review round 14 (three faults, one reviewer, each driven from a script of its own): **a save that stopped partway in the password store took the connection's old password with it** — the new one was written first, and when a typed proxy password then failed, everything this save had written was taken back, including the key that had held the old password, while the window said the connection was as it was; a save now notes what stood under each name before it writes and puts exactly that back, and the sentence is true again. (That one was mine, from round thirteen's fix.) A live tab took a connection's new SSH options the moment they were saved, so Connect saw no changed login and left the tab on the old way in while the person believed the new one was in use; the options now stay as the tab logged in, like the host and the user. And a key kept with a connection from the window that asks about a server did not reach the connections window's pages, so the next Save there wrote the empty key back and quietly gave up the pin, and Connect asked about saving although nothing had been edited.

Review round 15 (one fault, one reviewer, reproduced): a person who set "Host key types" on a connection that already worked was told their server's host key had changed and to remove its line from known_hosts — the words an eavesdropper earns, for something they had just done themselves — and the question window never came up, so there was no way on at all. The cause: any trusted key for that server was taken as proof the key had changed. A server's key counts as changed only where a key of that very kind is trusted for it and is not the one it showed; a key of a kind nothing is trusted for is a server this connection has not been shown before, and is asked about. The warning still comes where it belongs, which has a test of its own.

Review round 16 (two faults, one reviewer): the window that asks about a server offered "Just This Once" for what only an FTP connection asks about — a TLS certificate, or a connection with no encryption at all — and an FTP login reads what is remembered and nothing else, so that answer did nothing and the question came back at every try, with the person stuck unless they chose Remember It; it is greyed with its reason for those, as the answer that keeps a key with one connection already was. And a key kept with a connection from a tab redrew every SSH page of the connections window, which can stand open beside the tabs: anything typed there and not saved, a proxy password included, was thrown away without a word. Only the one field changes now.

Review round 17 (one fault with five triggers, one reviewer, each reproduced): five of this block's own options failed inside the SSH library and came out as "The server could not be reached. Please check the host and the port" — the two things that were right. A key file for the jump host or a certificate file that can't be read, an address to go out from that no card of this computer has, a proxy command that carries nothing, and a jump host that is not there each now say what failed and the page it is on; the files and the address are tried before the login, so the sentence is exact. A certificate named with no key file was simply ignored by the library, so the person believed their certificate was in use: that is now refused, because a certificate signs a key and there was none for it to sign.

Review round 18 (one fault, one reviewer): a SOCKS5 proxy that wants a user name and password, on a connection that has none stored, was told as "the proxy wants a way of logging in that Chrono FTP does not have" — untrue, since it has one, and it left the person nowhere to go. It now says the proxy wants a user name and password and where to fill them in; the other sentence stays for a proxy that refuses the way it was offered.

Review round 19 (two reviewers; the first read one module and found nothing, the second drove the window, the import and Clean Up and found two): **a Save that the connection file itself refused — a disk with no room left — kept the new password and threw the old one away**, while the window said the connection was as it was. The put-back of round fourteen ran only where the password store failed, not where the list did; it now runs in both, so that sentence is true of a connection's passwords as well. And `ProxyJump u@[::1]:2222`, an IPv6 address between brackets as every SSH program writes it, was refused with "it is no network address either" — about an address; the brackets are now read as what they are, and anything after them is still no port.

After round 20, two reviewers were set on the two fixes of that round alone, because the tests I had written for them proved worthless: broken on purpose, the code still passed every test. Both reviewers drove the real code — all four kinds of key with the writing failing, and a real main window with the pin failing all three ways — and both verdicts were that the fixes work. Each handed back the test I should have written, and both are now in: `tests/ui/test_ui_sshoptions.py::test_remembering_a_server_that_cannot_be_written_tells_the_truth_for_every_kind` and `tests/ui/test_ui_tabs.py::test_reconnect_is_usable_after_a_key_could_not_be_kept_with_a_connection`. Each was proved by reverting its fix and watching it fail.

The review ran to 20 rounds and 24 reviewer runs, which was too many: after round twelve they were finding wrong sentences and greyed buttons, not faults that cost a person anything, and the owner was left waiting an hour for that. The rule is to stop when the rounds stop finding what matters, and to say so instead of starting another.

Open: Kerberos is not offered and a smart card has no field, both with their reasons in `STATUS.md`; eight window tests of blocks FD and FG were already failing on 0.0.52, before this work, and are untouched by it; a connection with a proxy, a jump host, a bind address, a pinned key or a server command transfers file by file, which is slower than rsync, and its terminal cannot be opened from the program.

## 0.0.54 (2026-11-15): block FW, Windows — the first part

Chrono FTP was meant for Linux and Windows from the start and had been built against Linux alone, so the assumptions sat
in the folders, the paths, the local side's abilities, the tests and the packaging. The work began by measuring on a real
Windows 10 machine rather than from reading: the main window builds there, and the first full run of the suite showed
what is true.

Landed: `core/platforms.py`, the one place that knows which computer this is and what it calls things — the folders for
settings, state and other programs' data, the form of a path, and how a file is kept to its owner; the three files that
each worked the settings folder out for themselves now ask there, and no existing Linux installation's folder moves. A
file of the person's own is kept to them by its rights on a POSIX computer and by its place in their own profile on
Windows, said plainly rather than pretending a right was set. A path from the person's own `~/.ssh/config` comes out in
this computer's own form. The file manager, the terminal and whether this person may make a symbolic link are asked of
the computer, the last by trying once and keeping the answer; what the computer refuses is greyed beforehand with a
reason naming what is missing. The path bar is told its separator by the side that makes it, so the left side shows and
reads a path this computer's way and the right side always a server's. The Windows setup: Nuitka plus Inno Setup 6
through `packaging/build_windows.ps1`, with the program folder started once before it is packed, and an icon made from
the program's own SVG.

Two faults found by running there, both now fixed: the guard that keeps every test away from the person's own home
folder set `HOME`, which Windows ignores, so every test run on Windows looked at the owner's real home folder and listed
their own `~/.ssh/known_hosts` (read only, never written); and the `~/.ssh/config` importer built paths by joining text,
so on Windows it produced a path half in each form. The fake SSH server also died outright where the computer has no
`/bin/sh`, taking 37 tests with it as one cause; a missing shell now answers exit 127, and the few tests that need a
server which really runs commands, or real POSIX file rights, skip with their reason. The test certificate is made with
`cryptography` instead of by running `openssl`, so the tests need no tool of the computer on either side.

Three review rounds by fresh reviewers found fifteen real faults between them, each fixed with a test proved to fail
without the fix. The ones worth naming: rsync's ssh was told its trusted-hosts files in a setting that separates them by a
space, so the new settings folder name "Chrono FTP" made it read two files that are not there and check the server's key
against nothing — each file is now quoted, and a file ssh cannot be told at all (a path on a Windows share, where ssh
collapses a doubled backslash inside those quotes) leaves the rsync way unused rather than checking against less. A hard
link cannot stand in for every symbolic link, so where a link has to be a hard one the window asks beforehand what it
cannot point at and keeps OK off with the reason. A disk too full to try a symbolic link on was being remembered as "this
person has no right", greying the action for the rest of the run and sending them to Developer Mode over a full disk;
only an answer is remembered now, and no text claims a cause that was not found out. A guard the author had added to
watch the person's own ~/.ssh was taken out again: their own ssh in another terminal writes there while a run is going on,
and a guard that fails from that is a guard that cries wolf.

Still open: the Windows suite, measured file by file at about 220 failures — the transfer suites, the server actions, the
hashes, the bookmarks and most window files — none of it yet measured as a cause; and `tests/test_transfers.py`, which
hangs there and so ends the whole run, because on Windows the twenty-second limit has no alarm to fire. And the terminal,
which is `konsole` and so greyed on Windows until the owner decides what should open there instead. `STATUS.md` holds the
count per file.

## 0.0.55 (2026-11-15): the ten tests that were failing on Linux, and why they were

The Linux suite is green: 2679 passed, 1 skipped, nothing failing. The ten window tests that had been failing since
blocks FD and FG had two causes, both in the tests themselves and neither in the program.

Eight of them were reading the program's own settings folder as if it were a file of their own. Every test is given
settings, data and state folders of its own so none can reach the person's; those folders stood inside `tmp_path`, which
is also the folder a window test hands the program to show on the left side. As soon as the program wrote anything, a
folder named `config` stood in the file list the test was looking at, and a test that asks what the list holds, what a
mask selected, or what went to the clipboard found one name too many. The folders now stand beside `tmp_path` and never
inside it (`private_folders` in `tests/conftest.py`), so nothing the program keeps can show up in a list a test reads.
`tests/test_core_colours.py` reads the terminal's colour scheme out of that data folder, and follows it there.

The other two were answering a window that no longer asks. Block FK replaced the host-key question with a window of its
own, and those two tests still answered `QMessageBox.question`: it is never called any more, so the real window came up,
nothing answered it, and the test ran out of time waiting. They now answer `HostKeyDialog`, as the tests of blocks FK
already did.

Two reviewers read the fix. The first found nothing. The second showed that both host-key tests proved less than their
names claim: No means no connection was checked, but not that nothing had been trusted, and a program that said No and
then logged in anyway would have passed; and "is remembered" only checked that some file existed. No now proves the
remembered file is absent and that not even this run trusts the key, and Remember It proves this server's own key stands
where every connection reads it. Both were proved by answering wrongly on purpose and watching them fail.

Still open: the suite on Windows. The settings-folder cause is not a Linux thing — there those folders stood inside
`tmp_path` too — so some of the roughly 220 failures measured on 0.0.54 are gone with this version; how many is unknown
until the suite is measured there again, which is the next step. `tests/test_transfers.py` still hangs there and ends the
whole run, because on Windows the twenty-second limit has no alarm to fire. And the terminal is still `konsole`, so it
stays greyed on Windows until the owner decides what should open there instead.

## 0.0.56 (2026-11-15): the open problems of 0.0.55, and two faults Windows showed

A test that takes too long is now stopped on both computers. Windows has no alarm to fire, so one hanging test let
`faulthandler` end the whole run and hide every result after it, which is why the suite there had to be measured file by
file at all. A watchdog now prints where every thread waits and raises in the thread the test runs in, so one test fails
and the run goes on. A reviewer found that cancelling the watchdog was not enough: a stop set while the test was already
ending could land in the next test, and the window is exactly as long as the stack dump takes. The watchdog is now waited
for before the pending stop is cleared. The same reviewer found that moving `faulthandler_timeout` to 60 had quietly cost
both computers the stack dump at 20 seconds and had not bought a last resort at all, because pytest only ends the run
when `faulthandler_exit_on_timeout` says so. Both are now right: the stop prints where it waited on either computer, and
the 60-second dump really ends a run that nothing else can stop.

The terminal opens on Windows (D-108). It is `ssh` in a console window of its own, with no `cmd`, Windows Terminal or
PowerShell in between: each of those would re-read the command meant for the server's own shell, which holds spaces,
quotes and a semicolon, and the person would land in the wrong folder or in a second tab. A connection's colour is
konsole's, through a colour scheme file; the console of Windows takes none, and nothing claims otherwise.

Two faults the program really had, both found by running the suite on Windows rather than by reading it. `_tidy_converted`
removes converted upload copies left behind by a Chrono FTP that ended unexpectedly, and asked whether their maker still
ran with `os.kill(number, 0)`. On Windows `os.kill` does not ask: it ends the process, whatever signal it is given. A
leftover file carrying another process's number would have ended that process. It now asks through
`platforms.process_runs`, which on Windows opens the process with the one right that allows asking and never allows
ending. A test proves a live child is still running after being asked about, and another proves the asking goes through
that one place and that no signal is ever sent. And a move removes its source only once the copy is on the disk, which
`durable` made sure of by flushing a handle that may only read. Windows flushes only a handle that may write. Every such
transfer failed there. The first fix opened the file to write on both computers, and a reviewer showed that this broke a
file nobody may write on Linux, which rsync's own copies and every replaced read-only file are: the move would have been
refused for a reason that is not there. How a file is flushed is now asked of `platforms`, which answers per computer, and
a test with a read-only file guards the Linux side.

Both the fix and its own first version were proved by breaking them on purpose and watching the matching test fail.

The Windows suite was measured again, twice. The settings-folder cause of 0.0.55 was worth about ten of the 220, not a
large share: that correction is in `STATUS.md`. This version fixes 34 more in the fourteen files it touched, 109 failing
there before and 75 after. About 190 still fail, and they now have causes instead of a count: tests that give the local
side a POSIX path, where the program is right and the expectation is not; tests that need what only a POSIX computer has,
which the markers `posix_rights` and `posix_shell` exist for; and the stand-in server answering as the computer it runs on
rather than as the POSIX server it stands in for. The transfer suites hold most of what is left.

Still open: those 190, and the terminal's console closing on a login that fails at once, so the
person sees only a flash.

## 0.0.57 (2026-11-29): the whole suite green on Windows, the terminal kept open, several connections at once

The whole suite ran on Windows in one go for the first time: 2467 passed, 243 skipped with their reasons, 0 failed, where
about 190 failed in 0.0.56. `tests/test_transfers.py`, which hung there before, turned out to fail only where it needs rsync
or POSIX rights. Most failures were tests that asked for the other computer's answer: a local path written the POSIX way, a
home folder set under the one name Linux reads it by, a file written with `\n` that Windows writes as `\r\n`, a helper
process watched with `select`, which Windows allows only on sockets. What needs POSIX rights, a POSIX shell, a symbolic link
or a name Windows can't hold now skips there with that reason. The fake SFTP server answered as the Windows computer it runs
on instead of as the POSIX server it stands in for: it could not flush a file, tell its free space or find the file
check-file asked about. It now answers those as a POSIX server does.

Three real faults of the program on Windows went, each found by a probe on that computer before it was changed. The left
side took the folder tree's own spelling of a folder (Windows does not tell `rob` from `Rob`) for another folder, moved to
it and added a false step to its history. The home folder came from two places, Qt's and Python's, and only Python's
follows the person's profile setting; there is one now. A part file's note was kept under one spelling and looked up under
another, so it was not found; its key no longer depends on case on Windows, and is unchanged on Linux.

The terminal stays open when ssh ends with its own error (D-109), on both computers, under a small part of Chrono FTP that
starts ssh from a list of words. The connections window selects several connections, and every action of its right-click
menu acts on all of them (D-110). The project reaches the Windows twin through the private `push-to-development.sh`.

Three review rounds of two reviewers each: round 1 found one message box per copy where a password store does not answer
(now one), round 2 found the terminal's line untrue for a session that was cut off (now true for both), round 3 found
nothing real.

Still open: one load-sensitive Linux test with its cause found but not fixed, one that did not fail again, and one that
failed once and is outside this work (`STATUS.md`); an rsync installed on Windows would get that computer's paths.

## 0.0.58 (2026-11-29): a login that ends after the server answered

Under load, a test of the SSH login sometimes read "The server could not be reached. Please check the host and the port."
The cause was in the program, not the test: every error after the start of a login reached the last catch-all and was
told as an unreachable server, also when the server had answered and then ended the connection. That sends the person to
check the host and the port, the two things that are right. Over SSH the program now knows whether the server's greeting
arrived, and over FTP whether its 220 did; a server that answered gets its own reason, that it stopped answering, or that it
ended the connection without saying why, with the connection's own algorithm lists named as a possibility where it names
them (D-111). A login that got through and whose file transfer service did not start says that. The test now accepts the
two outcomes that are both true, and passes under load.

Two review rounds of two reviewers each: round 1 found that a second login on the same connection read the first one's
greeting, and that a refused file transfer service would read as an ended login; both fixed with tests. Round 2 found
nothing real.

## 0.0.59 (2026-11-29): the Connection tab's margins

The owner saw the Connection tab of the connections window look unlike the tabs beside it: its labels and fields touched
the tab's edges. Its page still had `setContentsMargins(0, 0, 0, 0)` from 0.0.20, when the fields stood straight beside the
splitter and the window's own margin gave them room; 0.0.53 put them on a tab, and the line stayed. It is gone, and a test
compares the Connection tab with the tab beside it. One value removed, so no reviewers (G-9); the related tests ran on
Linux and Windows.

## 0.0.60 (2026-11-29): language support

Every text the person sees is marked with `_()`, 1,620 texts in about 95 files, and `core/language.py` gives them in the
language named in `settings.json`, loaded at the first text asked for, so module constants follow too; no file, a broken
one or a bad code gives US English. A sentence with a number is a `Plural`, through ngettext; sentences glued from pieces
(`counted()`, `was()`, "is gone"/"are gone", the delete question, the transfer heading, the overwrite question) became
whole sentences, and where two numbers decided one sentence it became two. Qt's own words load from `qtbase_<code>.qm`;
both builds carry those files. `packaging/update_translations.sh` makes `src/chrono_ftp/translations/chrono-ftp.pot`.
The reference program's name stays out of the template. Two review rounds: round 1 found a glued phrase in Properties and
the template one fix behind, both fixed; round 2 found nothing. Linux tests pass. The Windows run was stopped by the owner
as not needed for texts; the Windows setup was not built.

## 0.0.61 (2026-11-29): Settings, General

Settings, General starts with Language, Theme, UI scaling and Row height (D-113). The UI scaling follows Chrono Rename's
way, written anew in Python: `ui/scaling.py` holds a proxy style over Fusion that asks every size and drawing as at
100 % and enlarges it exactly, with the font times the scale; the sizes the program sets itself (toolbar icons, margins,
first window sizes, thumbnails, the tab bar, the menus) follow through `scaled()` and `when_scaled()`. Row height adds 7 or
14 pixels per row in every list and tree, tables through their row header. Theme, scaling and row height show at once and
Cancel puts them back. The page list of the settings window keeps its width. Windows showed that a part gets its new font
only after the waiting events, so the parts are told through a posted event after it. Eight tests in
`tests/ui/test_ui_appearance.py`; the related tests pass on Linux (342) and Windows (330, 12 skipped). One review round
of two reviewers found nothing real.

## 0.0.62 (2026-11-29): the Connection tab in a scroll area

The owner saw the Connection tab still drawn on another background than the tabs beside it. Measured: #353a3d on the
Connection tab, #23282b on the others. The SSH pages sit in a scroll area, which makes its page fill itself with the window
colour; the Connection page stood in the tab frame bare. It now uses the same scroll area (`scrolled_page`, shared from
`ui/sshoptionspages.py`), which also lets the window fit a small screen at a large UI scaling: before, its fields held it
at least 821 by 765 at 150 % and 1,091 by 1,023 at 200 %. Two tests, failing on 0.0.61; the connections window's tests
pass on Linux and Windows. No reviewers, as the owner said.

## 0.0.63 (2026-11-29): every setting at once, windows that scale

The owner found that a dialog grew with the UI scaling but never shrank back. 0.0.61 had scaled only a window's first
size; an open window grew where Qt's minimum pushed it. Ported now from Chrono Rename's `WindowSize`: a window keeps its
size at 100 %, a size the person gives it divided by the scale, and is set to that times the scale at every change, never
above 90 % of its screen; every dialog gets one in `ScaledStyle.polish`. Every setting of the settings window now takes
effect as it changes (`SettingsDialog._follow_every_change`); Cancel puts back what the window showed through `kept()`,
field by field, and after Clean Up removed the settings the standard ones stay. Two tests, failing on 0.0.62; the dialog
tests pass on Linux (510) and Windows (489, 20 skipped). Not yet: the language at once, and exact text sizes.

## 0.0.64 (2026-12-07): the new delivery workflow

The delivery scripts of the language folder replace the old ones (the owner's conversion of every project). The package files are named with hyphens (`packaging/package_linux.sh`, `packaging/chrono-ftp.iss`, `packaging/build_windows.ps1`, `packaging/PACKAGING.md`); `tests/test_owner_rules.py` reads the owner rules from their new file name. The program itself is unchanged.

## 0.0.65 (2026-12-07): windows and dialog boxes, button icons, Noto Sans, the language at once

Changelist 0.0.65, the owner's Proceed of 7 December. `ui/windowkinds.py` sorts every window as a window or a true dialog
box (`DIALOG_BOXES`): windows keep their size at 100 % and their place in `window.json`, falling back to the middle of the
main window when their screen is gone; dialog boxes get a layout of fixed size and the middle of the main window; every
title bar has only a close button. On Linux the button rows and message boxes carry Breeze icons in the colour of the text
(Chrono Mail's `STANDARD_ICONS`); Windows none. Noto Sans ships with the program and `ui/exactfont.py`, Chrono Rename's
`exact_font.cpp` ported in full, makes every 5 % step a different text size. The language: 1,326 texts fixed when their
module loaded became `N_` constants and `Later`s, translated where used (a script, then the tables by hand); and
`ui/languageswitch.py` puts what the windows show into the new language at once, Qt's own words too, keeping the fields a
sentence was filled with. Tests: `tests/ui/test_ui_windowkinds.py`, four new in `tests/ui/test_ui_language.py`, one in
`tests/test_language.py`; the offline tests pass on Linux (2,787), the related ones on Windows. One reviewer round, nothing
real. Still open: a name in a plain label that reads exactly like a text of the program changes language too.

## 0.0.66 (2026-12-07): the language switch redone

Changelist 0.0.66, the owner's "proceed release" of 7 December, after the owner's verdict on 0.0.65: built wrong, the
switch must set the texts again from `_()`, never translate what the window shows. `_()`, `ngettext` and `Plural.of` give
a `Text` that can make itself again; `ui/languageswitch.py` notes every `Text` a part is given and sets exactly those again
at a change of language; the sides' counts and the main window's actions are written again on `notifier().changed`. The
lookup of texts on screen (`asked()`, `keep_words`, `program_words`) is gone. Tests: `tests/ui/test_ui_language.py`
rewritten (names, typed text and list data never change, proven to fail on 0.0.65); the offline tests pass on Linux
(2,788), the related ones on Windows; Pyrefly 0 errors on Linux and win32. One reviewer round, nothing real.

## 1.0.67 (2026-12-07): the About window and updates

Changelist 1.0.67, the owner's "Proceed Release" of 7 December (Q133 to Q138), version 1.0.67 at the owner's word. The About
window of section 6 of the application requirements, with Chrono Mail as the example: `ui/aboutdialog.py`, its colours in
`core/colours.py`, the installed licence unwrapped (`core/appinfo.py`). Section 7: `connections/releases.py`,
`engine/updates.py`, `ui/updatewindows.py`; Check for updates on Settings > General; jeepney named as a Linux dependency;
the Windows setup installs `LICENSE` and opens Chrono FTP again after a silent update; `package-check.sh` checks the licence
and jeepney. `engine/updatecheck.py` is replaced. Tests: `tests/test_updates.py` against a fake GitHub on this computer, one
live test; `tests/ui/test_ui_about.py` rewritten. Two faults found by the tests and fixed: the half file in a folder that is
not one, and the Restart window that did not open after the install; two found by the reviewers and fixed: a late
progress on a closed Update available window, and a half file left behind when Chrono FTP closed during a download.
`LICENSE` is kept as the owner left it, without hard line breaks (Q139). Still open: a real update from one release to the next
can be tried only once a release newer than 1.0.67 exists.

## 1.0.68 (2026-12-07): windows open where they were left

Changelist 1.0.68, the owner's "proceed release". The owner saw the About window open 20 to 30 pixels higher each time. Every
other Chrono program keeps a window's place with Qt's `saveGeometry()` and `restoreGeometry()`; `ui/windowkinds.py` kept only
the corner of the frame and put it back with `move()`. Now it keeps Qt's geometry beside the size at 100 %, still reads the
form of before, and opens a window whose saved screen is gone centred. Tests in `tests/ui/test_ui_windowkinds.py`; the
climbing itself needs a window manager, so the owner checks it on the desktop.

## 1.0.69 (2026-12-07): Restart restarts

The owner: Restart, the last step of an update, did not restart. Cause: `sys.executable` in a Nuitka standalone program names a
Python beside the program that is not there. `engine/updates.restart()` now starts `/usr/bin/chrono-ftp`. Test in
`tests/test_updates.py`, proven to fail on 1.0.68. Still open: `engine/hold.py` starts the program the same way.

## 1.0.70 (2026-12-08): a release to test Restart

The owner's word: "BUMP VERSION TO 1.0.70 AND RELEASE". No change to the program: a version newer than 1.0.69, to try the update
from 1.0.69, whose Restart starts the installed program.

## 1.0.71 (2026-12-08): The application icon from art/

Chrono FTP showed and shipped an older icon than `art/chrono-ftp.svg`. Now `art/chrono-ftp.svg` is in git and every build makes the package's copy and the Windows icon from it (`packaging/package_linux.sh`, `packaging/build_windows.ps1` with `packaging/make_windows_icon.py`); the stored copy and `.ico` left git (kept on disk); from the source the program takes the art file itself (G-51, the owner, 8 December 2026).

## 1.0.72 (2026-12-11): FTP and server details (block FL)

The owner's changelist of 11 December 2026 (Q143 to Q147). New: `core/serveroptions.py`, `connections/ftplisting.py`, `ui/serveroptionspages.py`; changed: the FTP and SSH connections, the queue, the tabs, Settings. Encryption None, Implicit or Explicit TLS with the question when a server has no TLS (D-118); every FTP option of the reference program; keepalives; reconnecting during a transfer and when idle; the time difference; UTF-8 for names; links (D-119). Tests: `tests/test_server_options.py`, `tests/ui/test_ui_serveroptions.py`, three in `tests/test_transfer_queue.py`. Eight reviewer rounds, the last with nothing real found; round 1 found five real faults (the reconnect limit counted from the first loss, the time difference never looked for again after a folder without files, a passphrase asked on the terminal, the year of a LIST date with a large time difference, TLS versions in the wrong order), all fixed with tests; round 2 found four more (the limit counted from real progress, the text when no active port is free, a link back up walked on FTP, a passing refusal of CWD), all fixed with tests; round 3: only a login that a later try may get through is tried again (NotReached), and an active port range upside down is told; round 4: LIST -a is not decided by an empty folder, and an active-mode port whose last connection is still closing is taken again; round 5: a broken FTP data connection reconnects as a lost one does, and port 990 follows a change of protocol; round 6: two folders that link to each other are walked once; round 7: a broken data connection is retried only after it got further, and a loss found by an action of the person reconnects by itself as well. Not tried against a real server: Implicit TLS, active mode and a client certificate.

## 1.0.73 (2026-12-12): the owner's answers on FL

Q149: the FTP page stays greyed on SFTP. Q150: keepalive Off on FTP still checks with a NOOP every 30 seconds (`FtpConnection.keep_alive`). Q151: MLSD listings resolve links with CWD (`FtpConnection.list_folder_all`). Tests in `tests/test_server_options.py`, proved to fail on 1.0.72. D-118 and D-119 changed.


## 1.0.74 (2026-12-12): find and edit (block FN)

The owner's changelist FN with "Proceed Release" (Q153 to Q157). FN-01: `engine/finding.py`, `ui/findwindow.py`, `run_streamed` in the SSH connection; Find leaves the actions of a shell only; `ui/searchdialog.py` and `commands.search_command` gone (D-120, D-027 changed). FN-03: `core/editors.py`, `engine/desktopapps.py`, `ui/editorsettings.py`, `ui/openwith.py`, Settings > Editors (D-121). FN-02: `engine/editing.py`, the copy's folder mirrors the server path, the end of a program Chrono FTP started ends the editing. FN-04 dropped (Q157). Tests: `tests/test_finding.py`, `tests/ui/test_ui_find.py`, proved to fail on 1.0.73; `tests/test_engine.py`, `tests/ui/test_ui_program.py` and `tests/ui/test_ui_sessions.py` follow the change. An MLSD link now keeps its target, so the walk sees a link back up.

## 1.0.75 (2026-12-12): shell tools and keeping a folder up to date (block FO)

The owner's changelist FO with "Proceed"; open questions answered by the reference program's way (Q158 to Q164). FO-01 needs nothing new. FO-02 and FO-03: `ui/consolewindow.py`, `ui/windowcommands.py`, `console_command` in `engine/terminal.py`; Console on the toolbar and the command line under the sides (D-122). FO-04: `core/customcommands.py`, `ui/commandsettings.py`, Settings > Commands, Commands on the toolbar and in both right-click menus (D-122). FO-05: the commands after login and the recycle folder on the page Server, `recycle` and `run_login_commands` in `connections/base.py` (D-123). FO-06: `engine/keeping.py`, `ui/keeper.py`, `ui/windowkeeping.py` (D-124). D-027 now names the console, the command line and the server's custom commands. Found while building: Qt's folder watch does not report a file changed in place, so every file is watched too. Tests: `tests/test_shell_tools.py`, `tests/ui/test_ui_shell_tools.py`, proved to fail on 1.0.74; `tests/test_server_options.py` and `tests/ui/test_ui_program.py` follow the change; the tests that need the fake server's shell skip on Windows, as the find tests do. Five reviewer rounds, the last with nothing real found: round 1 found four faults (an unreadable folder taken as everything deleted, a command typed below lost while the console runs, a console whose folder is gone moving home, a refused watch shown as running), round 2 two (a change during a reconnect lost, a mixed delete question), round 3 one (a local command waiting for input) and a hover text, round 4 one (a folder turned into a file left stale); all fixed with tests. The Windows twin then showed that Qt there keeps a gone path among its watched ones, so a gone path is taken off the watcher; round 6 reviewed that fix.

## 1.0.76 (2026-12-23): a narrow window, the tabs and the icons in the lists

The owner's changelist with "Proceed Release" (Q165 to Q168). `ui/toprow.py` places the top row and decides who gives way; `ui/tabbar.py` keeps the active tab whole and cuts the others off; `ui/toolbars.py` can show only the icons without a change of the choices (D-125). `ui/rowicons.py` draws the icons of the lists and trees in the colour of their row's text (D-126). Found while building: the tree of this computer had the white folders too, and the arrow at the end of a toolbar was black on the dark look; both fixed. Tests: `tests/ui/test_ui_toprow.py`, `tests/ui/test_ui_rowicons.py`, proved to fail on 1.0.75. `test_a_hidden_queue_gives_all_the_height_to_the_lists` failed since the command line of 1.0.75 and knows it now. The Windows build took asyncssh 2.25.0, released since 1.0.75, and did not start: it loads its parts by name, which Nuitka does not see. With 2.25.0 a host key type that is not trusted yet also ends in a wrong error instead of the question (`tests/test_ssh_login.py`), so asyncssh stays below 2.25 until Chrono FTP is made ready for it.

## 1.0.77 (2026-12-23): the buttons beside the tabs

The owner's changelist with "Proceed Release" (Q169, Q170, Q172). `ui/toprow.py` takes the texts off New Tab and All Tabs together with the toolbar's; `ui/tabbar.py` cuts the active tab's name off only in a window too narrow for it, and its smallest width no longer depends on a name; `ui/icons.py` draws an icon with a triangle beside it (D-125). Tests: `tests/ui/test_ui_toprow.py`, the new ones proved to fail on 1.0.76. Open: asyncssh stays below 2.25.

## 1.0.78 (2026-12-23): a test that got in the way of its own transfer

`tests/ui/test_ui_sessions.py::test_an_edited_file_goes_back_to_the_server_on_every_save` failed once on Windows. It read the test server's file every few milliseconds while the send replaced it; Windows refuses to replace an open file, so the send failed and Chrono FTP asked "Try again now?", which nothing answered. Holding the file open on purpose gave the same failure (a timeout and an unanswered question). The program did what it should: it kept the changes and asked. The test now waits for the end of the transfer and reads after it. Open: asyncssh stays below 2.25.

## 1.0.79 (2026-12-23): asyncssh 2.25, and old servers

The owner's changelist with "Proceed" (Q174, Q175). asyncssh 2.25 offers only host key types it has a trusted key for, so a connection that names another type was never asked about; it leaves the old form of RSA (SHA-1) out, so old servers would have stopped working; and it loads eight modules by name, so the packaged program did not start. `connections/sshlogin.py` has `LoginClient`, which checks a shown key itself where a connection names the types, and uses the old form for RSA login keys where the server shows no newer one (D-127). Both packaging scripts include all of asyncssh, and `packaging/extend/package-check.sh` checks it. Tests: the new ones in `tests/test_ssh_login.py`, proved to fail on 1.0.78 with asyncssh 2.25; the related tests pass on Linux and Windows. Not tried on a real old server: the test server stands in for one.
