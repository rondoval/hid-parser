# SPDX-License-Identifier: MPL-2.0
"""Parsing: items, the global and local state, collections, reports, storage, and every
error."""
import pytest

from support import (APPLICATION, COLLECTION, CONSTANT, DELIMITER, DESKTOP, END_COLLECTION, FEATURE, INPUT,
                     KEYBOARD, LOGICAL, LOGICAL_MAXIMUM, LOGICAL_MINIMUM, MAIN_FEATURE, MAIN_INPUT, MAIN_KIND,
                     MAIN_OUTPUT, OUTPUT, PHYSICAL, PHYSICAL_MAXIMUM, PHYSICAL_MINIMUM, POP, PUSH, REPORT_COUNT,
                     REPORT_ID, REPORT_SIZE, UNIT, UNIT_EXPONENT, USAGE, USAGE_MAXIMUM, USAGE_MINIMUM, USAGE_PAGE,
                     VARIABLE, item, long_item, run, usage)

PAGE = item(USAGE_PAGE, DESKTOP)
BYTE = item(REPORT_SIZE, 8) + item(REPORT_COUNT, 1)


def field(usages=(1,), kind=INPUT, flags=VARIABLE):
    """Usage items and the Main item that uses them."""
    return b"".join(item(USAGE, number) for number in usages) + item(MAIN_KIND[kind], flags)


SIMPLE = PAGE + BYTE + field()


def only_field(descriptor, *commands):
    """The one field of a descriptor."""
    result = run(descriptor, *commands)
    assert result.error == "OK", result.text
    (found,) = result.fields
    return found


# ---- items ----

@pytest.mark.parametrize("size", [1, 2, 4])
def test_item_sizes(size):
    """A value means the same in one, two or four octets."""
    descriptor = b"".join([item(USAGE_PAGE, DESKTOP, size), item(REPORT_SIZE, 8, size), item(REPORT_COUNT, 3, size),
                           item(LOGICAL_MINIMUM, 5, size), item(LOGICAL_MAXIMUM, 9, size),
                           item(USAGE, 0x30, 2 if size == 4 else size), item(MAIN_INPUT, VARIABLE, size)])
    found = only_field(descriptor)
    assert (found["size"], found["count"], found["logical"], found["usages"], found["flags"]) == (
        "8", "3", "5..9", "0001:0030-0030", "002")


def test_item_without_data():
    """An item without data has the value 0: an Input item is then Data, Array, Absolute."""
    found = only_field(PAGE + BYTE + item(USAGE, 1) + item(LOGICAL_MAXIMUM) + item(MAIN_INPUT))
    assert found["flags"] == "000" and found["logical"] == "0..0"


def test_empty_descriptor():
    result = run(b"")
    assert result.error == "OK" and result.counts() == (0, 0, 0, 0) and result.parse["ids"] == "0"


@pytest.mark.parametrize("extra", [
    bytes([0x0C]), bytes([0x0D, 0x01]), bytes([0x0E, 0x01, 0x02]), bytes([0x0F, 1, 2, 3, 4]),  # reserved type
    item(0xC4, 5), item(0xD4, 5), item(0xE4, 5), item(0xF4, 5),  # global tags that do not exist
    item(0x38, 1), item(0x48, 1), item(0x58, 2), item(0x78, 1), item(0x88, 1), item(0x98, 2),  # designators, strings
    item(0x68, 1), item(0xB8, 1), item(0xF8, 1),  # local tags that do not exist
    long_item(0x10, []), long_item(0xF0, [1, 2, 3]), long_item(0xFF, [0xC0] * 255),  # long items
], ids=lambda extra: extra[:5].hex())
def test_unknown_items_are_passed_over(extra):
    """Reserved and unknown items and long items change nothing, wherever they stand."""
    plain = run(SIMPLE)
    for position in (0, len(PAGE), len(PAGE) + len(BYTE), len(PAGE) + len(BYTE) + 2, len(SIMPLE)):
        result = run(SIMPLE[:position] + extra + SIMPLE[position:])
        assert result.error == "OK"
        assert [f.line for f in result.fields] == [f.line for f in plain.fields]
        assert [r.line for r in result.reports] == [r.line for r in plain.reports]


@pytest.mark.parametrize("tag", [0x00, 0x10, 0x20, 0x30, 0x40, 0x50, 0x60, 0x70, 0xD0, 0xE0, 0xF0])
def test_unknown_main_item_forgets_usages(tag):
    """A Main item that does not exist makes nothing, but the usages before it are used up."""
    result = run(PAGE + BYTE + item(USAGE, 1) + item(tag, 2) + item(MAIN_INPUT, VARIABLE))
    assert result.error == "OK" and result.fields == [] and result.report(INPUT)["bits"] == "8"


# ---- the extents ----

@pytest.mark.parametrize("minimum,maximum,expected", [
    (item(LOGICAL_MINIMUM, 0), item(LOGICAL_MAXIMUM, 1), "0..1"),
    (item(LOGICAL_MINIMUM, 0), item(LOGICAL_MAXIMUM, 0xFF, 1), "0..255"),        # not 0..-1
    (item(LOGICAL_MINIMUM, 0), item(LOGICAL_MAXIMUM, 0xFFFF, 2), "0..65535"),
    (item(LOGICAL_MINIMUM, 0), item(LOGICAL_MAXIMUM, 0xFFFFFFFF, 4), "0..4294967295"),
    (item(LOGICAL_MINIMUM, 0), item(LOGICAL_MAXIMUM, 0x00FF, 2), "0..255"),
    (item(LOGICAL_MINIMUM, 1), item(LOGICAL_MAXIMUM, 0x80, 1), "1..128"),
    (item(LOGICAL_MINIMUM, 0x7F, 1), item(LOGICAL_MAXIMUM, 0x7F, 1), "127..127"),
    (b"", item(LOGICAL_MAXIMUM, 0xFE, 1), "0..254"),
    (b"", b"", "0..0"),
    (item(LOGICAL_MINIMUM, 0x81, 1), item(LOGICAL_MAXIMUM, 0x7F, 1), "-127..127"),
    (item(LOGICAL_MINIMUM, 0x80, 1), item(LOGICAL_MAXIMUM, 0xFF, 1), "-128..-1"),
    (item(LOGICAL_MINIMUM, 0x8000, 2), item(LOGICAL_MAXIMUM, 0x7FFF, 2), "-32768..32767"),
    (item(LOGICAL_MINIMUM, 0x80000000, 4), item(LOGICAL_MAXIMUM, 0x7FFFFFFF, 4), "-2147483648..2147483647"),
    (item(LOGICAL_MINIMUM, 0xFF, 1), item(LOGICAL_MAXIMUM, 0x0001, 2), "-1..1"),
    (item(LOGICAL_MINIMUM, 0xFFFF, 2), item(LOGICAL_MAXIMUM, 0xFF, 1), "-1..-1"),
    (item(LOGICAL_MINIMUM, 0xFFFFFF00, 4), item(LOGICAL_MAXIMUM, 0x00, 1), "-256..0"),
    (item(LOGICAL_MINIMUM, 0x00FF, 2), item(LOGICAL_MAXIMUM, 0x0100, 2), "255..256"),   # 0x00FF is not negative
])
def test_logical_extents(minimum, maximum, expected):
    """A minimum is signed by the size of its item; a maximum only when the minimum is negative."""
    found = only_field(PAGE + BYTE + minimum + maximum + field())
    assert found["logical"] == expected
    # no physical extents: the logical ones
    assert found["physical"] == expected


@pytest.mark.parametrize("minimum,maximum", [(5, 4), (1, 0), (-1, -2), (-128, -129), (0x7FFF, 0x7FFE)])
def test_logical_range_error(minimum, maximum):
    descriptor = PAGE + BYTE + item(LOGICAL_MINIMUM, minimum) + item(LOGICAL_MAXIMUM, maximum)
    assert run(descriptor + field()).error == "LOGICAL_RANGE"
    assert run(descriptor + field()).measure["error"] == "LOGICAL_RANGE"
    # padding has no values: its extents are not looked at
    assert run(descriptor + item(MAIN_INPUT, CONSTANT)).error == "OK"


@pytest.mark.parametrize("physical,expected", [
    (item(PHYSICAL_MINIMUM, 0) + item(PHYSICAL_MAXIMUM, 0), "-10..10"),             # both 0: the logical ones
    (item(PHYSICAL_MINIMUM, 0) + item(PHYSICAL_MAXIMUM, 270, 2), "0..270"),
    (item(PHYSICAL_MINIMUM, -3175) + item(PHYSICAL_MAXIMUM, 3175), "-3175..3175"),  # the specification's 400 dpi mouse
    (item(PHYSICAL_MINIMUM, 0) + item(PHYSICAL_MAXIMUM, 0xFF, 1), "0..255"),
    (item(PHYSICAL_MAXIMUM, 100), "0..100"),
    (item(PHYSICAL_MINIMUM, -5), "-5..0"),
    (item(PHYSICAL_MINIMUM, 9) + item(PHYSICAL_MAXIMUM, 3), "9..3"),                # not ours to judge
])
def test_physical_extents(physical, expected):
    found = only_field(PAGE + BYTE + item(LOGICAL_MINIMUM, -10) + item(LOGICAL_MAXIMUM, 10) + physical + field())
    assert found["logical"] == "-10..10" and found["physical"] == expected


def test_physical_extents_revert():
    """Physical extents hold for later fields, and set back to 0 they stand for the logical ones again."""
    descriptor = b"".join([
        PAGE, BYTE, item(LOGICAL_MAXIMUM, 3), item(PHYSICAL_MAXIMUM, 270, 2), field(), field(),
        item(PHYSICAL_MAXIMUM, 0), item(LOGICAL_MAXIMUM, 7), field()])
    assert [f["physical"] for f in run(descriptor).fields] == ["0..270", "0..270", "0..7"]


@pytest.mark.parametrize("code", range(16))
def test_unit_exponent_nibble(code):
    """One octet from 0 to 15 is the four-bit code: 8 to 15 mean -8 to -1."""
    found = only_field(PAGE + BYTE + item(UNIT_EXPONENT, code, 1) + field())
    assert int(found["exponent"]) == (code if code < 8 else code - 16)


@pytest.mark.parametrize("exponent,expected", [
    (item(UNIT_EXPONENT, 0xFC, 1), -4), (item(UNIT_EXPONENT, 0x80, 1), -128), (item(UNIT_EXPONENT, 0x10, 1), 16),
    (item(UNIT_EXPONENT, 0x000E, 2), 14), (item(UNIT_EXPONENT, 0xFFFE, 2), -2), (item(UNIT_EXPONENT, 0xFFFFFFFD, 4), -3),
    (item(UNIT_EXPONENT, 0x0000000F, 4), 15), (item(UNIT_EXPONENT), 0), (b"", 0),
])
def test_unit_exponent_signed(exponent, expected):
    assert int(only_field(PAGE + BYTE + exponent + field())["exponent"]) == expected


@pytest.mark.parametrize("unit", [0x11, 0x14, 0xE121, 0x00F0D121, 0xFFFFFFFF])
def test_unit(unit):
    descriptor = PAGE + BYTE + item(UNIT, unit) + field() + item(UNIT, 0) + field()
    assert [f["unit"] for f in run(descriptor).fields] == [f"{unit:x}", "0"]


# ---- usages ----

def test_usage_page_at_the_main_item():
    """A usage takes the page that is current at its Main item, even one declared after it."""
    descriptor = item(USAGE_PAGE, 0x09) + BYTE + item(USAGE, 5) + item(USAGE_PAGE, 0x0C) + item(MAIN_INPUT, VARIABLE)
    assert only_field(descriptor)["usages"] == "000c:0005-0005"
    descriptor = BYTE + item(USAGE_MINIMUM, 1) + item(USAGE_PAGE, 7) + item(USAGE_MAXIMUM, 3) + item(MAIN_INPUT, 2)
    assert only_field(descriptor)["usages"] == "0007:0001-0003"


def test_usage_without_page():
    assert only_field(BYTE + field())["usages"] == "0000:0001-0001"


def test_extended_usages():
    """A four-octet usage names its page and keeps it, whatever the Usage Page is."""
    descriptor = b"".join([
        item(USAGE_PAGE, DESKTOP), item(REPORT_SIZE, 1), item(REPORT_COUNT, 16),
        item(USAGE, 0x30), item(USAGE, 0x000C0238, 4), item(USAGE, 0x31, 2),
        item(USAGE_MINIMUM, 0x00090001, 4), item(USAGE_MAXIMUM, 0x00090005, 4),
        item(USAGE, 0x00000007, 4), item(USAGE_PAGE, KEYBOARD), item(MAIN_INPUT, VARIABLE)])
    result = run(descriptor, "read:input:ffff", "find:input:000c0238", "find:input:00090003", "find:input:00070031",
                 "find:input:00000007", "find:input:00010030")
    (found,) = result.fields
    assert found["usages"] == "0007:0030-0030,000c:0238-0238x,0007:0031-0031,0009:0001-0005x,0000:0007-0007x"
    assert found["nusages"] == "9"
    expected = [usage(7, 0x30), usage(0x0C, 0x238), usage(7, 0x31), *[usage(9, n) for n in range(1, 6)], usage(0, 7)]
    # the last usage is that of the seven elements left
    assert [result.usages()[(0, n)] for n in range(16)] == expected + [usage(0, 7)] * 7
    assert [r.get("index") for r in result.all("found")] == ["1", None, "5", None, "2", None, "8", None, None]


@pytest.mark.parametrize("count,usages,expected", [
    (5, (1, 2, 3), [1, 2, 3, 3, 3]),          # fewer usages than elements: the last repeats
    (3, (1, 2, 3), [1, 2, 3]),
    (2, (1, 2, 3, 4), [1, 2]),                # more: the others carry no data
    (4, (9,), [9, 9, 9, 9]),
])
def test_usages_and_elements(count, usages, expected):
    descriptor = PAGE + item(REPORT_SIZE, 4) + item(REPORT_COUNT, count) + field(usages)
    result = run(descriptor, f"read:input:{'00' * 4}")
    assert [result.usages()[(0, n)] for n in range(count)] == [usage(DESKTOP, n) for n in expected]
    assert result.fields[0]["nusages"] == str(len(usages))


def test_usage_ranges_and_lists_mixed():
    descriptor = b"".join([
        PAGE, item(REPORT_SIZE, 1), item(REPORT_COUNT, 12),
        item(USAGE, 0x40), item(USAGE_MINIMUM, 0x10), item(USAGE_MAXIMUM, 0x13), item(USAGE, 0x41),
        item(USAGE_MINIMUM, 0x20), item(USAGE_MAXIMUM, 0x20), item(USAGE_MINIMUM, 0x300, 2), item(USAGE_MAXIMUM, 0x302, 2),
        item(MAIN_INPUT, VARIABLE)])
    result = run(descriptor, "read:input:0000", "find:input:00010012", "find:input:00010301", "find:input:00010041")
    (found,) = result.fields
    assert found["usages"] == ("0001:0040-0040,0001:0010-0013,0001:0041-0041,0001:0020-0020,0001:0300-0302")
    assert found["nusages"] == "10"
    ids = [0x40, 0x10, 0x11, 0x12, 0x13, 0x41, 0x20, 0x300, 0x301, 0x302, 0x302, 0x302]
    assert [result.usages()[(0, n)] for n in range(12)] == [usage(DESKTOP, n) for n in ids]
    assert [r["index"] for r in result.all("found") if "index" in r] == ["3", "8", "5"]


def test_usage_range_in_either_order():
    """A Usage Maximum before its Minimum makes the same run."""
    descriptor = PAGE + BYTE + item(USAGE_MAXIMUM, 9) + item(USAGE_MINIMUM, 4) + item(MAIN_INPUT, 0)
    assert only_field(descriptor)["usages"] == "0001:0004-0009"


@pytest.mark.parametrize("usages", [
    item(USAGE_MINIMUM, 3), item(USAGE_MAXIMUM, 3), item(USAGE_MINIMUM, 3) + item(USAGE_MINIMUM, 4),
    item(USAGE_MAXIMUM, 3) + item(USAGE_MAXIMUM, 4)])
def test_unpaired_usage_range_is_dropped(usages):
    """Half a range names no usage: the item is padding, and nothing is left over for the next."""
    result = run(PAGE + BYTE + usages + item(MAIN_INPUT, VARIABLE) + item(USAGE_MAXIMUM, 9) + item(MAIN_INPUT, VARIABLE))
    assert result.error == "OK" and result.fields == [] and result.report(INPUT)["bits"] == "16"


def test_second_usage_minimum_replaces_the_first():
    descriptor = PAGE + BYTE + item(USAGE_MINIMUM, 3) + item(USAGE_MINIMUM, 5) + item(USAGE_MAXIMUM, 6) + item(MAIN_INPUT)
    assert only_field(descriptor)["usages"] == "0001:0005-0006"


@pytest.mark.parametrize("usages", [
    item(USAGE_MINIMUM, 5) + item(USAGE_MAXIMUM, 4),
    item(USAGE_MINIMUM, 0x00090001, 4) + item(USAGE_MAXIMUM, 3),          # only one extended
    item(USAGE_MINIMUM, 1) + item(USAGE_MAXIMUM, 0x00090003, 4),
    item(USAGE_MINIMUM, 0x00090001, 4) + item(USAGE_MAXIMUM, 0x000A0003, 4),  # two pages
    item(USAGE_MINIMUM, 0x00090005, 4) + item(USAGE_MAXIMUM, 0x00090004, 4),
])
def test_usage_range_error(usages):
    result = run(PAGE + BYTE + usages + item(MAIN_INPUT, VARIABLE))
    assert result.error == "USAGE_RANGE" and result.measure["error"] == "USAGE_RANGE"
    assert result.counts() == (0, 0, 0, 0)


def test_full_usage_range():
    found = only_field(item(USAGE_PAGE, 0xFFFF, 2) + BYTE + item(USAGE_MINIMUM, 0) + item(USAGE_MAXIMUM, 0xFFFF, 2)
                       + item(MAIN_INPUT), "find:input:ffffffff", "find:input:ffff0000")
    assert found["usages"] == "ffff:0000-ffff" and found["nusages"] == "65536"


@pytest.mark.parametrize("page", [0x10000, 0xFFFFFFFF, 0x00010001])
def test_usage_page_error(page):
    result = run(item(USAGE_PAGE, page, 4) + BYTE + field())
    assert result.error == "USAGE_PAGE" and result.measure["error"] == "USAGE_PAGE"


# ---- delimiters ----

OPEN, CLOSE = item(DELIMITER, 1), item(DELIMITER, 0)


def test_delimited_usages():
    """Of a set of alternative usages the first is kept."""
    descriptor = b"".join([
        PAGE, item(REPORT_SIZE, 8), item(REPORT_COUNT, 3),
        OPEN, item(USAGE, 0x30), item(USAGE, 0x33), item(USAGE_MINIMUM, 1), item(USAGE_MAXIMUM, 2), CLOSE,
        item(USAGE, 0x31),
        OPEN, item(USAGE_MINIMUM, 0x40), item(USAGE_MAXIMUM, 0x41), item(USAGE, 0x35), CLOSE,
        item(MAIN_INPUT, VARIABLE), item(USAGE_MAXIMUM, 0x50), item(USAGE_MINIMUM, 0x50), item(MAIN_INPUT, VARIABLE)])
    result = run(descriptor)
    assert result.error == "OK"
    assert [f["usages"] for f in result.fields] == ["0001:0030-0030,0001:0031-0031,0001:0040-0041", "0001:0050-0050"]


def test_empty_delimited_set():
    assert only_field(PAGE + BYTE + OPEN + CLOSE + field())["usages"] == "0001:0001-0001"


@pytest.mark.parametrize("items", [
    OPEN + OPEN, CLOSE, OPEN + item(USAGE, 1) + CLOSE + CLOSE, OPEN + item(USAGE, 1), item(DELIMITER, 2),
    OPEN + item(DELIMITER, 2), item(DELIMITER),
], ids=["nested", "close", "close-twice", "left-open", "value-2", "value-2-inside", "no-data"])
def test_delimiter_error(items):
    result = run(PAGE + BYTE + items + item(MAIN_INPUT, VARIABLE))
    assert result.error == "DELIMITER" and result.measure["error"] == "DELIMITER"


def test_delimiter_left_open_at_a_collection():
    assert run(PAGE + OPEN + item(USAGE, 2) + item(COLLECTION, APPLICATION) + item(END_COLLECTION)).error == "DELIMITER"


# ---- collections ----

def test_nested_collections():
    descriptor = b"".join([
        PAGE, BYTE,
        item(USAGE, 2), item(COLLECTION, APPLICATION),
        field((0x30,)),
        item(USAGE, 1), item(COLLECTION, PHYSICAL),
        item(USAGE, 0x000C0001, 4), item(USAGE, 9), item(COLLECTION, LOGICAL), field((0x31,)), item(END_COLLECTION),
        field((0x32,)),
        item(COLLECTION, 0x80), field((0x33,)), item(END_COLLECTION),
        item(END_COLLECTION),
        field((0x34,)),
        item(END_COLLECTION),
        field((0x35,)),
        item(USAGE, 6), item(COLLECTION, 0x1FF, 2), field((0x36,)), item(END_COLLECTION)])
    result = run(descriptor)
    assert result.error == "OK"
    assert [(c["type"], c["usage"], c["parent"]) for c in result.collections] == [
        ("1", "00010002", "-"), ("0", "00010001", "0"), ("2", "000c0001", "1"), ("128", "00000000", "1"),
        ("255", "00010006", "-")]
    assert [(f["collection"], f["application"]) for f in result.fields] == [
        ("0", "00010002"), ("2", "00010002"), ("1", "00010002"), ("3", "00010002"), ("0", "00010002"),
        ("-", "00000000"), ("4", "00010006")]


@pytest.mark.parametrize("depth", [1, 2, 50, 1000])
def test_deep_collections(depth):
    descriptor = PAGE + BYTE + (item(USAGE, 7) + item(COLLECTION, LOGICAL)) * depth + field() + item(END_COLLECTION) * depth
    result = run(descriptor)
    assert result.error == "OK" and len(result.collections) == depth
    assert [c["parent"] for c in result.collections] == ["-"] + [str(n) for n in range(depth - 1)]
    assert (result.fields[0]["collection"], result.fields[0]["application"]) == (str(depth - 1), "00010007")


@pytest.mark.parametrize("descriptor,expected", [
    (item(END_COLLECTION), "COLLECTION_END"),
    (item(COLLECTION, 1) + item(END_COLLECTION) + item(END_COLLECTION), "COLLECTION_END"),
    (item(COLLECTION, 1), "COLLECTION_OPEN"),
    (item(COLLECTION, 1) + item(COLLECTION, 0) + item(END_COLLECTION), "COLLECTION_OPEN"),
    (item(COLLECTION, 1) * 300 + item(END_COLLECTION) * 299, "COLLECTION_OPEN"),
    (item(COLLECTION, 1) * 300 + item(END_COLLECTION) * 301, "COLLECTION_END"),
])
def test_collection_error(descriptor, expected):
    result = run(descriptor)
    assert result.error == expected and result.measure["error"] == expected and result.counts() == (0, 0, 0, 0)
    # the same with no room for the collections at all
    assert run(descriptor, "room:0,0,0,0").error == expected


def test_collection_uses_up_usages():
    """The usages before a Collection are its own; the first names it, and none is left for the next field."""
    descriptor = PAGE + BYTE + item(USAGE, 2) + item(USAGE, 3) + item(COLLECTION, 1) + item(MAIN_INPUT, 2) + field((4,)) \
        + item(USAGE, 5) + item(END_COLLECTION) + item(MAIN_INPUT, 2)
    result = run(descriptor)
    assert result.collections[0]["usage"] == "00010002"
    assert [(f["offset"], f["usages"]) for f in result.fields] == [("8", "0001:0004-0004")]
    assert result.report(INPUT)["bits"] == "24"
    # the two usages of the collection need room only while it is read
    assert result.counts() == (1, 1, 1, 1) and result.counts(result.measure) == (1, 2, 1, 1)


# ---- reports ----

def test_padding_and_constants():
    """An item without usages only lengthens its report; a constant one with usages is a field."""
    descriptor = b"".join([
        PAGE, item(REPORT_SIZE, 3), item(REPORT_COUNT, 1), item(MAIN_INPUT, CONSTANT), field((1,)),
        item(REPORT_SIZE, 2), item(MAIN_INPUT, VARIABLE), item(REPORT_SIZE, 7), field((2,), flags=CONSTANT | VARIABLE),
        item(REPORT_SIZE, 1), item(MAIN_INPUT, CONSTANT), field((3,))])
    result = run(descriptor)
    assert [(f["offset"], f["size"], f["flags"]) for f in result.fields] == [
        ("3", "3", "002"), ("8", "7", "003"), ("16", "1", "002")]
    assert (result.report(INPUT)["bits"], result.report(INPUT)["length"]) == ("17", "3")


@pytest.mark.parametrize("size,count", [(0, 5), (5, 0), (0, 0), (0, 0xFFFFFFFF), (0xFFFFFFFF, 0)])
def test_nothing_sized_item(size, count):
    """An item of no size or no count makes no field and no report, and uses up its usages."""
    descriptor = PAGE + item(REPORT_SIZE, size) + item(REPORT_COUNT, count) + field() + BYTE + item(MAIN_INPUT, 2)
    result = run(descriptor)
    assert result.error == "OK" and result.fields == []
    assert result.report(INPUT)["bits"] == "8"
    assert run(PAGE + item(REPORT_SIZE, size) + item(REPORT_COUNT, count) + field()).reports == []


@pytest.mark.parametrize("flags", [0x000, 0x001, 0x002, 0x006, 0x042, 0x0A2, 0x100, 0x1FF])
@pytest.mark.parametrize("kind", [INPUT, OUTPUT, FEATURE])
def test_flags_and_kinds(kind, flags):
    found = only_field(PAGE + BYTE + field(kind=kind, flags=flags))
    assert found["kind"] == kind and int(found["flags"], 16) == flags


def test_flags_above_sixteen_bits_are_dropped():
    assert only_field(PAGE + BYTE + item(USAGE, 1) + item(MAIN_INPUT, 0xABCD0102, 4))["flags"] == "102"


def test_kinds_have_reports_of_their_own():
    descriptor = PAGE + BYTE + field() + field(kind=OUTPUT) + field(kind=FEATURE) + item(REPORT_SIZE, 4) \
        + field(kind=FEATURE) + field() + field(kind=OUTPUT)
    result = run(descriptor, "length:input:0", "length:output:0", "length:feature:0", "length:input:1")
    assert [(f["kind"], f["offset"]) for f in result.fields] == [
        (INPUT, "0"), (OUTPUT, "0"), (FEATURE, "0"), (FEATURE, "8"), (INPUT, "8"), (OUTPUT, "8")]
    assert [(r["kind"], r["bits"], r["length"]) for r in result.reports] == [
        (INPUT, "12", "2"), (OUTPUT, "12", "2"), (FEATURE, "12", "2")]
    assert [(r["word0"], r["found"]) for r in result.all("length")] == [("2", "1"), ("2", "1"), ("2", "1"), ("0", "0")]


def test_report_ids():
    """Fields go to the report of the current ID and their own kind; an ID can come back."""
    descriptor = b"".join([
        PAGE, BYTE,
        item(REPORT_ID, 1), field((1,)), field((2,), OUTPUT),
        item(REPORT_ID, 2), field((3,)), item(REPORT_SIZE, 4), field((4,)),
        item(REPORT_ID, 1), field((5,)), field((6,), FEATURE),
        item(REPORT_ID, 255), field((7,), FEATURE), item(REPORT_ID, 2), field((8,), OUTPUT)])
    result = run(descriptor, "length:input:1", "length:input:2", "length:feature:255", "length:feature:2",
                 "length:input:0", "read:input:-", "read:input:01", "read:input:01aa", "read:input:01aa0b")
    assert result.error == "OK" and result.parse["ids"] == "1"
    assert [(f["kind"], f["id"], f["offset"]) for f in result.fields] == [
        (INPUT, "1", "0"), (OUTPUT, "1", "0"), (INPUT, "2", "0"), (INPUT, "2", "8"), (INPUT, "1", "8"),
        (FEATURE, "1", "0"), (FEATURE, "255", "0"), (OUTPUT, "2", "0")]
    assert [(r["kind"], r["id"], r["bits"], r["length"]) for r in result.reports] == [
        (INPUT, "1", "12", "3"), (OUTPUT, "1", "8", "2"), (INPUT, "2", "12", "3"), (FEATURE, "1", "4", "2"),
        (FEATURE, "255", "4", "2"), (OUTPUT, "2", "4", "2")]
    assert [r["word0"] for r in result.all("length")] == ["3", "3", "2", "0", "0"]
    reads = result.all("read")
    # an empty report cannot hold its ID
    assert reads[0]["word0"] == "rejected"
    assert [(r["id"], r["length"]) for r in reads[1:]] == [("1", "0"), ("1", "1"), ("1", "2")]
    assert result.values() == {(0, 0): 0xAA, (4, 0): 0x0B}


def test_fields_before_the_first_report_id():
    """Fields declared before any Report ID are a report with the ID 0, and all reports carry an ID octet."""
    result = run(PAGE + BYTE + field((1,)) + item(REPORT_ID, 3) + field((2,)), "length:input:0", "length:input:3")
    assert result.parse["ids"] == "1"
    assert [(r["id"], r["length"]) for r in result.reports] == [("0", "2"), ("3", "2")]
    assert [r["word0"] for r in result.all("length")] == ["2", "2"]


def test_report_id_alone_turns_ids_on():
    result = run(PAGE + BYTE + field() + item(REPORT_ID, 9), "length:input:0")
    assert result.parse["ids"] == "1" and result.one("length")["word0"] == "2"


@pytest.mark.parametrize("report_id", [item(REPORT_ID, 0), item(REPORT_ID), item(REPORT_ID, 256), item(REPORT_ID, 0xFFFFFFFF),
                                       item(REPORT_ID, 0x100, 4)])
def test_report_id_error(report_id):
    result = run(PAGE + BYTE + report_id + field())
    assert result.error == "REPORT_ID" and result.measure["error"] == "REPORT_ID"


def test_all_report_ids():
    """Every ID from 1 to 255, for every kind."""
    descriptor = PAGE + BYTE + b"".join(
        item(REPORT_ID, n) + field() + field(kind=OUTPUT) + field(kind=FEATURE) for n in range(1, 256))
    result = run(descriptor, "length:feature:200")
    assert result.error == "OK" and result.counts() == (765, 765, 0, 765)
    assert result.one("length")["word0"] == "2"


# ---- Push and Pop ----

def test_push_pop_restores_every_global():
    changed = b"".join([
        item(USAGE_PAGE, 0x0C), item(LOGICAL_MINIMUM, -5), item(LOGICAL_MAXIMUM, 5), item(PHYSICAL_MINIMUM, -50),
        item(PHYSICAL_MAXIMUM, 50), item(UNIT_EXPONENT, 3), item(UNIT, 0x11), item(REPORT_SIZE, 4), item(REPORT_COUNT, 2),
        item(REPORT_ID, 7)])
    original = b"".join([
        PAGE, item(LOGICAL_MINIMUM, 1), item(LOGICAL_MAXIMUM, 100), item(PHYSICAL_MINIMUM, 10),
        item(PHYSICAL_MAXIMUM, 1000, 2), item(UNIT_EXPONENT, 0x0E), item(UNIT, 0x14), item(REPORT_SIZE, 16),
        item(REPORT_COUNT, 3), item(REPORT_ID, 4)])
    result = run(original + field() + item(PUSH) + changed + field() + item(POP) + field())
    assert result.error == "OK"
    first, inside, after = result.fields
    names = ("id", "size", "count", "logical", "physical", "unit", "exponent", "usages")
    assert [first[n] for n in names] == ["4", "16", "3", "1..100", "10..1000", "14", "-2", "0001:0001-0001"]
    assert [inside[n] for n in names] == ["7", "4", "2", "-5..5", "-50..50", "11", "3", "000c:0001-0001"]
    assert [after[n] for n in names] == [first[n] for n in names]
    assert after["offset"] == "48"


def test_push_does_not_save_usages():
    """Local items are not part of what Push saves: they wait for the next Main item."""
    descriptor = PAGE + BYTE + item(USAGE, 1) + item(PUSH) + item(USAGE, 2) + item(POP) + item(MAIN_INPUT, VARIABLE)
    assert only_field(descriptor)["usages"] == "0001:0001-0001,0001:0002-0002"


@pytest.mark.parametrize("depth", [1, 2, 3, 4])
def test_push_depth(depth):
    descriptor = PAGE + BYTE
    for level in range(depth):
        descriptor += item(PUSH) + item(REPORT_SIZE, level + 1)
    descriptor += field() + (item(POP) + field()) * depth
    result = run(descriptor)
    assert result.error == "OK"
    assert [f["size"] for f in result.fields] == [str(depth)] + [str(n) for n in range(depth - 1, 0, -1)] + ["8"]


@pytest.mark.parametrize("descriptor,expected", [
    (item(PUSH) * 5, "PUSH"), (item(PUSH) * 100, "PUSH"), (item(POP), "POP"),
    (item(PUSH) + item(POP) + item(POP), "POP"), (item(PUSH) * 4 + item(POP) * 5, "POP"),
    (item(PUSH) * 4 + item(POP) + item(PUSH) * 2, "PUSH"),
])
def test_push_pop_error(descriptor, expected):
    result = run(descriptor + PAGE + BYTE + field())
    assert result.error == expected and result.measure["error"] == expected


def test_push_left_open_is_fine():
    assert run(item(PUSH) * 4 + SIMPLE).error == "OK"


# ---- the caller's tables ----

ROOMY = b"".join([
    PAGE, BYTE, item(USAGE, 2), item(COLLECTION, APPLICATION), item(USAGE, 1), item(COLLECTION, PHYSICAL),
    field((0x30, 0x31)), field((0x38,), OUTPUT), item(USAGE_MINIMUM, 1), item(USAGE_MAXIMUM, 3), item(MAIN_FEATURE, 2),
    item(END_COLLECTION), item(END_COLLECTION)])
ROOMY_NEEDS = (3, 4, 2, 3)


def test_measure_is_what_parse_needs():
    result = run(ROOMY)
    assert result.measure["error"] == "OK" and result.counts(result.measure) == ROOMY_NEEDS
    assert result.error == "OK" and result.counts() == ROOMY_NEEDS


@pytest.mark.parametrize("table", range(4))
@pytest.mark.parametrize("missing", [1, 2, 4])
def test_no_room(table, missing):
    """One table too small: no result, and nothing written past its end."""
    room = list(ROOMY_NEEDS)
    room[table] = max(0, room[table] - missing)
    result = run(ROOMY, "room:" + ",".join(map(str, room)))
    assert result.error == "NO_ROOM" and result.counts() == (0, 0, 0, 0)
    assert result.fields == [] and result.collections == [] and result.reports == []


@pytest.mark.parametrize("room", [(0, 0, 0, 0), (1, 1, 1, 1), (0, 100, 100, 100), (100, 0, 100, 100), (100, 100, 0, 100),
                                  (100, 100, 100, 0), (2, 3, 1, 2)])
def test_no_room_at_all(room):
    assert run(ROOMY, "room:" + ",".join(map(str, room))).error == "NO_ROOM"


@pytest.mark.parametrize("extra", [(0, 0, 0, 0), (1, 0, 0, 0), (0, 1, 0, 0), (0, 0, 1, 0), (0, 0, 0, 1), (50, 50, 50, 50)])
def test_more_room_than_needed(extra):
    room = [need + more for need, more in zip(ROOMY_NEEDS, extra)]
    result = run(ROOMY, "room:" + ",".join(map(str, room)))
    assert result.error == "OK" and result.counts() == ROOMY_NEEDS
    assert [f.line for f in result.fields] == [f.line for f in run(ROOMY).fields]


def test_usage_room_counts_the_item_being_read():
    """Five usages before a collection need room for five, though no field keeps them."""
    descriptor = PAGE + b"".join(item(USAGE, n) for n in range(1, 6)) + item(COLLECTION, 1) + BYTE + field() \
        + item(END_COLLECTION)
    result = run(descriptor)
    assert result.counts(result.measure) == (1, 5, 1, 1) and result.counts() == (1, 1, 1, 1)
    assert run(descriptor, "room:1,4,1,1").error == "NO_ROOM"
    assert run(descriptor, "room:1,5,1,1").error == "OK"


def test_error_wins_over_no_room():
    """What is wrong with a descriptor is said even when the tables are too small for it."""
    assert run(ROOMY + item(POP), "room:0,0,0,0").error == "POP"
    assert run(ROOMY[:-1], "room:1,1,1,1").error == "COLLECTION_OPEN"


def test_usage_named_zero():
    """A usage ID of 0 is kept as it is."""
    found = only_field(PAGE + BYTE + item(USAGE, 0) + item(MAIN_INPUT, VARIABLE), "find:input:00010000")
    assert found["usages"] == "0001:0000-0000"
    assert usage(DESKTOP, 0) == 0x00010000
