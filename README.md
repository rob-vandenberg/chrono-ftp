# Chrono FTP

Chrono FTP is a free program for Linux that moves files between your computer and your servers.

Your own computer is always on the left and the server is always on the right. Every connection has a colour of its own, and that colour is on its tab and on the right side of the window, so a glance tells you which server you are working on. Work on a server is done on the server: changing the owner, the group or the permissions of a whole folder tree is one command there, not thousands of little ones from here.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/window-dark.png">
  <img alt="The main window: the computer on the left, a server on the right in the green of its connection, two tabs for two servers" src="docs/images/window-light.png">
</picture>

Chrono FTP comes in a dark and a light look, and it can simply follow your desktop. Every picture on this page is the real window, in both looks; which one you see here follows the theme you read GitHub in.

## Where it stands

Chrono FTP works and is used, but it is young: version 0.0.50, and nothing has been put on the release page yet. A `.deb` and an `.rpm` can be built from `packaging/` and have been installed and started in a bare Ubuntu and a bare Fedora; the first published installer waits for a milestone version. Until then you run it from the source, as below.

It talks to servers over SFTP (SSH) and FTP, with `rsync` over SSH where that is faster. What a connection cannot do is greyed out with the reason in its hover text, so nothing fails halfway.

## What it does

### Connections you can tell apart

Keep as many connections as you like, in folders, each with its own colour, its own starting folders and a note in your own words. Chrono FTP can read the SSH settings of your own computer (`~/.ssh/config`) and offer every server in them, and it trusts the host keys you already trust. Nothing in your SSH setup is ever changed.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/connections-dark.png">
  <img alt="The connection list: connections in folders, each with its colour, and the fields of the selected one" src="docs/images/connections-light.png">
</picture>

Each connection opens in a tab. A tab keeps its own folder on both sides, can be dragged to another place, renamed, duplicated and reconnected, and a set of tabs can be kept as a workspace.

### A queue you can steer

Every transfer goes through the queue: start, pause, stop and retry what you like, see the progress, the speed and the time left per item, and set a speed limit for everything or for one item alone, so a big upload never takes all of your bandwidth.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/queue-dark.png">
  <img alt="The queue under the two sides: three uploads, two running with their progress, speed and time left" src="docs/images/queue-light.png">
</picture>

### Synchronize, and see it before it happens

Compare a folder here with a folder there, in either direction or both ways, by date, by size or by content. You get the whole list of what will happen before anything happens: every file, what it will do and why, each with a tick you can take off. Nothing moves until you press Start.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/synchronize-dark.png">
  <img alt="The Synchronize window: what will happen to each file, with the sizes and dates on both sides and the reason" src="docs/images/synchronize-light.png">
</picture>

### Owner, group and permissions, safely

Properties shows what a file or folder is and lets you change the owner, the group and the permissions, for one file or for everything inside a folder. A recursive change is one command on the server, not one request per file, and Chrono FTP shows you that exact command and waits for your yes before it runs.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/properties-dark.png">
  <img alt="Properties: owner, group and the permission ticks, with the choice to act on everything inside the folder" src="docs/images/properties-light.png">
</picture>

### And the everyday things

1. Drag and drop between the sides, from your file manager, and onto a tab.
2. Edit a file on the server in your own editor; it goes back when you save.
3. Search for files on the server, and open a terminal in the folder you are looking at.
4. Filters and masks by name, path, size and date, with transfer presets you can name.
5. Checksums, folder sizes, file colours by mask, and thumbnails of pictures.
6. Keys for everything, in two sets: classic two-pane keys or file manager keys.

### The look is yours

Dark, light, or the same as your desktop — and when you change your desktop while Chrono FTP is open, it turns with it. The colours you give a connection and the colours of your file rules stay exactly as you chose them in both looks.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/settings-dark.png">
  <img alt="The General page of Settings, with the choice of look" src="docs/images/settings-light.png">
</picture>

## Running it from the source

You need Linux, Python 3.14 or newer, and `git`.

Where your `python3` is older than 3.14, install a 3.14 the way your distribution offers and write that interpreter (`python3.14`) in place of `python3` in the third line below. If your distribution has no 3.14 at all, this way in is closed for now, and the installers are the way in once they are published. Some distributions keep the `venv` module in a package of its own; if the third line stops with a message naming a package, that package is what is missing.

```bash
git clone https://github.com/rob-vandenberg/chrono-ftp.git
cd chrono-ftp
python3 -m venv .venv
.venv/bin/pip install -e .
.venv/bin/chrono-ftp
```

Qt comes with the dependencies, but it uses system libraries of its own that a bare system may not have. The ones the installers ask for are in `packaging/nfpm.yaml`: as package names for the `.deb`, and mostly as the library files themselves for the `.rpm`. If the window does not come up and the error names `xcb`, one of those libraries is a likely cause; `libxcb-cursor.so.0` is the one to look for first, the package `libxcb-cursor0` on Debian and Ubuntu and elsewhere whichever package holds that file.

Chrono FTP uses `rsync` and an SSH client where they are installed.

Your passwords go to the credential store of your desktop (through `keyring`, so GNOME Keyring, KWallet or another Secret Service), never into a file of Chrono FTP; where there is no such store, Chrono FTP says so plainly ("The password store is not available right now, so the password was not stored.") instead of writing the password anywhere else. TLS and host key checking are on; you can switch them off for a connection, but the program never does that for you.

To build the installers yourself, see [`packaging/PACKAGING.md`](packaging/PACKAGING.md).

## Taking part

Issues and ideas are welcome on the [issue page](https://github.com/rob-vandenberg/chrono-ftp/issues). Before you send a change, read [`CONTRIBUTING.md`](CONTRIBUTING.md) and the rules it points to in [`AGENTS.md`](AGENTS.md): Python 3.14 with full type annotations and a type check that must stay clean, tests with every change, and no module that reaches above its layer.

## License

GNU Affero General Public License v3.0 only. See [`LICENSE`](LICENSE).

The icons are Breeze icons, LGPL-3.0-or-later; their licence is with them in `src/chrono_ftp/ui/resources/icons/`.
