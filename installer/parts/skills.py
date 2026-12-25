"""The global skills: each folder of skills/ with a SKILL.md, and the lead plugin's pre-merge-review until its user-level
copy retires (#299), in ~/.claude/skills. Another skill there, or another file in one of these, is the person's."""
from ..part import Part
from ..report import FAIL, OK, Row
from ..run import MISSING, SAME

GATE = "pre-merge-review"


class Skills(Part):
    name = "Global skills"
    order = 20
    old_installer = True

    def files(self, run):
        found = run.checkout.files("skills")
        found.update({"%s/%s" % (GATE, path): data
                      for path, data in run.checkout.files("plugins/lead/skills/" + GATE).items()})
        # Why only a folder with a SKILL.md: Claude Code loads no other, so the rest would be litter on the PC.
        return {run.claude / "skills" / path: data for path, data in found.items()
                if path.split("/")[0] + "/SKILL.md" in found}

    def roots(self, run):
        return (run.claude / "skills",)

    def rows(self, run):
        skills, folder = {}, run.claude / "skills"
        for path, data in run.files(self).items():
            name, _, file = path.relative_to(folder).as_posix().partition("/")
            skills.setdefault(name, {})[file] = run.compare(path, data)
        said = []
        for name, files in sorted(skills.items()):
            off = sorted(file for file, state in files.items() if state != SAME)
            if set(files.values()) == {MISSING}:
                said.append(name + " missing")
            elif off:
                said.append("%s differs (%s)" % (name, ", ".join(off)))
        gate = (folder / GATE / "gate.py").is_file()
        return [Row("Global skills", "each skill's files the same in ~/.claude/skills",
                    "; ".join(said) or "same", FAIL if said else OK),
                Row("Pre-merge gate", "~/.claude/skills/pre-merge-review/gate.py", "present" if gate else "missing",
                    OK if gate else FAIL)]


PART = Skills()
