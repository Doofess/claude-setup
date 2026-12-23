"""What the installer puts on a PC, one module for each part, holding it as PART (a Part from part.py). cli.py finds the
modules here by itself, so a new part is a new file and edits no list. What two parts share is a module of
installer/, not one here, and no part imports another: a test runs a part without the rest."""
