# hid-parser

Parses USB HID report descriptors, reads values out of the reports they describe and builds
reports to send. Plain C (gnu23) for AmigaOS 3.2 on m68k, written from the HID 1.11
specification and the HID Usage Tables; it is meant to be a git submodule of a Bluetooth
stack and a USB stack, and runs anywhere.

- It calls nothing: no operating system, no libc. It allocates nothing and has no data of its
  own, so it links into a ROM module. The caller gives it all memory.
- It works on either byte order: descriptors and reports are read octet by octet.
- A descriptor and a report come from the device. Nothing reads or writes outside the
  descriptor, the report or the caller's tables, whatever they hold.

## Using it

Add the repository as a submodule and include `sources.cmake`: it sets `HID_PARSER_SOURCES`,
`HID_PARSER_INCLUDE` and `HID_PARSER_WARNINGS`.

```cmake
include(external/hid-parser/sources.cmake)
target_sources(mymodule PRIVATE ${HID_PARSER_SOURCES})
target_include_directories(mymodule PRIVATE ${HID_PARSER_INCLUDE})
```

The sources need `<exec/types.h>` and nothing else. `tests/include` has a stand-in for other
systems.

```c
#include <hid/parser.h>
#include <hid/usages.h>

struct HidCounts needed;
struct HidStorage storage;
struct HidDescriptor parsed;

if (hid_measure(descriptor, length, &needed) != HID_OK) ...
storage.capacity = needed;
storage.fields = /* room for needed.fields of struct HidField */;
storage.usages = /* needed.usages of struct HidUsageRange */;
storage.collections = /* needed.collections of struct HidCollection */;
storage.reports = /* needed.reports of struct HidReport */;
if (hid_parse(descriptor, length, &storage, &parsed) != HID_OK) ...

/* a received input report, as transferred */
struct HidReportData input;

if (hid_report_split(&parsed, report, reportLength, &input))
{
    for (ULONG number = 0; number < parsed.count.fields; number++)
    {
        const struct HidField *field = &parsed.fields[number];

        if (field->kind != HID_REPORT_INPUT || field->reportId != input.id)
        {
            continue;
        }
        for (ULONG element = 0; element < field->count; element++)
        {
            LONG value;

            if ((field->flags & HID_FIELD_VARIABLE) != 0)
            {
                /* one control: hid_element_usage() says which */
                if (hid_get_value(field, element, input.data, input.length, &value)) ...
            }
            else
            {
                /* an array: the usage that is set, HID_USAGE_NONE for none */
                ULONG key = hid_get_array_usage(&parsed, field, element, input.data, input.length);
            }
        }
    }
}

/* the keyboard LEDs */
ULONG place;
const struct HidField *leds = hid_find_usage(&parsed, HID_REPORT_OUTPUT,
                                             HID_USAGE(HID_PAGE_LED, HID_LED_CAPS_LOCK), NULL, &place);
ULONG prefix = hid_report_prefix(&parsed);
ULONG size = hid_report_start(&parsed, HID_REPORT_OUTPUT, leds->reportId, buffer, sizeof(buffer));

hid_set_value(leds, place, 1, buffer + prefix, size - prefix);
/* send buffer, size octets */
```

## The interface in brief

`include/hid/parser.h` says it all; `include/hid/usages.h` has the usage pages and usages of
keyboards, mice, LEDs and consumer keys.

| Function | What it does |
|---|---|
| `hid_measure()` | how large the four tables must be for a descriptor |
| `hid_parse()` | fills the tables: fields, their usages, collections, reports |
| `hid_find_report()`, `hid_report_length()`, `hid_report_prefix()` | a report by kind and ID, its length as transferred, and whether reports start with an ID octet |
| `hid_find_usage()` | the next field of a kind that lists a usage, and the usage's place in it |
| `hid_field_usage()`, `hid_field_usage_count()`, `hid_element_usage()` | the n-th usage a field lists, how many it lists, the usage of a variable field's n-th element |
| `hid_field_application()` | the top-level collection a field is in: keyboard, mouse, consumer control |
| `hid_report_split()` | a received report into its ID and its data |
| `hid_get_value()`, `hid_get_array_usage()`, `hid_in_range()` | one element's value, the usage an array element selects, whether a value is within the logical extents |
| `hid_report_start()`, `hid_set_value()` | a zeroed report with its ID, one element's value into it |

Things to know:

- **A usage is one number**, `HID_USAGE(page, id)`. An array element that selects usage ID 0 of
  its page (the "no key" of a keyboard) gives `HID_USAGE(page, 0)`, not `HID_USAGE_NONE`.
- **Report IDs.** `hid_get_value()`, `hid_set_value()` and `hid_get_array_usage()` take a
  report's data without its ID octet. `hid_report_split()` and `hid_report_start()` deal with
  the octet for transports that carry it; one that hands over the ID apart from the data
  (HID over GATT) passes its data as it is. If a descriptor has a Report ID item anywhere,
  every report has the octet; fields declared before the first one are report 0.
- **Signs.** A field is signed when its logical minimum is negative. When it is not, values and
  the maximum are unsigned, and a 32-bit one is to be read through a `ULONG`.
- **Limits.** Report Size and Report Count up to 65535; a report up to 65535 octets with its
  ID; four Push items open; 65534 entries a table. An element wider than 32 bits is read and
  written in its low 32 bits.
- **Short reports.** An element that is not whole in the report is not read:
  `hid_get_value()` returns FALSE. What to make of a short report is the caller's choice.
- **Padding** (an Input, Output or Feature item without usages) lengthens its report and makes
  no field. A constant item with usages is a field with `HID_FIELD_CONSTANT` set.
- **Fix-ups for devices** with wrong descriptors are the caller's: change the descriptor's
  octets, then parse.
- **The compiler.** GCC may turn a structure copy or a loop into a call to `memcpy()` or
  `memset()` under other options than the ones tested (`-O0` to `-O3` and `-Os` for m68k leave
  the library without a single outside reference).

How the odd cases of a descriptor are read is in the comments of `src/descriptor.c` and in
the tests' names.

## Tests

```sh
tests/run.sh               # needs gcc, python3 and pytest; pip install lizard for the complexity gate
tests/run.sh -k keyboard   # pytest options pass through
tests/target.sh            # needs docker: compiles for m68k and checks that the library calls nothing
```

The tests build the library and `tests/hid_host.c` for this machine with the address and
undefined-behaviour sanitizers. `hid_host` takes a descriptor and reports in hexadecimal,
gives the library buffers of exactly their size and prints what the library found; pytest
checks that against the specification's example descriptors, against a model of the bits, and
for descriptors a hostile device might send. `tests/test_gates.py` holds the code rules.

## Licence

MPL-2.0, see `LICENSE`. The specifications are not part of the repository.
