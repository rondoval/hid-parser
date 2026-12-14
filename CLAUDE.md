# CLAUDE.md

Guidance for coding agents working in this repository.

## What this repo is

A parser for USB HID report descriptors and a reader and writer of HID reports: portable C
(gnu23) for AmigaOS 3.2 on m68k, MPL-2.0, a git submodule of other projects. `README.md` says
how it is used; `include/hid/parser.h` is the interface.

## Rules

- **Clean room.** The library is written from the specifications only: `specs/txt/hid1_11.txt`
  (HID 1.11; report descriptors are section 6.2.2, reports sections 5 and 8, examples in
  appendices B, D and E) and `specs/txt/hut1_5.txt` (usage tables). Never read another HID
  parser: not Linux, BlueZ, BTstack, AROS, Poseidon or Neptune's HID class, nor any other, not
  even to check a plan. A hook refuses some such paths; do not work around it. How real
  devices depart from the specification comes to this repository as facts in words, never as
  code.
- **`specs/` is never committed, quoted at length or redistributed.** It is git-ignored.
- **Git is the user's.** Never stage, commit or push.
- **Every file starts with the SPDX line**: `/* SPDX-License-Identifier: MPL-2.0 */` in C,
  `# SPDX-License-Identifier: MPL-2.0` elsewhere.
- **The library calls nothing and owns nothing.** No operating-system or libc call, no
  allocation, no writable global data: it links into a ROM module. The caller gives it all
  memory. No assignment of a large structure (GCC turns it into `memcpy()`): `nm -u` below tells.
- **Either byte order.** Descriptors and reports are read and written octet by octet; no
  casts between pointer types to read numbers.
- **Never trust the device.** Every index into the descriptor, a report or the caller's
  tables is checked against its bound first. A new check comes with a test that fails without
  it.
- **Do not reach into the projects that use this one**, and add nothing that only one of them
  needs.

## Code

- gnu23, 4 spaces, braces on their own line, `/* */` comments only.
- Declare at first use. Full-word names. `return x;`. One `case` label per line.
- Kernel-doc on every function, static ones too; a trailing comment on every struct field
  and enum value.
- No magic numbers. Enum values live in enum types with a fixed underlying type.
- Functions stay below cyclomatic complexity 10; repeated logic becomes one helper.
- Amiga types everywhere (`UBYTE`, `UWORD`, `ULONG`, `LONG`, `BOOL`, `<exec/types.h>`).
- Public names start with `hid_` (functions), `Hid` (types) and `HID_` (constants).
- `sources.cmake` is the one source list and the one list of warning flags; the tests build
  from it. A new source file goes there.

## Build and test

```sh
tests/run.sh              # builds for the host with sanitizers and runs every test
```

There is no build of its own for the Amiga: the projects that use the library compile it.
After editing C, run `tests/run.sh` (it compiles with the warning flags and `-Werror`) and
compile once for the target in the build container, object files only, into a scratch
directory:

```sh
docker run --rm -v "$PWD:/work:ro" -v "$SCRATCH:/out" -u "$(id -u):$(id -g)" \
    ghcr.io/rondoval/amiga-build-container:gcc-v16.2 sh -c '
    for f in /work/src/*.c; do
        /opt/m68k-amigaos/bin/m68k-amigaos-gcc -m68040 -std=gnu23 -ffreestanding -O2 \
            -Wall -Wextra -Werror -Wconversion -Wsign-conversion -Wshadow \
            -Wmissing-prototypes -Wstrict-prototypes \
            -I/work/include -c $f -o /out/$(basename $f .c).o || exit 1
    done
    /opt/m68k-amigaos/bin/m68k-amigaos-nm -u /out/*.o'
```

`nm -u` must list only the library's own `_hid_` names.

## Tests

| File | What |
|---|---|
| `tests/hid_host.c` | the host program: parses a descriptor, prints the tables, runs commands (its header comment lists them); every buffer the library gets is allocated at its exact size |
| `tests/support.py` | builds and runs `hid_host`, writes descriptors item by item, models a report's bits |
| `tests/test_examples.py` | the specification's example descriptors and reports |
| `tests/test_descriptor.py` | items, global and local state, collections, report IDs, Push and Pop, the caller's tables, every error |
| `tests/test_values.py` | reading and writing every element size at odd bit offsets, arrays, null values, building reports |
| `tests/test_model.py` | generated descriptors whose layout is known by construction |
| `tests/test_hostile.py` | truncation at every length, oversized and unbalanced descriptors, random ones |
| `tests/test_gates.py` | the code rules: SPDX, comments, kernel-doc, complexity (needs `lizard`, skipped without), no outside references |

A change in behaviour comes with a test; a new error code with a test that reaches it. When
a test of the specification's examples disagrees with the code, read the specification again
before changing either.

## Decisions

Where the specification leaves a choice, or devices are known to depart from it:

- A usage takes the Usage Page current at its Main item, not at the Usage item.
- A Logical or Physical Maximum is signed only when its Minimum is negative.
- Physical extents that are both 0 stand for the logical ones.
- A Unit Exponent of one octet from 0 to 15 is the four-bit code (8 to 15 are -8 to -1).
- An item without usages is padding and makes no field; so does half a usage range.
- Of a delimited set of usages the first is kept.
- Unknown and reserved items are passed over; long items are skipped by their length.
- An array element's value less the logical minimum is the index into the field's usages.
- Fields declared before the first Report ID are report 0, and carry an ID octet like the rest.
- Refused: Report ID 0, a Usage Page above 16 bits, Logical Maximum below Minimum on a field,
  Usage Maximum below Minimum or on another page, unbalanced collections, Push, Pop and
  delimiters.

Ask the user before changing one of these.
