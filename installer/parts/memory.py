"""Shared memory: this clone's auto-memory in the synced folder, when the person has one. A project's clone is the project
part's (--project), through the same installer/memory.py."""
from pathlib import Path

from .. import memory, synced
from ..part import Part


class Memory(Part):
    name = "Shared memory"
    order = 70
    options = (synced.SYNCED_FOLDER,)

    def on(self, run):
        return synced.chosen(run)

    def clone(self, run):
        return memory.main_checkout(Path(run.checkout.root))

    def install(self, run):
        synced.make(run)  # whether this clone shares yet or not: the folder may have lost its pin since
        memory.share(run, self.clone(run))

    def rows(self, run):
        return [synced.row(run), memory.row(run, self.clone(run)), memory.conflicts(run)]


PART = Memory()
