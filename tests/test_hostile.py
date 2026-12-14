# SPDX-License-Identifier: MPL-2.0
"""Descriptors and reports as a hostile device would send them: cut off, oversized,
unbalanced, random. hid_host runs with the address and undefined-behaviour sanitizers and
gives the library buffers of exact size, so a read or write outside one fails the test."""
import random

import pytest

from support import (COLLECTION, CONSTANT, DELIMITER, DESKTOP, END_COLLECTION, ERRORS, FEATURE, INPUT,
                     LOGICAL_MAXIMUM, LOGICAL_MINIMUM, MAIN_FEATURE, MAIN_INPUT, MAIN_OUTPUT, OUTPUT, PHYSICAL_MAXIMUM,
                     PHYSICAL_MINIMUM, POP, PUSH, REPORT_COUNT, REPORT_ID, REPORT_SIZE, UNIT, UNIT_EXPONENT, USAGE,
                     USAGE_MAXIMUM, USAGE_MINIMUM, USAGE_PAGE, VARIABLE, batch, hexa, item, run, walk)
from test_descriptor import ROOMY
from test_examples import (JOYSTICK_D1, KEYBOARD_B1, KEYBOARD_E6, MOUSE_85, MOUSE_B2, MOUSE_E10)
from test_values import WITH_IDS

EXAMPLES = {"E.6": KEYBOARD_E6, "B.1": KEYBOARD_B1, "E.10": MOUSE_E10, "B.2": MOUSE_B2, "8.5": MOUSE_85,
            "D.1": JOYSTICK_D1, "ids": WITH_IDS, "roomy": ROOMY}
REPORT_BITS_MAX = 65534 * 8
KINDS = (INPUT, OUTPUT, FEATURE)


def check(result):
    """What must hold of anything hid_host prints, whatever the descriptor."""
    assert result.error in ERRORS and result.measure["error"] in ERRORS
    if result.error != "OK":
        assert result.counts() == (0, 0, 0, 0)
        assert not result.fields and not result.collections and not result.reports
        assert len(result.records) == 2
        return
    fields, usages, collections, reports = result.counts()
    assert (len(result.fields), len(result.collections), len(result.reports)) == (fields, collections, reports)
    ids = int(result.parse["ids"])
    seen = set()
    for report in result.reports:
        bits = int(report["bits"])
        assert 1 <= bits <= REPORT_BITS_MAX
        assert int(report["length"]) == (bits + 7) // 8 + ids
        assert (report["kind"], report["id"]) not in seen
        seen.add((report["kind"], report["id"]))
        assert ids or report["id"] == "0"
    for index, collection in enumerate(result.collections):
        assert collection["parent"] == "-" or int(collection["parent"]) < index
    ranges = 0
    for field in result.fields:
        size, count = int(field["size"]), int(field["count"])
        assert size >= 1 and count >= 1
        report = result.report(field["kind"], int(field["id"]))
        assert int(field["offset"]) + size * count <= int(report["bits"])
        assert field["collection"] == "-" or int(field["collection"]) < collections
        ranges += field["usages"].count(",") + 1
        assert int(field["nusages"]) >= 1
    assert ranges == usages
    for record in result.all("value") + result.all("array"):
        field = result.fields[int(record["field"])]
        assert int(record["element"]) < int(field["count"])
        size = min(int(field["size"]), 32)
        low, high = (-(1 << (size - 1)), (1 << (size - 1)) - 1) if field["logical"].startswith("-") else (0, (1 << size) - 1)
        assert low <= int(record["value"]) <= high
    for record in result.all("short"):
        assert int(record["element"]) <= int(result.fields[int(record["field"])]["count"])


# ---- cut off ----

@pytest.mark.parametrize("name", EXAMPLES)
def test_truncated_at_every_length(name):
    """A sound descriptor cut at every length: cut inside an item it is truncated, cut between
    two it is sound or has a collection open, and the fields before the cut are the same."""
    descriptor = EXAMPLES[name]
    whole = run(descriptor)
    results = batch([(descriptor[:cut], []) for cut in range(len(descriptor) + 1)])
    for cut, result in enumerate(results):
        check(result)
        items = list(walk(descriptor[:cut]))
        end = items[-1][3] if items else 0
        depth = sum((prefix == COLLECTION) - (prefix == END_COLLECTION) for prefix, _, _, _ in items)
        expected = "TRUNCATED" if end != cut else "COLLECTION_OPEN" if depth else "OK"
        assert result.error == expected == result.measure["error"], cut
        if expected == "OK":
            assert [f.line for f in result.fields] == [f.line for f in whole.fields[:len(result.fields)]]


@pytest.mark.parametrize("size", [1, 2, 4])
@pytest.mark.parametrize("prefix", [USAGE_PAGE, REPORT_SIZE, USAGE, MAIN_INPUT, COLLECTION, 0x0C, 0xFC])
def test_truncated_item(prefix, size):
    whole = item(prefix, 1, size)
    for cut in range(1, len(whole)):
        assert run(whole[:cut]).error == "TRUNCATED"
        assert run(item(USAGE_PAGE, 1) + whole[:cut]).measure["error"] == "TRUNCATED"


@pytest.mark.parametrize("data", [0, 1, 2, 100, 255])
def test_truncated_long_item(data):
    whole = bytes([0xFE, data, 0x42]) + bytes(data)
    results = batch([(whole[:cut], []) for cut in range(len(whole) + 1)])
    assert [r.error for r in results] == ["OK"] + ["TRUNCATED"] * (len(whole) - 1) + ["OK"]


# ---- oversized ----

SIZES = [0, 1, 7, 8, 32, 33, 255, 256, 4095, 0x7FFF, 0xFFFF, 0x10000, 0x7FFFFFFF, 0x80000000, 0xFFFFFFFF]


@pytest.mark.parametrize("size", SIZES)
def test_size_times_count(size):
    """Report Size times Report Count, both up to 32 bits: taken while the report fits 65535 octets."""
    cases = [(item(USAGE_PAGE, 1) + item(REPORT_SIZE, size, 4) + item(REPORT_COUNT, count, 4) + item(USAGE, 1)
              + item(MAIN_INPUT, VARIABLE), ["read:input:00ff00ff00ff00ff00"]) for count in SIZES]
    for count, result in zip(SIZES, batch(cases)):
        check(result)
        if size == 0 or count == 0:
            assert result.error == "OK" and not result.fields and not result.reports
        elif size > 0xFFFF or count > 0xFFFF or size * count > REPORT_BITS_MAX:
            assert result.error == "REPORT_SIZE" and result.measure["error"] == "REPORT_SIZE"
        else:
            assert result.error == "OK"
            (field,) = result.fields
            assert (int(field["size"]), int(field["count"])) == (size, count)
            assert int(result.report(INPUT)["bits"]) == size * count


@pytest.mark.parametrize("kind", [MAIN_INPUT, MAIN_OUTPUT, MAIN_FEATURE])
@pytest.mark.parametrize("over", [-8, -1, 0, 1, 8, 1000])
def test_report_length_limit(kind, over):
    """A report grows field by field up to 65534 octets of data, and not one bit beyond."""
    half = item(USAGE_PAGE, 1) + item(REPORT_SIZE, 8) + item(REPORT_COUNT, 0x7FF0) + item(USAGE, 1) + item(kind, VARIABLE)
    last = REPORT_BITS_MAX - 2 * 0x7FF0 * 8 + over
    descriptor = half + item(USAGE, 2) + item(kind, VARIABLE) + item(REPORT_SIZE, 1) + item(REPORT_COUNT, last) \
        + item(USAGE, 3) + item(kind, VARIABLE)
    result = run(descriptor)
    check(result)
    if over > 0:
        assert result.error == "REPORT_SIZE"
        # the tables decide a report's length: without them it is not measured
        assert result.measure["error"] == "OK"
    else:
        assert result.error == "OK"
        (report,) = result.reports
        assert int(report["bits"]) == REPORT_BITS_MAX + over and int(report["length"]) == (REPORT_BITS_MAX + over + 7) // 8


def test_padding_counts_towards_the_limit():
    descriptor = item(REPORT_SIZE, 0xFFFE) + item(REPORT_COUNT, 8) + item(MAIN_INPUT, CONSTANT) + item(MAIN_INPUT, CONSTANT)
    assert run(descriptor).error == "REPORT_SIZE"
    descriptor = item(REPORT_SIZE, 0xFFFE) + item(REPORT_COUNT, 8) + item(MAIN_INPUT, CONSTANT) + item(MAIN_OUTPUT, CONSTANT)
    result = run(descriptor)
    assert result.error == "OK" and [r["bits"] for r in result.reports] == ["524272", "524272"]


def test_limit_is_per_report():
    """Every kind and every ID has the whole length for itself."""
    full = item(REPORT_SIZE, 0xFFFE) + item(REPORT_COUNT, 8) + item(USAGE, 1)
    descriptor = item(USAGE_PAGE, 1) + full + item(MAIN_INPUT, 2) + full + item(MAIN_OUTPUT, 2) + item(REPORT_ID, 5) \
        + full + item(MAIN_INPUT, 2) + full + item(MAIN_FEATURE, 2)
    result = run(descriptor, "read:input:05" + "ff" * 40, "length:input:5")
    check(result)
    assert result.error == "OK" and [r["length"] for r in result.reports] == ["65535"] * 4
    assert result.one("length")["word0"] == "65535"


@pytest.mark.parametrize("count,expected", [(0xFFFD, "OK"), (0xFFFE, "OK"), (0xFFFF, "NO_ROOM"), (70000, "NO_ROOM")])
def test_too_many_usages(count, expected):
    """More usages before one Main item than any table can index."""
    descriptor = item(USAGE_PAGE, 1) + item(REPORT_SIZE, 1) + item(REPORT_COUNT, 1) + item(USAGE, 1) * count + item(MAIN_INPUT, 2)
    (result,) = batch([(descriptor, [])])
    assert result.measure["error"] == expected and result.error == expected
    if expected == "OK":
        assert result.counts() == (1, count, 0, 1) and result.fields[0]["nusages"] == str(count)
    (starved,) = batch([(descriptor, ["room:1,10,0,1"])])
    assert starved.error == "NO_ROOM"


@pytest.mark.parametrize("count,expected", [(0xFFFE, "OK"), (0xFFFF, "NO_ROOM"), (70000, "NO_ROOM")])
def test_too_many_collections(count, expected):
    descriptor = item(COLLECTION, 1) * count + item(END_COLLECTION) * count
    (result,) = batch([(descriptor, [])])
    assert result.measure["error"] == expected and result.error == expected
    (starved,) = batch([(descriptor, ["room:0,0,3,0"])])
    assert starved.error == "NO_ROOM"


def test_many_fields_in_small_tables():
    """Twenty thousand fields into tables for five: counted, not written."""
    descriptor = item(USAGE_PAGE, 1) + item(REPORT_SIZE, 1) + item(REPORT_COUNT, 1) + (item(USAGE, 1) + item(MAIN_INPUT, 2)) * 20000
    (result, starved) = batch([(descriptor, []), (descriptor, ["room:5,5,5,5"])])
    assert result.error == "OK" and result.counts() == (20000, 20000, 0, 1)
    assert starved.error == "NO_ROOM"


# ---- unbalanced ----

@pytest.mark.parametrize("descriptor", [
    item(END_COLLECTION) * 50, item(POP) * 50, item(PUSH) * 50, item(COLLECTION, 1) * 50,
    (item(COLLECTION, 1) + item(END_COLLECTION) * 2) * 10, (item(PUSH) + item(POP) * 2) * 10,
    item(DELIMITER, 1) * 50, item(DELIMITER, 0) * 50, (item(DELIMITER, 1) + item(USAGE, 1)) * 20,
    item(USAGE_MINIMUM, 9) * 50 + item(USAGE_MAXIMUM, 1) * 50,
    item(COLLECTION, 1) + item(PUSH) + item(END_COLLECTION) + item(POP) + item(END_COLLECTION),
], ids=range(11))
@pytest.mark.parametrize("room", ["room:0,0,0,0", "room:1,1,1,1", "room:50,50,50,50"])
def test_unbalanced(descriptor, room):
    result = run(descriptor + item(USAGE_PAGE, 1) + item(REPORT_SIZE, 8) + item(REPORT_COUNT, 1) + item(USAGE, 1)
                 + item(MAIN_INPUT, 2), room)
    check(result)
    assert result.error not in ("OK", "TRUNCATED")


# ---- random ----

VALUES = [0, 1, 2, 3, 7, 8, 9, 15, 16, 31, 32, 33, 64, 127, 128, 255, 256, 0x7FFF, 0x8000, 0xFFFF, 0x10000,
          0x7FFFFFFF, 0x80000000, 0xFFFFFFFF]
ITEMS = [USAGE_PAGE, LOGICAL_MINIMUM, LOGICAL_MAXIMUM, PHYSICAL_MINIMUM, PHYSICAL_MAXIMUM, UNIT_EXPONENT, UNIT,
         REPORT_SIZE, REPORT_SIZE, REPORT_ID, REPORT_COUNT, REPORT_COUNT, PUSH, POP, USAGE, USAGE, USAGE, USAGE_MINIMUM,
         USAGE_MAXIMUM, DELIMITER, MAIN_INPUT, MAIN_INPUT, MAIN_OUTPUT, MAIN_FEATURE, COLLECTION, END_COLLECTION]


def commands(generator):
    """Reports of random length and content for every kind, and the other commands with random arguments."""
    found = []
    if generator.random() < 0.5:
        found.append("room:" + ",".join(str(generator.choice([0, 1, 2, 3, 5, 8, 20, 100])) for _ in range(4)))
    for kind in KINDS:
        report = bytes(generator.getrandbits(8) for _ in range(generator.choice([0, 1, 2, 3, 4, 8, 9, 17, 64])))
        found.append(f"read:{kind}:{hexa(report)}")
        found.append(f"data:{kind}:{generator.choice([0, 1, 2, 255])}:{hexa(report)}")
    kind = generator.choice(KINDS)
    report_id = generator.choice([0, 1, 2, 3, 255])
    found.append(f"start:{kind}:{report_id}:{generator.choice([0, 1, 2, 8, 64, 4096])}")
    found.append(f"length:{kind}:{report_id}")
    found.append(f"find:{kind}:{generator.choice([0, 0x00010030, 0x00070004, 0x00090001, 0xFFFFFFFF]):08x}")
    found.append(f"build:{kind}:{report_id}:{generator.choice(VALUES):08x}={generator.choice([0, 1, -1, 0x7FFFFFFF])}")
    data = bytes(generator.getrandbits(8) for _ in range(generator.choice([0, 1, 2, 5, 16])))
    found.append(f"set:{generator.randrange(4)}:{generator.choice([0, 1, 2, 7, 255, 65535, 0xFFFFFFFF])}:-1:{hexa(data)}")
    return found


def random_octets(generator):
    """Octets with no meaning at all."""
    return bytes(generator.getrandbits(8) for _ in range(generator.randrange(0, 120)))


def random_items(generator):
    """Well-formed items in no sensible order, with awkward values."""
    parts = []
    for _ in range(generator.randrange(1, 60)):
        prefix = generator.choice(ITEMS)
        value = generator.choice(VALUES) if generator.random() < 0.6 else generator.randrange(0, 40)
        parts.append(item(prefix, value, generator.choice([None, None, 0, 1, 2, 4])))
    return b"".join(parts)


def likely_items(generator):
    """Items in an order that mostly parses: globals, then usages and Main items, in collections."""
    parts = [item(USAGE_PAGE, generator.choice([1, 7, 8, 9, 0x0C, 0xFF00]))]
    depth = 0
    for _ in range(generator.randrange(1, 40)):
        roll = generator.random()
        if roll < 0.15:
            parts += [item(USAGE, generator.randrange(1, 9)), item(COLLECTION, generator.choice([0, 1, 2, 0x80]))]
            depth += 1
        elif roll < 0.25 and depth:
            parts.append(item(END_COLLECTION))
            depth -= 1
        elif roll < 0.35:
            parts.append(item(REPORT_ID, generator.randrange(1, 5)))
        elif roll < 0.4:
            parts.append(item(generator.choice([PUSH, POP])))
        else:
            parts += [item(REPORT_SIZE, generator.choice([1, 2, 3, 4, 7, 8, 12, 16, 24, 31, 32, 40])),
                      item(REPORT_COUNT, generator.randrange(0, 9)),
                      item(LOGICAL_MINIMUM, generator.choice([0, 0, 1, -1, -127, -32768])),
                      item(LOGICAL_MAXIMUM, generator.choice([1, 7, 127, 255, 32767, 0xFFFF]))]
            if generator.random() < 0.5:
                parts += [item(USAGE_MINIMUM, generator.randrange(0, 5)), item(USAGE_MAXIMUM, generator.randrange(5, 300))]
            parts += [item(USAGE, generator.randrange(0, 0x40)) for _ in range(generator.randrange(0, 4))]
            parts.append(item(generator.choice([MAIN_INPUT, MAIN_INPUT, MAIN_OUTPUT, MAIN_FEATURE]),
                              generator.choice([0, 1, 2, 3, 6, 0x42])))
    return b"".join(parts) + item(END_COLLECTION) * depth


def mutated(generator):
    """A sound descriptor with a few octets changed, added or dropped."""
    octets = bytearray(generator.choice(list(EXAMPLES.values())))
    for _ in range(generator.randrange(1, 5)):
        position = generator.randrange(len(octets))
        roll = generator.random()
        if roll < 0.5:
            octets[position] = generator.getrandbits(8)
        elif roll < 0.75:
            octets.insert(position, generator.getrandbits(8))
        else:
            del octets[position]
    return bytes(octets)


MAKERS = {"octets": random_octets, "items": random_items, "likely": likely_items, "mutated": mutated}
PER_SEED = 150


@pytest.mark.parametrize("seed", range(8))
@pytest.mark.parametrize("maker", MAKERS)
def test_random(maker, seed):
    """Random descriptors, random table sizes, random reports: nothing outside a buffer, and
    what is printed holds together."""
    generator = random.Random(f"{maker}{seed}")
    cases = []
    for _ in range(PER_SEED):
        descriptor = MAKERS[maker](generator)
        cases.append((descriptor, commands(generator)))
    results = batch(cases)
    for (descriptor, _), result in zip(cases, results):
        try:
            check(result)
        except AssertionError as failure:
            raise AssertionError(f"{hexa(descriptor)}\n{result.text}") from failure
    if maker == "likely":
        # the generator is worth its name: a good share parses and has fields
        assert sum(1 for r in results if r.error == "OK" and r.fields) > PER_SEED // 4


def test_random_errors_cover_every_code():
    """The random descriptors between them meet every error but the one that needs five Push
    items in a row: a check that the generators reach deep enough."""
    generator = random.Random("coverage")
    seen = set()
    for maker in ("items", "likely", "mutated"):
        results = batch([(MAKERS[maker](generator), ["room:3,3,3,3"] if n % 3 == 0 else []) for n in range(1500)])
        seen |= {result.error for result in results}
    assert set(ERRORS) - seen <= {"PUSH"}, sorted(set(ERRORS) - seen)
