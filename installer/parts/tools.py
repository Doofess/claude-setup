"""The tools every PC has: the GitHub CLI, PowerShell 7 and ruff, which the builders' edit check runs."""
from .. import releases, tools
from ..part import Part
from ..tools import Apt, Homebrew, Release, Tool, Winget

TOOLS = (
    Tool("GitHub CLI", "gh",
         windows=Winget("GitHub.cli", ("ProgramFiles", "GitHub CLI"), asks=True),
         macos=Homebrew("gh"),
         # Its vendor's, as the distributions' own is old: https://github.com/cli/cli/blob/trunk/docs/install_linux.md
         linux=Apt("gh",
                   'wget -nv -O "$new/github-cli.gpg" https://cli.github.com/packages/githubcli-archive-keyring.gpg',
                   'sudo install -D -m 644 "$new/github-cli.gpg" /etc/apt/keyrings/githubcli-archive-keyring.gpg',
                   'echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/githubcli-archive-keyring'
                   '.gpg] https://cli.github.com/packages stable main" | '
                   "sudo tee /etc/apt/sources.list.d/github-cli.list > /dev/null")),
    # winget brings it as a program of the Store's kind or as an ordinary one, by the PC.
    Tool("PowerShell 7", "pwsh",
         windows=Winget("Microsoft.PowerShell", ("LOCALAPPDATA", "Microsoft/WindowsApps"),
                        ("ProgramFiles", "PowerShell/7"), asks=True),
         macos=Homebrew("powershell"),
         # https://learn.microsoft.com/powershell/scripting/install/install-ubuntu, and install-debian beside it
         linux=Apt("powershell",
                   'wget -nv -O "$new/microsoft.deb" https://packages.microsoft.com/config/%(ID)s/%(VERSION_ID)s/'
                   "packages-microsoft-prod.deb",
                   'sudo dpkg -i "$new/microsoft.deb"',
                   lacks=("ubuntu", "aarch64",
                          "https://learn.microsoft.com/powershell/scripting/install/install-ubuntu"))),
    # winget links it in Links where Windows lets it make a link, and else leaves it in the package's own folder.
    Tool("ruff", "ruff",
         windows=Winget("astral-sh.ruff", ("LOCALAPPDATA", "Microsoft/WinGet/Links"),
                        ("LOCALAPPDATA", "Microsoft/WinGet/Packages/astral-sh.ruff_*")),
         macos=Homebrew("ruff"),
         linux=Release(releases.RUFF)),  # no Ubuntu and no released Debian has a package of it
)


class Tools(Part):
    name = "Tools"
    order = 35  # before the parts that call them: the lead command's rows look for pwsh, and the wiki needs gh

    def install(self, run):
        tools.install(run, self, TOOLS)

    def rows(self, run):
        return tools.rows(run, TOOLS)


PART = Tools()
