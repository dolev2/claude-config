"""Reading a `gh` command the same way in every guard (S-3.14, claude-config#672).

The one list of gh options that take a value lives here. The merge guards read the
options of `gh pr merge` and of a REST `gh api` call through this module:
ask_before_merge.py, block_merge_subject.py and compact_after_merge.py (through
shell_commands.py). A new gh option is added here once, and holds for all of them.
GraphQL is out of scope (S-3.14): ask_before_merge.py asks about it anyway.

The rules, as gh reads its options:
1. The value of an option is always a value, even when it looks like another option:
   in `--body --auto`, `--auto` is the body.
2. In a group of one-letter options (`-sR a/b`, `-sbx`), the letter that takes a value
   takes the rest of the group, or the next word when it is the last letter.
3. `--name=value` carries its value; `--` ends the options.
An option that takes a value but has none (the last word) is kept with no value, and
leaves the command not read to the end, so the guards take the safe side.
"""

from dataclasses import dataclass
from pathlib import PurePath

from shell_split import strip_prefixes

# One-letter options of `gh pr merge`, `gh api` and gh itself that take a value:
# -A author email, -b body, -F body file / typed field, -t subject / template,
# -R repo, -X method, -f field, -H header, -q jq, -p preview.
SHORT_OPTIONS_WITH_VALUE = frozenset("AbFtRXfHqp")
LONG_OPTIONS_WITH_VALUE = frozenset({
    "--author-email", "--body", "--body-file", "--subject", "--match-head-commit",
    "--repo", "--method", "--field", "--raw-field", "--header", "--input", "--jq",
    "--template", "--hostname", "--cache", "--preview",
})  # fmt: skip
# `gh api` options that send a field, so the method is POST unless one is set.
FIELD_OPTIONS = ("-f", "-F", "--field", "--raw-field")
# What a bool option like `--auto=false` turns off with, as gh's flag library reads it.
FALSE_VALUES = frozenset({"0", "f", "F", "false", "FALSE", "False"})


@dataclass(frozen=True)
class Arguments:
    """The words of a command split into options and free words.

    `options` holds (name, value) pairs in order: `-s` and `--squash` have None,
    `-R a/b`, `-Ra/b` and `--repo=a/b` all give ("-R" or "--repo", "a/b").
    """

    options: tuple[tuple[str, str | None], ...]
    positional: tuple[str, ...]
    is_complete: bool

    def values(self, *names: str) -> list[str]:
        """The values of the options with any of these names, in order."""
        return [
            value for name, value in self.options if name in names and value is not None
        ]

    def has(self, *names: str) -> bool:
        """True when any of these options is given, with or without a value."""
        return any(name in names for name, _ in self.options)


@dataclass(frozen=True)
class PrMerge:
    """What a `gh pr merge` command does, as every guard reads it."""

    number: int | None
    repo: str | None
    is_auto: bool
    sets_subject: bool
    is_complete: bool


def takes_next_word(word: str) -> bool:
    """True when the gh option `word` takes the next word as its value.

    `--body`, `-b` and `-sb` do; `--body=x`, `-bx` and `-sbx` do not.
    """
    if word.startswith("--"):
        return word in LONG_OPTIONS_WITH_VALUE
    if not word.startswith("-") or word == "-":
        return False
    for index, letter in enumerate(word[1:]):
        if letter in SHORT_OPTIONS_WITH_VALUE:
            return index == len(word) - 2
    return False


def split_options(words: list[str]) -> Arguments:
    """Split gh's words into options with their values and free words (rules above)."""
    options: list[tuple[str, str | None]] = []
    positional: list[str] = []
    index = 0
    while index < len(words):
        word = words[index]
        index += 1
        if word == "--":
            positional.extend(words[index:])
            break
        if word.startswith("--"):
            name, has_value, value = word.partition("=")
            if has_value:
                options.append((name, value))
            elif name in LONG_OPTIONS_WITH_VALUE:
                if index >= len(words):
                    options.append((name, None))
                    return Arguments(tuple(options), tuple(positional), False)
                options.append((name, words[index]))
                index += 1
            else:
                options.append((name, None))
        elif word.startswith("-") and word != "-":
            for position, letter in enumerate(word[1:], start=2):
                if letter not in SHORT_OPTIONS_WITH_VALUE:
                    options.append((f"-{letter}", None))
                elif position < len(word):
                    options.append((f"-{letter}", word[position:]))
                    break
                elif index < len(words):
                    options.append((f"-{letter}", words[index]))
                    index += 1
                else:
                    options.append((f"-{letter}", None))
                    return Arguments(tuple(options), tuple(positional), False)
        else:
            positional.append(word)
    return Arguments(tuple(options), tuple(positional), True)


def gh_words(words: list[str]) -> list[str] | None:
    """The words after `gh` (wrappers like `env` removed); None when it is not gh."""
    words = strip_prefixes(words)
    if not words or PurePath(words[0]).name.lower() not in ("gh", "gh.exe"):
        return None
    return words[1:]


def pr_merge(words: list[str]) -> PrMerge | None:
    """How every guard reads `gh [-R repo] pr merge ...`; None when it is not one.

    The number is set only for one free word that is a number (not a branch or URL).
    `--auto` counts only as an option, never as the value of `--body`, and
    `--auto=false` is a merge now.
    """
    after_gh = gh_words(words)
    if after_gh is None:
        return None
    arguments = split_options(after_gh)
    if list(arguments.positional[:2]) != ["pr", "merge"]:
        return None
    targets = arguments.positional[2:]
    number = int(targets[0]) if len(targets) == 1 and targets[0].isdigit() else None
    repos = arguments.values("-R", "--repo")
    return PrMerge(
        number=number,
        repo=repos[-1] if repos else None,
        is_auto=any(
            name == "--auto" and value not in FALSE_VALUES
            for name, value in arguments.options
        ),
        sets_subject=arguments.has("-t", "--subject"),
        is_complete=arguments.is_complete,
    )
