"""The installer behind install.py (spec #512): standard library only, Python 3.11 or later, one module per concern.

What it installs is in parts/, one module each, which cli.py finds by itself; part.py says what a part can have. The
rest is what every part shares: cli.py (the order of a run), run.py (what a part gets in hand), checkout.py (this clone
and its commit's files), options.py (a choice of the person's: its question, flags and values), config.py (what the
person chose for this PC), state.py (what the setup wrote on it), jsonfile.py (how those two are read, and Claude Code's
own JSON files), report.py (the output and the table), identity.py (a clone's commit identity, set and checked),
commands.py (the programs it calls), tools.py (how a program the setup needs gets on the PC), releases.py (the vendors'
releases it may take one from), plugins.py (Claude Code's plugins, for the parts that install one), marketplace.py (where
a project's come from), projects.py (the projects the person named, and what each one's settings turn on), pinned.py (a
plugin held at the commit that was read), designer.py (the choice of the designer, and its tools' folder), wiki.py
(which repository a clone is of) and jsonc.py (another program's settings file, which may hold comments, changed in
place). For what the PCs share: synced.py (the synced folder), onedrive.py (what is that one service's alone) and
memory.py (one clone's auto-memory there).
"""
