"""kit_apps: how Kit's commands reach the calendar and the mail (1.9.0), in one place. Each had its own copy of these until then.

  calendar_command(kit)   kitcal as the start of a command, or None when it isn't installed
  mail_command(kit)       kitmail, the same way
  command_words(raw)      a command line from the settings, split the way this system's shell would

kitcal and kitmail are found on PATH (kitcal.cmd on Windows), else where the installer puts them: ~/.local/bin on macOS; on Windows
the command shims in .install\\platform\\windows\\bin, or the Python files themselves. Standard library only.
"""
import os
import pathlib
import shlex
import shutil
import sys


def _tool(name, kit, folder):
    exe = shutil.which(name)
    if exe:
        return [sys.executable, exe] if exe.endswith(".py") else [exe]
    kit = pathlib.Path(kit)
    if os.name == "nt":
        win = kit / ".install" / "platform" / "windows"
        if (win / "bin" / f"{name}.cmd").exists():
            return [str(win / "bin" / f"{name}.cmd")]
        if (win / folder / f"{name}.py").exists():
            return [sys.executable, str(win / folder / f"{name}.py")]
        return None
    mac = pathlib.Path.home() / ".local/bin" / name
    return [str(mac)] if mac.exists() else None


def calendar_command(kit):
    return _tool("kitcal", kit, "calendar")


def mail_command(kit):
    got = _tool("kitmail", kit, "mail")
    script = pathlib.Path(kit) / ".install/platform/mac/mail/kitmail"
    return got or (["/bin/zsh", str(script)] if os.name != "nt" and script.exists() else None)


def command_words(cmd):
    """A configured command line as its words. On Windows, shlex's POSIX mode would drop the backslashes in
    paths, so it splits in Windows mode (and takes the quotes off), and finds a bare command such as kitcal
    through PATHEXT (kitcal.cmd), which starting it directly wouldn't."""
    if os.name != "nt":
        return [os.path.expanduser(p) for p in shlex.split(cmd)]
    words = [w[1:-1] if len(w) > 1 and w[0] == w[-1] and w[0] in "\"'" else w for w in shlex.split(cmd, posix=False)]
    words = [os.path.expanduser(w) for w in words]
    if words and not os.path.dirname(words[0]):
        words[0] = shutil.which(words[0]) or words[0]
    return words
