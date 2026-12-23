"""What installer/parts/designer.py needs of a scratch PC (tests/installer_harness.py): a GitHub with logo-design's
repository on it, whose second commit of three stands in for the one the real installer is pinned to."""
import installer_plugin_cli

# The commit whose scripts were read before it was let in (2026-12-04). A new one needs a read of its own first.
PIN = "e9eaddc07895575253d6663320354a708f53e955"
URL = "https://github.com/kaankiziltug/logo-design-skill"
MARKETPLACE = '{"name": "logo-design-skill", "plugins": [{"name": "logo-design", "source": "./"}]}\n'


def github(pc):
    return pc.folder / "github/kaankiziltug/logo-design-skill"


def pin(pc):
    """The commit the PC's installer is pinned to."""
    return pc.git("rev-parse", "main~1", at=github(pc))


def repin(pc, to):
    """Have the PC's installer be one pinned to another commit."""
    module = pc.clone / "installer/parts/designer.py"
    text = module.read_text("utf-8")
    held = [sha for sha in (PIN, *pc.git("rev-list", "main", at=github(pc)).split()) if sha in text]
    assert len(held) == 1 and text.count(held[0]) == 1, "the pin of %s is not the one read, %s" % (module, PIN)
    module.write_text(text.replace(held[0], to), "utf-8")


def prepare(pc):
    pc.choose(designer=True, syncedFolder=str(pc.home / "Synced"))
    installer_plugin_cli.answer(pc)
    pc.put(".claude-plugin/marketplace.json", MARKETPLACE, under=github(pc))
    pc.git("init", "-q", "-b", "main", at=github(pc))
    for text in ("first", "read", "newest"):
        pc.put("skills/logo-design/SKILL.md", text + "\n", under=github(pc))
        pc.commit(at=github(pc))
    # Not in ~/.gitconfig, which is another part's to write.
    pc.env.update(GIT_CONFIG_COUNT="1", GIT_CONFIG_KEY_0="url.%s.insteadOf" % github(pc).as_posix(), GIT_CONFIG_VALUE_0=URL)
    repin(pc, pin(pc))
