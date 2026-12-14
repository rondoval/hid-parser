# SPDX-License-Identifier: MPL-2.0
"""The example descriptors of the HID specification: sections 5.4, 6.2.2 and 8.5, and
appendices B, D and E."""
import itertools

import pytest

from support import (APPLICATION, BUTTON, COLLECTION, CONSTANT, DATA_ARRAY, DATA_VARIABLE, DESKTOP,
                     END_COLLECTION, INPUT, KEYBOARD, LED, LOGICAL_MAXIMUM, LOGICAL_MINIMUM, MAIN_INPUT, MAIN_OUTPUT,
                     NULL_STATE, OUTPUT, PHYSICAL, PHYSICAL_MAXIMUM, PHYSICAL_MINIMUM, POP, PUSH, RELATIVE,
                     REPORT_COUNT, REPORT_ID, REPORT_SIZE, UNIT, USAGE, USAGE_MAXIMUM, USAGE_MINIMUM, USAGE_PAGE,
                     hexa, item, run, usage)

# Appendix E.6 and E.10, octet for octet.
KEYBOARD_E6 = bytes.fromhex(
    "05010906a101050719e029e71500250175019508810295017508810195057501050819012905"
    "910295017503910195067508150025650507190029658100c0")
MOUSE_E10 = bytes.fromhex(
    "05010902a1010901a1000509190129031500250195037501810295017505810105010930093115812"
    "57f750895028106c0c0")

# Appendix B.1: the boot keyboard, whose key array spans 0 to 255.
KEYBOARD_B1 = b"".join([
    item(USAGE_PAGE, DESKTOP), item(USAGE, 6), item(COLLECTION, APPLICATION),
    item(REPORT_SIZE, 1), item(REPORT_COUNT, 8), item(USAGE_PAGE, KEYBOARD),
    item(USAGE_MINIMUM, 224), item(USAGE_MAXIMUM, 231), item(LOGICAL_MINIMUM, 0), item(LOGICAL_MAXIMUM, 1),
    item(MAIN_INPUT, DATA_VARIABLE),
    item(REPORT_COUNT, 1), item(REPORT_SIZE, 8), item(MAIN_INPUT, CONSTANT),
    item(REPORT_COUNT, 5), item(REPORT_SIZE, 1), item(USAGE_PAGE, LED),
    item(USAGE_MINIMUM, 1), item(USAGE_MAXIMUM, 5), item(MAIN_OUTPUT, DATA_VARIABLE),
    item(REPORT_COUNT, 1), item(REPORT_SIZE, 3), item(MAIN_OUTPUT, CONSTANT),
    item(REPORT_COUNT, 6), item(REPORT_SIZE, 8), item(LOGICAL_MINIMUM, 0), item(LOGICAL_MAXIMUM, 255, 2),
    item(USAGE_PAGE, KEYBOARD), item(USAGE_MINIMUM, 0), item(USAGE_MAXIMUM, 255), item(MAIN_INPUT, DATA_ARRAY),
    item(END_COLLECTION)])

# Appendix B.2: the boot mouse.
MOUSE_B2 = b"".join([
    item(USAGE_PAGE, DESKTOP), item(USAGE, 2), item(COLLECTION, APPLICATION),
    item(USAGE, 1), item(COLLECTION, PHYSICAL),
    item(REPORT_COUNT, 3), item(REPORT_SIZE, 1), item(USAGE_PAGE, BUTTON),
    item(USAGE_MINIMUM, 1), item(USAGE_MAXIMUM, 3), item(LOGICAL_MINIMUM, 0), item(LOGICAL_MAXIMUM, 1),
    item(MAIN_INPUT, DATA_VARIABLE),
    item(REPORT_COUNT, 1), item(REPORT_SIZE, 5), item(MAIN_INPUT, CONSTANT),
    item(REPORT_SIZE, 8), item(REPORT_COUNT, 2), item(USAGE_PAGE, DESKTOP), item(USAGE, 0x30), item(USAGE, 0x31),
    item(LOGICAL_MINIMUM, -127), item(LOGICAL_MAXIMUM, 127), item(MAIN_INPUT, DATA_VARIABLE | RELATIVE),
    item(END_COLLECTION), item(END_COLLECTION)])



def mouse_85(padding):
    """Section 8.5: a mouse whose one report has the ID 0x0A, with a choice of padding items."""
    return b"".join([
        item(USAGE_PAGE, DESKTOP), item(USAGE, 2), item(COLLECTION, APPLICATION),
        item(USAGE, 1), item(COLLECTION, PHYSICAL), item(REPORT_ID, 0x0A),
        item(USAGE, 0x30), item(USAGE, 0x31), item(LOGICAL_MINIMUM, -127), item(LOGICAL_MAXIMUM, 127),
        item(REPORT_SIZE, 8), item(REPORT_COUNT, 2), item(MAIN_INPUT, DATA_VARIABLE | RELATIVE),
        item(LOGICAL_MINIMUM, 0), item(LOGICAL_MAXIMUM, 1), item(REPORT_COUNT, 3), item(REPORT_SIZE, 1),
        item(USAGE_PAGE, BUTTON), item(USAGE_MINIMUM, 1), item(USAGE_MAXIMUM, 3), item(MAIN_INPUT, DATA_VARIABLE),
        *padding, item(MAIN_INPUT, CONSTANT),
        item(END_COLLECTION), item(END_COLLECTION)])


# 8.5 as it was meant, and as it is printed: the padding's Report Count is still the buttons' 3.
MOUSE_85 = mouse_85([item(REPORT_SIZE, 5), item(REPORT_COUNT, 1)])
MOUSE_85_AS_PRINTED = mouse_85([item(REPORT_SIZE, 5)])

DEGREES = 0x14  # English rotation, length to the power of one


def joystick(last_buttons):
    """Appendix D.1 with a choice of the two items before the fourth Input."""
    return b"".join([
        item(USAGE_PAGE, DESKTOP), item(USAGE, 4), item(COLLECTION, APPLICATION),
        item(USAGE_PAGE, DESKTOP), item(USAGE, 1), item(COLLECTION, PHYSICAL),
        item(LOGICAL_MINIMUM, -127), item(LOGICAL_MAXIMUM, 127), item(REPORT_SIZE, 8), item(REPORT_COUNT, 2),
        item(PUSH),
        item(USAGE, 0x30), item(USAGE, 0x31), item(MAIN_INPUT, DATA_VARIABLE),
        item(USAGE, 0x39), item(LOGICAL_MINIMUM, 0), item(LOGICAL_MAXIMUM, 3),
        item(PHYSICAL_MINIMUM, 0), item(PHYSICAL_MAXIMUM, 270, 2), item(UNIT, DEGREES),
        item(REPORT_COUNT, 1), item(REPORT_SIZE, 4), item(MAIN_INPUT, DATA_VARIABLE | NULL_STATE),
        item(LOGICAL_MINIMUM, 0), item(LOGICAL_MAXIMUM, 1), item(REPORT_COUNT, 2), item(REPORT_SIZE, 1),
        item(USAGE_PAGE, BUTTON), item(USAGE_MINIMUM, 1), item(USAGE_MAXIMUM, 2), item(UNIT, 0),
        item(MAIN_INPUT, DATA_VARIABLE),
        item(END_COLLECTION),
        *last_buttons, item(MAIN_INPUT, DATA_VARIABLE),
        item(POP),
        item(USAGE, 0x36), item(REPORT_COUNT, 1), item(MAIN_INPUT, DATA_VARIABLE),
        item(END_COLLECTION)])


# D.1 as it was meant, and as it is printed: with two Usage Minimum items and no Maximum.
JOYSTICK_D1 = joystick([item(USAGE_MINIMUM, 3), item(USAGE_MAXIMUM, 4)])
JOYSTICK_D1_AS_PRINTED = joystick([item(USAGE_MINIMUM, 3), item(USAGE_MINIMUM, 4)])


@pytest.mark.parametrize("descriptor,key_last", [(KEYBOARD_E6, 101), (KEYBOARD_B1, 255)], ids=["E.6", "B.1"])
def test_keyboard_tables(descriptor, key_last):
    result = run(descriptor)
    assert result.error == "OK" and result.measure["error"] == "OK"
    assert result.counts() == result.counts(result.measure) == (3, 3, 1, 2)
    assert result.parse["ids"] == "0"
    (collection,) = result.collections
    assert (collection["type"], collection["usage"], collection["parent"]) == ("1", "00010006", "-")
    assert result.report(INPUT)["bits"] == "64" and result.report(INPUT)["length"] == "8"
    assert result.report(OUTPUT)["bits"] == "8" and result.report(OUTPUT)["length"] == "1"
    assert result.report("feature") is None
    modifiers, leds, keys = result.fields
    assert (modifiers["kind"], modifiers["offset"], modifiers["size"], modifiers["count"]) == (INPUT, "0", "1", "8")
    assert modifiers["flags"] == "002" and modifiers["logical"] == "0..1" and modifiers["usages"] == "0007:00e0-00e7"
    assert (leds["kind"], leds["offset"], leds["size"], leds["count"]) == (OUTPUT, "0", "1", "5")
    assert leds["usages"] == "0008:0001-0005" and leds["nusages"] == "5"
    assert (keys["kind"], keys["offset"], keys["size"], keys["count"], keys["flags"]) == (INPUT, "16", "8", "6", "000")
    assert keys["logical"] == f"0..{key_last}" and keys["usages"] == f"0007:0000-{key_last:04x}"
    assert keys["nusages"] == str(key_last + 1)
    for field in result.fields:
        assert field["collection"] == "0" and field["application"] == "00010006" and field["id"] == "0"


# Section 8.3: the reports of ALT+CTRL+DEL, modifier byte and the one array byte.
@pytest.mark.parametrize("modifiers,key", [(0b00000100, 0), (0b00010100, 0), (0b00010100, 0x4C), (0b00010100, 0),
                                           (0b00000100, 0), (0, 0)])
@pytest.mark.parametrize("descriptor", [KEYBOARD_E6, KEYBOARD_B1], ids=["E.6", "B.1"])
def test_keyboard_report(descriptor, modifiers, key):
    result = run(descriptor, f"read:input:{hexa([modifiers, 0, key, 0, 0, 0, 0, 0])}")
    assert result.one("read")["id"] == "0" and result.one("read")["length"] == "8"
    values = result.values()
    usages = result.usages()
    for bit in range(8):
        assert values[(0, bit)] == (modifiers >> bit) & 1
        assert usages[(0, bit)] == usage(KEYBOARD, 0xE0 + bit)
    assert result.usages("array") == {(2, 0): usage(KEYBOARD, key), **{(2, n): usage(KEYBOARD, 0) for n in range(1, 6)}}
    assert result.short() == {(0, 8), (2, 6)}


@pytest.mark.parametrize("keys", [[4, 5, 6, 7, 8, 9], [1, 1, 1, 1, 1, 1], [0x65, 0, 0x04, 0, 0, 0x1D]])
def test_keyboard_key_array(keys):
    result = run(KEYBOARD_E6, f"read:input:{hexa([0, 0, *keys])}")
    assert result.usages("array") == {(2, n): usage(KEYBOARD, key) for n, key in enumerate(keys)}


def test_keyboard_key_out_of_range():
    """An index outside the logical extents selects nothing; inside B.1's wider ones it selects a key."""
    assert run(KEYBOARD_E6, "read:input:0000660000000000").usages("array")[(2, 0)] == 0
    assert run(KEYBOARD_B1, "read:input:0000660000000000").usages("array")[(2, 0)] == usage(KEYBOARD, 0x66)
    assert run(KEYBOARD_B1, "read:input:0000ff0000000000").usages("array")[(2, 0)] == usage(KEYBOARD, 0xFF)


@pytest.mark.parametrize("leds", list(itertools.product([0, 1], repeat=5)))
@pytest.mark.parametrize("descriptor", [KEYBOARD_E6, KEYBOARD_B1], ids=["E.6", "B.1"])
def test_keyboard_leds(descriptor, leds):
    """Appendix B.1's output report: Num Lock is bit 0, Kana bit 4, the padding stays 0."""
    pairs = ",".join(f"{usage(LED, n + 1):08x}={on}" for n, on in enumerate(leds))
    built = run(descriptor, f"build:output:0:{pairs}").one("built")["word0"]
    assert built == hexa([sum(on << n for n, on in enumerate(leds))])


@pytest.mark.parametrize("descriptor", [MOUSE_E10, MOUSE_B2], ids=["E.10", "B.2"])
def test_mouse_tables(descriptor):
    result = run(descriptor)
    assert result.error == "OK"
    assert result.counts() == result.counts(result.measure) == (2, 3, 2, 1)
    application, pointer = result.collections
    assert (application["type"], application["usage"], application["parent"]) == ("1", "00010002", "-")
    assert (pointer["type"], pointer["usage"], pointer["parent"]) == ("0", "00010001", "0")
    assert result.report(INPUT)["bits"] == "24" and result.report(INPUT)["length"] == "3"
    buttons, axes = result.fields
    assert (buttons["offset"], buttons["size"], buttons["count"], buttons["flags"]) == ("0", "1", "3", "002")
    assert buttons["usages"] == "0009:0001-0003" and buttons["logical"] == "0..1"
    assert (axes["offset"], axes["size"], axes["count"], axes["flags"]) == ("8", "8", "2", "006")
    assert axes["usages"] == "0001:0030-0030,0001:0031-0031" and axes["logical"] == "-127..127"
    assert axes["physical"] == "-127..127"
    for field in result.fields:
        assert field["collection"] == "1" and field["application"] == "00010002"


@pytest.mark.parametrize("buttons,x,y", [(0, 0, 0), (1, 1, -1), (2, 127, -127), (4, -128, 5), (7, -1, 100),
                                         (5, 0x7F, 0x80 - 256)])
@pytest.mark.parametrize("descriptor", [MOUSE_E10, MOUSE_B2], ids=["E.10", "B.2"])
def test_mouse_report(descriptor, buttons, x, y):
    result = run(descriptor, f"read:input:{hexa([buttons | 0xF8, x & 0xFF, y & 0xFF])}")
    values = result.values()
    assert [values[(0, n)] for n in range(3)] == [(buttons >> n) & 1 for n in range(3)]
    assert (values[(1, 0)], values[(1, 1)]) == (x, y)
    assert result.usages()[(1, 0)] == usage(DESKTOP, 0x30) and result.usages()[(1, 1)] == usage(DESKTOP, 0x31)
    in_range = {(int(r["field"]), int(r["element"])): r["inrange"] for r in result.all("value")}
    assert in_range[(1, 0)] == ("1" if -127 <= x <= 127 else "0")


def test_mouse_longer_report():
    """Appendix B: a device may append to the boot report; what is appended is not looked at."""
    result = run(MOUSE_B2, "read:input:01020304050607")
    assert result.values() == {(0, 0): 1, (0, 1): 0, (0, 2): 0, (1, 0): 2, (1, 1): 3}


def test_report_id_example():
    """Section 8.5: X and Y, three buttons and five bits of padding in report 0x0A."""
    result = run(MOUSE_85, "read:input:0a05fb06", "read:input:0b05fb06", "length:input:10", "length:input:0")
    assert result.error == "OK" and result.parse["ids"] == "1"
    (report,) = result.reports
    assert (report["kind"], report["id"], report["bits"], report["length"]) == (INPUT, "10", "24", "4")
    axes, buttons = result.fields
    assert (axes["id"], axes["offset"], axes["size"], axes["count"], axes["logical"]) == ("10", "0", "8", "2", "-127..127")
    assert (buttons["id"], buttons["offset"], buttons["size"], buttons["count"]) == ("10", "16", "1", "3")
    assert buttons["usages"] == "0009:0001-0003"
    first, second = result.all("read")
    assert first["id"] == "10" and second["id"] == "11"
    # only the first report's ID is one the descriptor has
    assert result.values() == {(0, 0): 5, (0, 1): -5, (1, 0): 0, (1, 1): 1, (1, 2): 1}
    assert [r["word0"] for r in result.all("length")] == ["4", "0"]


def test_report_id_example_as_printed():
    """8.5 as printed pads with three fields of five bits: the report is two octets longer."""
    result = run(MOUSE_85_AS_PRINTED, "read:input:0a05fb06")
    (report,) = result.reports
    assert (report["bits"], report["length"]) == ("34", "6")
    assert [f["offset"] for f in result.fields] == ["0", "16"]
    assert result.values() == {(0, 0): 5, (0, 1): -5, (1, 0): 0, (1, 1): 1, (1, 2): 1}


def test_joystick():
    """Appendix D.1: Push and Pop, physical extents and a unit, a null state."""
    result = run(JOYSTICK_D1, "read:input:81 7f".replace(" ", "") + "f300", "read:input:00009c80")
    assert result.error == "OK"
    assert result.counts() == (5, 6, 2, 1)
    assert result.report(INPUT)["bits"] == "32"
    axes, hat, buttons, more_buttons, throttle = result.fields
    assert (axes["offset"], axes["size"], axes["count"], axes["logical"], axes["unit"]) == ("0", "8", "2", "-127..127", "0")
    assert axes["physical"] == "-127..127"
    assert (hat["offset"], hat["size"], hat["count"], hat["flags"]) == ("16", "4", "1", "042")
    assert hat["logical"] == "0..3" and hat["physical"] == "0..270" and hat["unit"] == "14"
    assert hat["usages"] == "0001:0039-0039"
    assert (buttons["offset"], buttons["size"], buttons["count"], buttons["unit"]) == ("20", "1", "2", "0")
    assert buttons["usages"] == "0009:0001-0002" and buttons["collection"] == "1"
    # physical extents hold until changed
    assert buttons["physical"] == "0..270"
    assert (more_buttons["offset"], more_buttons["usages"], more_buttons["collection"]) == ("22", "0009:0003-0004", "0")
    # Pop brings back the extents, the size, the count, the usage page and the unit of the Push
    assert (throttle["offset"], throttle["size"], throttle["count"]) == ("24", "8", "1")
    assert throttle["logical"] == "-127..127" and throttle["physical"] == "-127..127"
    assert throttle["usages"] == "0001:0036-0036" and throttle["unit"] == "0"
    for field in result.fields:
        assert field["application"] == "00010004"
    values = [record for record in result.all("value")]
    first = {(int(r["field"]), int(r["element"])): (int(r["value"]), r["inrange"]) for r in values[:7]}
    assert first == {(0, 0): (-127, "1"), (0, 1): (127, "1"), (1, 0): (3, "1"), (2, 0): (1, "1"), (2, 1): (1, "1"),
                     (3, 0): (1, "1"), (3, 1): (1, "1")}
    second = {(int(r["field"]), int(r["element"])): (int(r["value"]), r["inrange"]) for r in values[7:]}
    # the hat reports 12: outside 0..3, its null state
    assert second[(1, 0)] == (12, "0") and second[(2, 0)] == (1, "1") and second[(3, 1)] == (1, "1")
    assert second[(4, 0)] == (-128, "0")


def test_joystick_as_printed():
    """D.1 as printed has no Usage Maximum for buttons 3 and 4: the item has no usages, so it is padding."""
    result = run(JOYSTICK_D1_AS_PRINTED)
    assert result.error == "OK"
    assert result.counts() == (4, 5, 2, 1)
    assert result.report(INPUT)["bits"] == "32"
    assert [field["offset"] for field in result.fields] == ["0", "16", "20", "24"]


def test_item_parser_example():
    """Section 5.4's sketch: Report Size 3, Count 2, Input; Size 8, Input; Output."""
    descriptor = b"".join([
        item(USAGE_PAGE, 0xFF00), item(REPORT_SIZE, 3), item(REPORT_COUNT, 2), item(USAGE, 1), item(MAIN_INPUT, 2),
        item(REPORT_SIZE, 8), item(USAGE, 2), item(MAIN_INPUT, 2), item(USAGE, 3), item(MAIN_OUTPUT, 2)])
    result = run(descriptor)
    assert result.error == "OK"
    assert [(f["kind"], f["offset"], f["size"], f["count"]) for f in result.fields] == [
        (INPUT, "0", "3", "2"), (INPUT, "6", "8", "2"), (OUTPUT, "0", "8", "2")]
    assert (result.report(INPUT)["bits"], result.report(INPUT)["length"]) == ("22", "3")
    assert (result.report(OUTPUT)["bits"], result.report(OUTPUT)["length"]) == ("16", "2")
    assert all(f["collection"] == "-" and f["application"] == "00000000" for f in result.fields)


def test_two_reports_example():
    """Section 8.5's table: a keyboard and a pointer in one descriptor, a report ID each."""
    descriptor = b"".join([
        item(USAGE_PAGE, DESKTOP), item(USAGE, 6), item(COLLECTION, APPLICATION), item(REPORT_ID, 1),
        item(USAGE_PAGE, KEYBOARD), item(USAGE_MINIMUM, 0xE0), item(USAGE_MAXIMUM, 0xE7),
        item(LOGICAL_MAXIMUM, 1), item(REPORT_SIZE, 1), item(REPORT_COUNT, 8), item(MAIN_INPUT, DATA_VARIABLE),
        item(USAGE_PAGE, LED), item(USAGE_MINIMUM, 1), item(USAGE_MAXIMUM, 5), item(REPORT_COUNT, 5),
        item(MAIN_OUTPUT, DATA_VARIABLE), item(REPORT_COUNT, 3), item(MAIN_OUTPUT, CONSTANT),
        item(USAGE_PAGE, KEYBOARD), item(USAGE_MINIMUM, 0), item(USAGE_MAXIMUM, 101), item(LOGICAL_MAXIMUM, 101),
        item(REPORT_SIZE, 8), item(REPORT_COUNT, 6), item(MAIN_INPUT, DATA_ARRAY), item(END_COLLECTION),
        item(USAGE_PAGE, DESKTOP), item(USAGE, 2), item(COLLECTION, APPLICATION), item(REPORT_ID, 2),
        item(USAGE, 1), item(COLLECTION, PHYSICAL), item(USAGE, 0x30), item(USAGE, 0x31),
        item(LOGICAL_MINIMUM, -127), item(LOGICAL_MAXIMUM, 127), item(REPORT_COUNT, 2),
        item(MAIN_INPUT, DATA_VARIABLE | RELATIVE),
        item(USAGE_PAGE, BUTTON), item(USAGE_MINIMUM, 1), item(USAGE_MAXIMUM, 3), item(LOGICAL_MINIMUM, 0),
        item(LOGICAL_MAXIMUM, 1), item(REPORT_SIZE, 1), item(REPORT_COUNT, 3), item(MAIN_INPUT, DATA_VARIABLE),
        item(REPORT_SIZE, 5), item(REPORT_COUNT, 1), item(MAIN_INPUT, CONSTANT),
        item(END_COLLECTION), item(END_COLLECTION)])
    result = run(descriptor, "read:input:0102000400000000", "read:input:02fe0305",
                 f"build:output:1:{usage(LED, 2):08x}=1", "build:output:2:00080002=1",
                 "find:input:00090002", "find:input:00070004", "find:output:00070004")
    assert result.error == "OK" and result.parse["ids"] == "1"
    assert [(r["kind"], r["id"], r["length"]) for r in result.reports] == [
        (INPUT, "1", "8"), (OUTPUT, "1", "2"), (INPUT, "2", "4")]
    assert [f["application"] for f in result.fields] == ["00010006"] * 3 + ["00010002"] * 2
    assert [f["id"] for f in result.fields] == ["1", "1", "1", "2", "2"]
    values = result.values()
    assert values[(0, 1)] == 1 and values[(0, 0)] == 0
    assert result.usages("array")[(2, 1)] == usage(KEYBOARD, 4)
    assert (values[(3, 0)], values[(3, 1)]) == (-2, 3)
    assert [values[(4, n)] for n in range(3)] == [1, 0, 1]
    # Caps Lock in report 1; report 2 has no output
    assert result.one("built")["word0"] == "0102" and len(result.all("build")) == 1
    found = [(r["field"], r["index"]) for r in result.all("found") if "field" in r]
    assert found == [("4", "1"), ("2", "4")]
    assert [r["first"] for r in result.all("found") if "first" in r] == ["1", "1", "0"]
