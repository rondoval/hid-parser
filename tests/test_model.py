# SPDX-License-Identifier: MPL-2.0
"""Descriptors generated from a list of fields whose layout is known by construction: the
tables and the values of random reports must be the model's."""
import random

import pytest

from support import (CONSTANT, FEATURE, INPUT, LOGICAL_MAXIMUM, LOGICAL_MINIMUM, MAIN_KIND, OUTPUT, REPORT_COUNT,
                     REPORT_ID, REPORT_SIZE, USAGE, USAGE_PAGE, VARIABLE, batch, get_bits, hexa, item, signed_item,
                     to_signed, usage)

KINDS = (INPUT, OUTPUT, FEATURE)


def generate(generator, with_ids):
    """A descriptor and its model: [(kind, id, offset, size, count, signed)] and {(kind, id): bits}."""
    parts = [item(USAGE_PAGE, 0xFF00, 2)]
    fields, bits = [], {}
    report_id = 0
    for number in range(generator.randrange(1, 25)):
        if with_ids and (number == 0 or generator.random() < 0.3):
            report_id = generator.randrange(1, 6)
            parts.append(item(REPORT_ID, report_id))
        kind = generator.choice(KINDS)
        size = generator.choice([1, 1, 2, 3, 4, 5, 7, 8, 8, 9, 12, 15, 16, 17, 24, 31, 32, generator.randrange(1, 33)])
        count = generator.randrange(1, 6)
        offset = bits.get((kind, report_id), 0)
        parts += [item(REPORT_SIZE, size), item(REPORT_COUNT, count)]
        if generator.random() < 0.25:
            parts.append(item(MAIN_KIND[kind], CONSTANT))
        else:
            signed = generator.random() < 0.5
            low = -(1 << (size - 1)) if signed else 0
            high = (1 << (size - 1)) - 1 if signed else (1 << size) - 1
            parts += [signed_item(LOGICAL_MINIMUM, low), item(LOGICAL_MAXIMUM, high, 4), item(USAGE, number + 1),
                      item(MAIN_KIND[kind], VARIABLE)]
            fields.append((kind, report_id, offset, size, count, signed))
        bits[(kind, report_id)] = offset + size * count
    return b"".join(parts), fields, bits


@pytest.mark.parametrize("with_ids", [False, True], ids=["no-ids", "ids"])
@pytest.mark.parametrize("seed", range(20))
def test_generated_layout(seed, with_ids):
    generator = random.Random(seed * 2 + with_ids)
    cases, models = [], []
    for _ in range(10):
        descriptor, fields, bits = generate(generator, with_ids)
        reports = {}
        commands = []
        for (kind, report_id), size in bits.items():
            length = (size + 7) // 8
            data = generator.getrandbits(length * 8).to_bytes(length, "little")
            reports[(kind, report_id)] = data
            commands.append(f"read:{kind}:{hexa((bytes([report_id]) if with_ids else b'') + data)}")
            commands.append(f"data:{kind}:{report_id}:{hexa(data)}")
        cases.append((descriptor, commands))
        models.append((fields, bits, reports))
    for result, (fields, bits, reports) in zip(batch(cases), models):
        assert result.error == "OK" and result.parse["ids"] == str(int(with_ids))
        assert [(f["kind"], int(f["id"]), int(f["offset"]), int(f["size"]), int(f["count"]), f["logical"][0] == "-")
                for f in result.fields] == fields
        assert {(r["kind"], int(r["id"])): int(r["bits"]) for r in result.reports} == bits
        for report in result.reports:
            assert int(report["length"]) == (int(report["bits"]) + 7) // 8 + with_ids
        expected = []
        for (kind, report_id), data in reports.items():
            mine = []
            for number, (field_kind, field_id, offset, size, count, signed) in enumerate(fields):
                if (field_kind, field_id) == (kind, report_id):
                    for element in range(count):
                        raw = get_bits(data, offset + element * size, size)
                        mine.append((number, element, to_signed(raw, size) if signed else raw))
            # once for the whole report, once for its data
            expected += mine + mine
        found = [(int(r["field"]), int(r["element"]), int(r["value"])) for r in result.all("value")]
        assert found == expected
        for number, record in enumerate(result.fields):
            assert record["usages"] == f"ff00:{int(record['usages'][5:9], 16):04x}-{int(record['usages'][5:9], 16):04x}"
        assert usage(0xFF00, 1) == 0xFF000001
