# SPDX-License-Identifier: MPL-2.0
"""Reading values out of reports and writing them in, against a model of the bits."""
import random

import pytest

from support import (BUTTON, CONSTANT, DESKTOP, INPUT, KEYBOARD, LOGICAL_MAXIMUM, LOGICAL_MINIMUM, MAIN_INPUT,
                     MAIN_OUTPUT, NULL_STATE, OUTPUT, REPORT_COUNT, REPORT_ID, REPORT_SIZE, USAGE, USAGE_MAXIMUM,
                     USAGE_MINIMUM, USAGE_PAGE, VARIABLE, batch, get_bits, hexa, item, run, set_bits, signed_item,
                     to_signed, usage)

WIDTHS = range(1, 33)
OFFSETS = [0, 1, 3, 7, 13]
ELEMENTS = 3


def layout(offset, width, signed, kind=MAIN_INPUT, count=ELEMENTS, report_id=None):
    """@offset bits of padding, a field of @count elements of @width bits, 5 bits of padding."""
    low = -(1 << (width - 1)) if signed else 0
    high = (1 << (width - 1)) - 1 if signed else (1 << width) - 1
    parts = [item(USAGE_PAGE, DESKTOP), item(REPORT_COUNT, 1)]
    if report_id is not None:
        parts.append(item(REPORT_ID, report_id))
    if offset:
        parts += [item(REPORT_SIZE, offset), item(kind, CONSTANT)]
    parts += [signed_item(LOGICAL_MINIMUM, low), item(LOGICAL_MAXIMUM, high, 4), item(REPORT_SIZE, width),
              item(REPORT_COUNT, count), item(USAGE, 0x30), item(kind, VARIABLE),
              item(REPORT_SIZE, 5), item(REPORT_COUNT, 1), item(kind, CONSTANT)]
    return b"".join(parts)


def data_length(offset, width, count=ELEMENTS):
    """The octets of the layout's data."""
    return (offset + width * count + 5 + 7) // 8


def interesting(width, generator):
    """Reports worth reading: all zeroes, all ones, each element's extremes, and random ones."""
    yield 0
    yield (1 << (width * ELEMENTS)) - 1
    yield int("".join(["1" + "0" * (width - 1)] * ELEMENTS), 2)
    yield int("".join(["0" + "1" * (width - 1)] * ELEMENTS), 2)
    for _ in range(4):
        yield generator.getrandbits(width * ELEMENTS)


@pytest.mark.parametrize("signed", [False, True], ids=["unsigned", "signed"])
@pytest.mark.parametrize("width", WIDTHS)
def test_read_every_width(width, signed):
    """Every element size from 1 to 32 bits, at byte-aligned and odd bit offsets."""
    generator = random.Random(width * 2 + signed)
    cases, expected = [], []
    for offset in OFFSETS:
        descriptor = layout(offset, width, signed)
        length = data_length(offset, width)
        for elements in interesting(width, generator):
            # noise around the field: its neighbours must not leak in
            noise = generator.getrandbits(length * 8)
            data = set_bits(noise.to_bytes(length, "little"), offset, width * ELEMENTS, elements)
            cases.append((descriptor, [f"read:input:{hexa(data)}"]))
            raw = [get_bits(data, offset + n * width, width) for n in range(ELEMENTS)]
            expected.append([to_signed(value, width) if signed else value for value in raw])
    for result, values in zip(batch(cases), expected):
        assert result.error == "OK"
        assert (result.fields[0]["size"], result.fields[0]["count"]) == (str(width), str(ELEMENTS))
        assert [result.values()[(0, n)] for n in range(ELEMENTS)] == values
        assert result.short() == {(0, ELEMENTS)}


@pytest.mark.parametrize("signed", [False, True], ids=["unsigned", "signed"])
@pytest.mark.parametrize("width", WIDTHS)
def test_write_every_width(width, signed):
    """Writing an element changes its own bits and no others."""
    generator = random.Random(1000 + width * 2 + signed)
    cases, expected = [], []
    for offset in OFFSETS:
        descriptor = layout(offset, width, signed, MAIN_OUTPUT)
        length = data_length(offset, width)
        for element in range(ELEMENTS):
            for value in (0, -1, 1, generator.getrandbits(32), -generator.getrandbits(31) - 1, (1 << (width - 1)) - 1):
                before = generator.getrandbits(length * 8).to_bytes(length, "little")
                cases.append((descriptor, [f"set:0:{element}:{value}:{hexa(before)}"]))
                expected.append(set_bits(before, offset + element * width, width, value & 0xFFFFFFFF))
    for result, after in zip(batch(cases), expected):
        record = result.one("set")
        assert record["ok"] == "1" and record["data"] == hexa(after)


@pytest.mark.parametrize("width", [1, 2, 7, 8, 9, 15, 16, 17, 24, 31, 32])
def test_write_then_read(width):
    """What is written is what is read back, for the least and the greatest value of each kind."""
    cases, expected = [], []
    for signed in (False, True):
        low = -(1 << (width - 1)) if signed else 0
        high = (1 << (width - 1)) - 1 if signed else (1 << width) - 1
        descriptor = layout(5, width, signed, MAIN_OUTPUT, report_id=3)
        for value in {low, high, 0, low + 1, high - 1} if width > 1 else {low, high}:
            pairs = f"{usage(DESKTOP, 0x30):08x}={value if value < (1 << 31) else value - (1 << 32)}"
            cases.append((descriptor, [f"build:output:3:{pairs}"]))
            expected.append((signed, value))
    built = batch(cases)
    again = batch([(case[0], [f"read:output:{result.one('built')['word0']}"]) for case, result in zip(cases, built)])
    for result, (signed, value) in zip(again, expected):
        assert result.one("read")["id"] == "3"
        assert result.values()[(0, 0)] == value
        assert result.values()[(0, 1)] == 0 and result.values()[(0, 2)] == 0


@pytest.mark.parametrize("width", [33, 40, 64, 100, 255, 256, 1000, 0xFFFF])
def test_wider_than_a_value(width):
    """Of an element wider than 32 bits the low 32 are read and written; its place is still the whole element's."""
    descriptor = b"".join([item(USAGE_PAGE, DESKTOP), item(REPORT_SIZE, 3), item(REPORT_COUNT, 1), item(MAIN_INPUT, 1),
                           item(REPORT_SIZE, width), item(REPORT_COUNT, 2), item(USAGE, 1), item(MAIN_INPUT, VARIABLE)])
    length = (3 + 2 * width + 7) // 8
    data = random.Random(width).getrandbits(length * 8).to_bytes(length, "little")
    result = run(descriptor, f"read:input:{hexa(data)}", f"read:input:{hexa(data[:-1])}",
                 f"set:0:1:-2:{hexa(bytes(length))}", f"set:0:1:5:{hexa(bytes(length - 1))}")
    assert result.error == "OK" and result.report(INPUT)["bits"] == str(3 + 2 * width)
    first, second = result.all("value")[:2], result.all("value")[2:]
    assert [int(r["value"]) for r in first] == [get_bits(data, 3, 32), get_bits(data, 3 + width, 32)]
    # one octet short: the second element is not whole, so it is not read
    assert [int(r["value"]) for r in second] == [get_bits(data, 3, 32)]
    assert (0, 1) in result.short()
    good, short = result.all("set")
    assert good["ok"] == "1" and good["data"] == hexa(set_bits(bytes(length), 3 + width, 32, 0xFFFFFFFE))
    assert short["ok"] == "0" and short["data"] == hexa(bytes(length - 1))


@pytest.mark.parametrize("offset,width", [(0, 8), (3, 5), (7, 9), (4, 32), (1, 1), (6, 17)])
def test_short_reports(offset, width):
    """A report cut at every length: the elements that are whole are read, the others are not."""
    descriptor = layout(offset, width, True)
    length = data_length(offset, width)
    data = random.Random(offset * 100 + width).getrandbits(length * 8).to_bytes(length, "little")
    results = batch([(descriptor, [f"read:input:{hexa(data[:cut])}"]) for cut in range(length + 3)])
    for cut, result in enumerate(results):
        padded = data + bytes(3)
        for element in range(ELEMENTS):
            whole = offset + (element + 1) * width <= min(cut, length + 3) * 8
            if whole:
                assert result.values()[(0, element)] == to_signed(get_bits(padded, offset + element * width, width), width)
            else:
                assert (0, element) in result.short()


@pytest.mark.parametrize("offset,width", [(0, 8), (3, 5), (7, 9), (4, 32), (6, 17)])
def test_short_buffers_are_not_written(offset, width):
    descriptor = layout(offset, width, False, MAIN_OUTPUT)
    length = data_length(offset, width)
    cases = [(descriptor, [f"set:0:{element}:-1:{hexa(bytes(cut))}"]) for cut in range(length + 1)
             for element in range(ELEMENTS + 2)]
    for (_, (command,)), result in zip(cases, batch(cases)):
        _, _, element, _, before = command.split(":")
        cut = 0 if before == "-" else len(before) // 2
        whole = int(element) < ELEMENTS and offset + (int(element) + 1) * width <= cut * 8
        record = result.one("set")
        assert record["ok"] == ("1" if whole else "0")
        if not whole:
            assert record["data"] == before


def test_set_unknown_field():
    assert run(layout(0, 8, False), "set:5:0:1:00").one("set")["word0"] == "nofield"


# ---- arrays ----

def array(minimum, maximum, usages, size=8, count=4):
    """An array field."""
    return b"".join([item(USAGE_PAGE, BUTTON), signed_item(LOGICAL_MINIMUM, minimum), signed_item(LOGICAL_MAXIMUM, maximum),
                     item(REPORT_SIZE, size), item(REPORT_COUNT, count), usages, item(MAIN_INPUT, 0)])


RANGE_1_8 = item(USAGE_MINIMUM, 1) + item(USAGE_MAXIMUM, 8)


@pytest.mark.parametrize("minimum,maximum,values,expected", [
    # the recommended shape: 0 is "none", the minimum selects the first usage
    (1, 8, [0, 1, 8, 9], [None, 1, 8, None]),
    (0, 7, [0, 1, 7, 8], [1, 2, 8, None]),
    (0, 100, [0, 7, 8, 100], [1, 8, None, None]),          # in range, but beyond the usages
    (10, 13, [9, 10, 13, 14], [None, 1, 4, None]),
    (-2, 5, [0xFE, 0xFF, 5, 6], [1, 2, 8, None]),          # a signed index
    (-2, 5, [0xFD, 0x80, 0x7F, 0], [None, None, None, 3]),
    (1, 255, [255, 0, 3, 200], [None, None, 3, None]),
])
def test_array_index_to_usage(minimum, maximum, values, expected):
    result = run(array(minimum, maximum, RANGE_1_8), f"read:input:{hexa(values)}")
    assert result.error == "OK"
    assert [result.usages("array")[(0, n)] for n in range(4)] == [usage(BUTTON, n) if n else 0 for n in expected]
    in_range = [r["inrange"] for r in result.all("array")]
    assert in_range == ["1" if minimum <= (v - 256 if minimum < 0 and v > 127 else v) <= maximum else "0" for v in values]


def test_array_with_listed_usages():
    """The index counts through single usages and ranges alike."""
    usages = b"".join([item(USAGE, 0x000C00E9, 4), item(USAGE, 0x000C00EA, 4), item(USAGE_MINIMUM, 0x000C00B5, 4),
                       item(USAGE_MAXIMUM, 0x000C00B7, 4), item(USAGE, 0x20)])
    result = run(array(1, 6, usages, size=4, count=8), "read:input:10325476", "find:input:000c00b6", "find:input:00090020")
    expected = [0, 0x000C00E9, 0x000C00EA, 0x000C00B5, 0x000C00B6, 0x000C00B7, usage(BUTTON, 0x20), 0]
    assert [result.usages("array")[(0, n)] for n in range(8)] == expected
    assert [r["index"] for r in result.all("found") if "index" in r] == ["3", "5"]


@pytest.mark.parametrize("size", [1, 3, 8, 12, 16, 32])
def test_array_element_sizes(size):
    count = 3
    length = (size * count + 7) // 8
    values = [1, min(8, (1 << size) - 1), 0]
    data = bytes(length)
    for n, value in enumerate(values):
        data = set_bits(data, n * size, size, value)
    result = run(array(1, 8, RANGE_1_8, size, count), f"read:input:{hexa(data)}")
    assert [result.usages("array")[(0, n)] for n in range(count)] == [usage(BUTTON, v) if v else 0 for v in values]


def test_array_usage_of_a_variable_field_is_none():
    """hid_host asks hid_get_array_usage() only of arrays; a variable field's elements name their usage."""
    result = run(layout(0, 8, False), "read:input:01020300")
    assert result.all("array") == [] and len(result.all("value")) == ELEMENTS


# ---- ranges and null states ----

@pytest.mark.parametrize("minimum,maximum,size,raw,inside", [
    (0, 7, 4, 7, True), (0, 7, 4, 8, False), (0, 7, 4, 15, False), (1, 8, 4, 0, False), (1, 8, 4, 1, True),
    (-127, 127, 8, 0x80, False), (-127, 127, 8, 0x81, True), (-127, 127, 8, 0x7F, True),
    (0, 0x7F, 8, 0x80, False), (0, 0x7F, 8, 0xFF, False), (0, 0x7F, 8, 0x7F, True),
    (0, 0xFFFFFFFF, 32, 0xFFFFFFFF, True), (0, 0xFFFFFFFE, 32, 0xFFFFFFFF, False), (0x80000000, 0xFFFFFFFF, 32, 0x7FFFFFFF, False),
    (-0x80000000, 0x7FFFFFFF, 32, 0x80000000, True), (0, 0, 8, 1, False), (0, 0, 8, 0, True),
])
def test_in_range(minimum, maximum, size, raw, inside):
    """Section 5.10: a value outside the logical extents is a null value."""
    descriptor = b"".join([item(USAGE_PAGE, DESKTOP), signed_item(LOGICAL_MINIMUM, minimum) if minimum < 0 else
                           item(LOGICAL_MINIMUM, minimum, 4), item(LOGICAL_MAXIMUM, maximum & 0xFFFFFFFF, 4),
                           item(REPORT_SIZE, size), item(REPORT_COUNT, 1), item(USAGE, 0x39),
                           item(MAIN_INPUT, VARIABLE | NULL_STATE)])
    result = run(descriptor, f"read:input:{hexa(raw.to_bytes((size + 7) // 8, 'little'))}")
    record = result.one("value")
    assert record["inrange"] == ("1" if inside else "0")
    assert int(record["value"]) == (to_signed(raw, size) if minimum < 0 else raw)


# ---- whole reports ----

WITH_IDS = b"".join([
    item(USAGE_PAGE, DESKTOP), item(REPORT_SIZE, 8), item(REPORT_COUNT, 2),
    item(REPORT_ID, 1), item(USAGE, 0x30), item(USAGE, 0x31), item(MAIN_INPUT, VARIABLE),
    item(REPORT_ID, 2), item(USAGE, 0x32), item(MAIN_INPUT, VARIABLE),
    item(USAGE_PAGE, 0x08), item(REPORT_SIZE, 1), item(REPORT_COUNT, 3), item(USAGE_MINIMUM, 1), item(USAGE_MAXIMUM, 3),
    item(MAIN_OUTPUT, VARIABLE), item(REPORT_ID, 3), item(REPORT_SIZE, 12), item(REPORT_COUNT, 1), item(USAGE, 0x4B),
    item(MAIN_OUTPUT, VARIABLE)])


def test_read_by_report_id():
    result = run(WITH_IDS, "read:input:010a0b", "read:input:020c0d", "read:input:030e0f", "read:input:-",
                 "data:input:1:0a0b", "data:input:2:0c0d", "data:input:9:0c0d")
    assert [r.get("id", r.get("word0")) for r in result.all("read")] == ["1", "2", "3", "rejected"]
    values = [(r["field"], r["element"], r["value"]) for r in result.all("value")]
    assert values == [("0", "0", "10"), ("0", "1", "11"), ("1", "0", "12"), ("1", "1", "13"),
                      ("0", "0", "10"), ("0", "1", "11"), ("1", "0", "12"), ("1", "1", "13")]


@pytest.mark.parametrize("capacity,expected", [(0, 0), (1, 0), (2, 2), (3, 2), (100, 2)])
def test_start_capacity(capacity, expected):
    """A report is started only in a buffer that holds all of it; then exactly its octets are written."""
    result = run(WITH_IDS, f"start:output:2:{capacity}")
    record = result.one("start")
    assert record["length"] == str(expected)
    assert record["report"] == ("0200" if expected else "-")


@pytest.mark.parametrize("kind,report_id", [(OUTPUT, 1), (OUTPUT, 0), (INPUT, 3), ("feature", 2)])
def test_start_unknown_report(kind, report_id):
    assert run(WITH_IDS, f"start:{kind}:{report_id}:16").one("start")["length"] == "0"


def test_start_without_ids():
    """Without report IDs the report is its data."""
    descriptor = item(USAGE_PAGE, 8) + item(REPORT_SIZE, 1) + item(REPORT_COUNT, 11) + item(USAGE, 1) + item(MAIN_OUTPUT, 2)
    result = run(descriptor, "start:output:0:2", "start:output:0:1", "build:output:0:00080001=1")
    assert [(r["length"], r["report"]) for r in result.all("start")] == [("2", "0000"), ("0", "-")]
    assert result.one("built")["word0"] == "0100"


@pytest.mark.parametrize("pairs,expected", [
    ("00080001=1", "0201"), ("00080002=1", "0202"), ("00080003=1", "0204"), ("00080001=1,00080003=1", "0205"),
    ("00080001=1,00080001=0", "0200"), ("00080003=255", "0204"),
])
def test_build_with_ids(pairs, expected):
    assert run(WITH_IDS, f"build:output:2:{pairs}").one("built")["word0"] == expected


@pytest.mark.parametrize("value,expected", [(0, "030000"), (0xFFF, "03ff0f"), (0xABC, "03bc0a"), (0x1ABC, "03bc0a"),
                                            (-1, "03ff0f")])
def test_build_twelve_bits(value, expected):
    assert run(WITH_IDS, f"build:output:3:0008004b={value}").one("built")["word0"] == expected


@pytest.mark.parametrize("command", ["build:output:2:00080004=1", "build:output:1:00080001=1", "build:output:3:00080001=1",
                                     "build:input:1:00080001=1", "build:output:2:junk"])
def test_build_failures(command):
    """A usage the report does not have, or a report the descriptor does not have."""
    assert run(WITH_IDS, command).one("build")["word0"] == "failed"


def test_find_in_every_report():
    descriptor = b"".join([item(USAGE_PAGE, KEYBOARD), item(REPORT_SIZE, 8), item(REPORT_COUNT, 1)] + [
        item(REPORT_ID, n) + item(USAGE, 4) + item(MAIN_INPUT, VARIABLE) for n in range(1, 6)] + [
        item(USAGE, 4), item(MAIN_OUTPUT, VARIABLE)])
    result = run(descriptor, "find:input:00070004", "find:output:00070004", "find:feature:00070004", "find:input:00070005")
    assert [r["field"] for r in result.all("found") if "field" in r] == ["0", "1", "2", "3", "4", "5"]
    assert [r["first"] for r in result.all("found") if "first" in r] == ["1", "1", "0", "0"]
