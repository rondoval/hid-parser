# SPDX-License-Identifier: MPL-2.0
"""The code rules that can be checked: licence headers, comments, kernel-doc, complexity, the
one source list, and that the library needs nothing from outside itself."""
import importlib.util
import re
import subprocess
import sys

import pytest

from support import BUILD, INCLUDES, ROOT, sources, warnings

C_FILES = sorted([*ROOT.glob("src/*.[ch]"), *ROOT.glob("include/**/*.h"), *ROOT.glob("tests/*.c"),
                  *ROOT.glob("tests/include/**/*.h")])
C_SOURCES = [path for path in C_FILES if path.suffix == ".c"]
OTHER_FILES = sorted([*ROOT.glob("tests/*.py"), ROOT / "tests" / "run.sh", ROOT / "sources.cmake"])
COMPLEXITY_LIMIT = 9
DEFINITION = re.compile(r"^(?P<head>[A-Za-z_][^\n;{}()#]*?\b(?P<name>\w+))\((?P<parameters>[^;{}]*?)\)\n\{", re.M)
relative = lambda path: str(path.relative_to(ROOT))


def strip_literals(text):
    """C text without its string and character literals."""
    return re.sub(r'"(\\.|[^"\\\n])*"|\'(\\.|[^\'\\\n])*\'', '""', text)


def test_files_found():
    assert len(C_SOURCES) >= 5 and len(C_FILES) >= 9


@pytest.mark.parametrize("path", C_FILES, ids=relative)
def test_c_licence_header(path):
    assert path.read_text().startswith("/* SPDX-License-Identifier: MPL-2.0 */\n")


@pytest.mark.parametrize("path", OTHER_FILES, ids=relative)
def test_other_licence_header(path):
    assert "# SPDX-License-Identifier: MPL-2.0\n" in path.read_text()[:60]


def test_licence_file():
    assert (ROOT / "LICENSE").read_text().startswith("Mozilla Public License Version 2.0")


@pytest.mark.parametrize("path", C_FILES, ids=relative)
def test_c_style(path):
    """Block comments only, spaces only, braces on their own line."""
    text = path.read_text()
    assert "\t" not in text
    assert "//" not in strip_literals(text), "a // comment"
    for number, line in enumerate(text.splitlines(), 1):
        assert line == line.rstrip(), f"trailing blank in line {number}"
        if re.match(r"\s*(if|for|while|switch|else)\b.*\{\s*$", line) or re.match(r"^\w.*\)\s*\{\s*$", line):
            raise AssertionError(f"brace not on its own line in line {number}: {line}")


def parameter_names(parameters):
    """The names of a definition's parameters."""
    if parameters.strip() in ("", "void"):
        return []
    names = []
    for parameter in parameters.split(","):
        pointer = re.search(r"\(\*(\w+)\)", parameter)
        names.append(pointer.group(1) if pointer else re.findall(r"\w+", parameter)[-1])
    return names


@pytest.mark.parametrize("path", C_SOURCES, ids=relative)
def test_kernel_doc(path):
    """Every function has a kernel-doc comment right above it, naming it, each of its
    parameters and, unless it returns nothing, what it returns."""
    text = path.read_text()
    found = 0
    for match in DEFINITION.finditer(text):
        name = match.group("name")
        if name in ("if", "for", "while", "switch"):
            continue
        found += 1
        before = text[:match.start()]
        start = before.rfind("/**\n")
        assert start >= 0 and before.endswith(" */\n"), f"{name}() has no kernel-doc"
        comment = before[start:]
        assert comment.count("*/") == 1, f"{name}(): the comment above is not its own"
        assert comment.startswith(f"/**\n * {name}() - "), f"{name}(): the kernel-doc does not name it"
        for parameter in parameter_names(match.group("parameters")):
            assert f"\n * @{parameter}: " in comment, f"{name}(): @{parameter} is not described"
        declared = len(re.findall(r"\n \* @\w+: ", comment))
        assert declared == len(parameter_names(match.group("parameters"))), f"{name}(): a stray @parameter"
        returns_nothing = re.search(r"\bvoid\s+\**$", match.group("head")[:-len(name)]) and "*" not in \
            match.group("head")[:-len(name)].rsplit("void", 1)[1]
        assert returns_nothing or "\n * Return: " in comment, f"{name}(): no Return:"
    # every body's opening brace at the start of a line belongs to a definition found above
    bodies = len(re.findall(r"^\{", text, re.M))
    others = len(re.findall(r"^(struct|enum|union) \w+( : \w+)?\n\{", text, re.M))
    assert found == bodies - others and found > 0


@pytest.mark.parametrize("path", [p for p in C_FILES if p.suffix == ".h"], ids=relative)
def test_struct_fields_are_commented(path):
    check_struct_comments(path)


@pytest.mark.parametrize("path", C_SOURCES, ids=relative)
def test_struct_fields_are_commented_in_sources(path):
    check_struct_comments(path)


def check_struct_comments(path):
    """Every field of a struct and every value of an enum has a comment behind it."""
    text = path.read_text()
    for match in re.finditer(r"^(?:struct|enum) \w+(?: : \w+)?\n\{\n(.*?)^\}", text, re.M | re.S):
        for line in match.group(1).splitlines():
            if line.strip() and not line.strip().startswith(("/*", "*")):
                assert "/*" in line, f"{path.name}: no comment on: {line.strip()}"


def test_enums_have_a_fixed_type():
    for path in C_FILES:
        for match in re.finditer(r"^enum (\w+)([^\n;()]*)\n\{", path.read_text(), re.M):
            assert re.match(r" : (UBYTE|UWORD|ULONG)$", match.group(2)), f"{path.name}: enum {match.group(1)}"


def test_complexity():
    """Every function stays below a cyclomatic complexity of 10."""
    if importlib.util.find_spec("lizard") is None:
        pytest.skip("lizard is not installed (pip install lizard)")
    done = subprocess.run([sys.executable, "-m", "lizard", "-C", str(COMPLEXITY_LIMIT), "-w", *map(str, C_SOURCES)],
                          capture_output=True, text=True)
    assert done.returncode == 0, done.stdout + done.stderr


def test_one_source_list():
    """sources.cmake names every source file, and nothing else."""
    assert sorted(sources()) == sorted(str(path) for path in ROOT.glob("src/*.c"))


@pytest.mark.parametrize("optimize", ["-O0", "-O2", "-Os", "-O3"])
def test_library_stands_alone(optimize):
    """Built freestanding, the library refers to nothing outside itself and has no writable
    data: it can go into a ROM."""
    objects = []
    for source in sources():
        target = BUILD / f"alone{optimize}-{source.rsplit('/', 1)[1]}.o"
        command = ["gcc", "-std=gnu23", "-ffreestanding", optimize, *warnings(), *INCLUDES, "-c", source, "-o", str(target)]
        done = subprocess.run(command, capture_output=True, text=True)
        assert done.returncode == 0, done.stderr
        objects.append(str(target))
    symbols = subprocess.run(["nm", "-A", *objects], capture_output=True, text=True, check=True).stdout.split("\n")
    defined = {line.split()[-1] for line in symbols if line and line.split()[-2] in "Tt"}
    undefined = {line.split()[-1] for line in symbols if line and line.split()[-2] == "U"}
    assert undefined <= defined, sorted(undefined - defined)
    writable = [line for line in symbols if line and line.split()[-2] in "DdBbCc"]
    assert writable == []
    public = {line.split()[-1] for line in symbols if line and line.split()[-2] == "T"}
    assert all(name.startswith("hid_") for name in public), sorted(public)


def test_public_functions_are_declared():
    """The header declares what the library defines, and nothing more."""
    header = (ROOT / "include" / "hid" / "parser.h").read_text()
    declared = set(re.findall(r"\b(hid_\w+)\(", header))
    defined = set()
    for source in sources():
        text = open(source).read()
        defined |= {m.group("name") for m in DEFINITION.finditer(text) if not m.group("head").startswith("static")}
    private = set(re.findall(r"\b(hid_\w+)\(", (ROOT / "src" / "hid_private.h").read_text()))
    assert declared | private == defined and not declared & private
