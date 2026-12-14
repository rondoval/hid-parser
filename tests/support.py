# SPDX-License-Identifier: MPL-2.0
"""What the tests share: building and running hid_host, writing descriptors, and a model of
a report's bits."""
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BUILD = ROOT / "tests" / ".host"
HOST = BUILD / "hid_host"
CFLAGS = ["-std=gnu23", "-g", "-O1", "-fsanitize=address,undefined", "-fno-sanitize-recover=all"]
INCLUDES = [f"-I{ROOT / 'include'}", f"-I{ROOT / 'tests' / 'include'}"]

INPUT, OUTPUT, FEATURE = "input", "output", "feature"
NONE = "-"

# Item prefixes without the size: tag << 4 | type << 2.
MAIN_INPUT, MAIN_OUTPUT, COLLECTION, MAIN_FEATURE, END_COLLECTION = 0x80, 0x90, 0xA0, 0xB0, 0xC0
USAGE_PAGE, LOGICAL_MINIMUM, LOGICAL_MAXIMUM, PHYSICAL_MINIMUM, PHYSICAL_MAXIMUM = 0x04, 0x14, 0x24, 0x34, 0x44
UNIT_EXPONENT, UNIT, REPORT_SIZE, REPORT_ID, REPORT_COUNT, PUSH, POP = 0x54, 0x64, 0x74, 0x84, 0x94, 0xA4, 0xB4
USAGE, USAGE_MINIMUM, USAGE_MAXIMUM, DELIMITER = 0x08, 0x18, 0x28, 0xA8
MAIN_KIND = {INPUT: MAIN_INPUT, OUTPUT: MAIN_OUTPUT, FEATURE: MAIN_FEATURE}

# Main item data.
CONSTANT, VARIABLE, RELATIVE, NULL_STATE = 0x01, 0x02, 0x04, 0x40
DATA_ARRAY, DATA_VARIABLE = 0x00, VARIABLE
PHYSICAL, APPLICATION, LOGICAL = 0x00, 0x01, 0x02

# Usage pages.
DESKTOP, KEYBOARD, LED, BUTTON, CONSUMER = 0x01, 0x07, 0x08, 0x09, 0x0C

ERRORS = ["OK", "TRUNCATED", "USAGE_PAGE", "REPORT_ID", "REPORT_SIZE", "LOGICAL_RANGE", "USAGE_RANGE", "DELIMITER",
          "PUSH", "POP", "COLLECTION_END", "COLLECTION_OPEN", "NO_ROOM"]


def cmake_list(name):
    """The entries of a set(NAME ...) in sources.cmake."""
    text = (ROOT / "sources.cmake").read_text()
    body = re.search(rf"set\({name}\s+(.*?)\)", text, re.S).group(1)
    return [entry.replace("${CMAKE_CURRENT_LIST_DIR}", str(ROOT)) for entry in body.split()]


def sources():
    """The library's sources, from the one list."""
    return cmake_list("HID_PARSER_SOURCES")


def warnings():
    """The warning flags, from the one list."""
    return cmake_list("HID_PARSER_WARNINGS")


def build():
    """Build hid_host with the sanitizers on."""
    BUILD.mkdir(exist_ok=True)
    command = ["gcc", *CFLAGS, *warnings(), *INCLUDES, *sources(), str(ROOT / "tests" / "hid_host.c"), "-o", str(HOST)]
    done = subprocess.run(command, capture_output=True, text=True)
    assert done.returncode == 0, done.stderr


def item(prefix, value=None, size=None):
    """One short item. Without a size, the smallest that holds the value as a signed number
    when it is negative and as an unsigned one when not."""
    if value is None:
        return bytes([prefix])
    if size is None:
        if value < 0:
            size = 1 if value >= -0x80 else 2 if value >= -0x8000 else 4
        else:
            size = 1 if value <= 0xFF else 2 if value <= 0xFFFF else 4
    if size == 0:
        return bytes([prefix])
    code = {1: 1, 2: 2, 4: 3}[size]
    return bytes([prefix | code]) + (value & ((1 << (8 * size)) - 1)).to_bytes(size, "little")


def signed_item(prefix, value):
    """One short item whose value reads right as a signed number."""
    size = 1 if -0x80 <= value <= 0x7F else 2 if -0x8000 <= value <= 0x7FFF else 4
    return item(prefix, value, size)


def long_item(tag, data):
    """A long item."""
    return bytes([0xFE, len(data), tag]) + bytes(data)


def usage(page, usage_id):
    """A usage as the library gives it."""
    return (page << 16) | usage_id


def hexa(octets):
    """Octets as hid_host takes them."""
    return bytes(octets).hex() or NONE


def get_bits(data, position, size):
    """The model of reading: @size bits from bit @position of little-endian bit-packed data."""
    return (int.from_bytes(data, "little") >> position) & ((1 << size) - 1)


def set_bits(data, position, size, value):
    """The model of writing: the data with @size bits at @position replaced."""
    mask = ((1 << size) - 1) << position
    number = (int.from_bytes(data, "little") & ~mask) | ((value << position) & mask)
    return number.to_bytes(len(data), "little")


def to_signed(value, size):
    """An unsigned number of @size bits as a two's complement one."""
    return value - (1 << size) if value >> (size - 1) else value


class Record(dict):
    """One line hid_host printed: its first word, and its name=value words."""

    def __init__(self, line):
        words = line.split()
        super().__init__()
        self.word = words[0]
        self.line = line
        for position, word in enumerate(words[1:]):
            if "=" in word:
                name, value = word.split("=", 1)
                self[name] = value
            else:
                self[f"word{position}"] = word

    def number(self, name):
        """A value as a number, None for "-"."""
        return None if self[name] == NONE else int(self[name])


class Result:
    """Everything hid_host printed for one descriptor."""

    def __init__(self, text):
        self.text = text
        self.records = [Record(line) for line in text.splitlines() if line.strip()]
        self.measure = self.all("measure")[0]
        self.parse = self.all("parse")[0]
        self.error = self.parse["error"]
        self.fields = self.all("field")
        self.collections = self.all("collection")
        self.reports = self.all("report")

    def all(self, word):
        """The records that start with a word."""
        return [record for record in self.records if record.word == word]

    def one(self, word):
        """The only record that starts with a word."""
        found = self.all(word)
        assert len(found) == 1, self.text
        return found[0]

    def counts(self, record=None):
        """The four table sizes of the parse (or measure) line."""
        record = record or self.parse
        return tuple(int(record[name]) for name in ("fields", "usages", "collections", "reports"))

    def report(self, kind, report_id=0):
        """A report's record, None when there is none."""
        for record in self.reports:
            if record["kind"] == kind and int(record["id"]) == report_id:
                return record
        return None

    def values(self, word="value"):
        """{(field, element): value} of the value (or array) records."""
        return {(int(r["field"]), int(r["element"])): int(r["value"]) for r in self.all(word)}

    def usages(self, word="value"):
        """{(field, element): usage} of the value (or array) records."""
        return {(int(r["field"]), int(r["element"])): int(r["usage"], 16) for r in self.all(word)}

    def short(self):
        """{(field, element)} of the elements that could not be read."""
        return {(int(r["field"]), int(r["element"])) for r in self.all("short")}


def arguments(descriptor, commands):
    """A hid_host command line."""
    return [hexa(descriptor), *commands]


def run(descriptor, *commands):
    """Run hid_host on a descriptor; a sanitizer report fails the test."""
    done = subprocess.run([str(HOST), *arguments(descriptor, commands)], capture_output=True, text=True)
    assert done.returncode == 0, f"hid_host failed on {hexa(descriptor)} {commands}:\n{done.stderr}"
    return Result(done.stdout)


def batch(cases):
    """Run hid_host once on many (descriptor, commands) cases."""
    lines = "".join(" ".join(arguments(descriptor, commands)) + "\n" for descriptor, commands in cases)
    done = subprocess.run([str(HOST), "--batch"], input=lines, capture_output=True, text=True)
    if done.returncode != 0:
        finished = done.stdout.count("---\n")
        raise AssertionError(f"hid_host failed on case {finished}: {lines.splitlines()[finished]}\n{done.stderr}")
    outputs = done.stdout.split("---\n")[:-1]
    assert len(outputs) == len(cases)
    return [Result(text) for text in outputs]


def walk(descriptor):
    """The model of the item reader: (prefix, value, size, end) of every whole item; stops
    at the first one cut off."""
    position = 0
    while position < len(descriptor):
        prefix = descriptor[position]
        if prefix == 0xFE:
            if position + 3 > len(descriptor) or position + 3 + descriptor[position + 1] > len(descriptor):
                return
            end = position + 3 + descriptor[position + 1]
            yield prefix, 0, 0, end
        else:
            size = (0, 1, 2, 4)[prefix & 3]
            end = position + 1 + size
            if end > len(descriptor):
                return
            yield prefix & 0xFC, int.from_bytes(descriptor[position + 1:end], "little"), size, end
        position = end
