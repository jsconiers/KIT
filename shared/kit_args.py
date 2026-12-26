"""kit_args: what a command takes from its command line, in one place (1.9.7).

Some forty commands each had their own copy of opt, and fourteen of flag, the same to the letter. They take them from here now, each
with its own kind of error, so what a command says when an option has no value is what it always said.

  taking(error, dashed=True)     opt(argv, name, default=None) for a command: the value after NAME, taken out of ARGV with it. ERROR is
                                 raised when NAME is the last word. DASHED: a value may begin with --, as those copies allowed;
                                 kit_desk's own opt refuses one, since it's most often the next option and the value was forgotten
  flag(argv, name)               True when NAME was given, however many times, and it's taken out
  many(opt, argv, name)          every value NAME was given with, in order

Nothing here reads a file or the clock. Standard library only.
"""


def taking(error, dashed=True):
    def opt(argv, name, default=None):
        if name not in argv:
            return default
        i = argv.index(name)
        if i + 1 >= len(argv) or not dashed and argv[i + 1].startswith("--"):
            raise error(f"{name} needs a value")
        v = argv[i + 1]
        del argv[i:i + 2]
        return v
    return opt


def flag(argv, name):
    had = name in argv
    while name in argv:
        argv.remove(name)
    return had


def many(opt, argv, name):
    out = []
    while name in argv:
        out.append(opt(argv, name))
    return out
