/* SPDX-License-Identifier: MPL-2.0 */
/*
 * report.c - reading values out of reports and putting values into them.
 *
 * A report's data is a string of bits: bit 0 of the first octet is the
 * first, and a value's least significant bit comes first (section 5.8 of
 * the HID specification). It is read and written octet by octet, so the
 * byte order of the machine does not matter.
 */

#include "hid_private.h"

/**
 * low_bits() - A mask of the lowest bits.
 * @count: how many bits, 0 to HID_VALUE_BITS
 *
 * Return: the mask.
 */
static ULONG low_bits(ULONG count)
{
    return count >= HID_VALUE_BITS ? ~(ULONG)0 : ((ULONG)1 << count) - 1;
}

/**
 * bits_read() - Read a run of bits.
 * @data: the report's data
 * @position: the first bit
 * @size: how many bits, 1 to HID_VALUE_BITS; all must be inside the data
 *
 * Return: the bits as an unsigned number.
 */
static ULONG bits_read(const UBYTE *data, ULONG position, ULONG size)
{
    ULONG value = 0;
    ULONG done = 0;

    while (done < size)
    {
        ULONG shift = (position + done) % HID_OCTET_BITS;
        ULONG take = HID_OCTET_BITS - shift;
        ULONG octet = data[(position + done) / HID_OCTET_BITS];

        if (take > size - done)
        {
            take = size - done;
        }
        value |= ((octet >> shift) & low_bits(take)) << done;
        done += take;
    }

    return value;
}

/**
 * bits_write() - Write a run of bits, leaving the bits around it alone.
 * @data: the report's data
 * @position: the first bit
 * @size: how many bits, 1 to HID_VALUE_BITS; all must be inside the data
 * @value: the number whose low bits are written
 */
static void bits_write(UBYTE *data, ULONG position, ULONG size, ULONG value)
{
    ULONG done = 0;

    while (done < size)
    {
        ULONG shift = (position + done) % HID_OCTET_BITS;
        ULONG take = HID_OCTET_BITS - shift;
        UBYTE *octet = &data[(position + done) / HID_OCTET_BITS];

        if (take > size - done)
        {
            take = size - done;
        }

        ULONG mask = low_bits(take) << shift;

        *octet = (UBYTE)((*octet & ~mask) | (((value >> done) << shift) & mask));
        done += take;
    }
}

/**
 * element_position() - Find an element of a field in a report's data.
 * @field: the field
 * @element: which element, counting from 0
 * @length: the length of the data in octets
 * @position: where the element's first bit goes
 *
 * Return: FALSE when the field has no such element, or the data ends before the element does.
 */
static BOOL element_position(const struct HidField *field, ULONG element, ULONG length, ULONG *position)
{
    if (element >= field->count)
    {
        return FALSE;
    }
    *position = field->bitOffset + element * field->bitSize;

    return (*position + field->bitSize + HID_OCTET_BITS - 1) / HID_OCTET_BITS <= length;
}

/**
 * value_bits() - How many bits of an element are read or written.
 * @field: the field
 *
 * Return: the element's size, or HID_VALUE_BITS when it is larger.
 */
static ULONG value_bits(const struct HidField *field)
{
    return field->bitSize < HID_VALUE_BITS ? field->bitSize : HID_VALUE_BITS;
}

/**
 * hid_report_split() - Take a received report apart into its ID and its data.
 * @parsed: the parsed descriptor
 * @report: the report as transferred: with its ID octet first when the descriptor uses report IDs, without one when not
 * @length: its length in octets
 * @split: where the ID and the data go
 *
 * A transport that hands over the report ID apart from the data has no use
 * for this: its data is what the functions below take.
 *
 * Return: FALSE when the report is too short to hold its ID.
 */
BOOL hid_report_split(const struct HidDescriptor *parsed, const UBYTE *report, ULONG length,
                      struct HidReportData *split)
{
    ULONG prefix = hid_report_prefix(parsed);

    if (length < prefix)
    {
        return FALSE;
    }
    split->id = prefix > 0 ? report[0] : 0;
    split->data = report + prefix;
    split->length = length - prefix;

    return TRUE;
}

/**
 * hid_report_start() - Start a report to send: all zeroes behind its ID.
 * @parsed: the parsed descriptor
 * @kind: Input, Output or Feature
 * @id: the report ID, 0 when the descriptor uses none
 * @report: the buffer for the report
 * @capacity: its size in octets
 *
 * The report is laid out as it is transferred. Its data, which
 * hid_set_value() takes, starts hid_report_prefix() octets into the buffer
 * and is that much shorter than the report.
 *
 * Return: the report's length in octets; 0 when there is no such report or the buffer is too small.
 */
ULONG hid_report_start(const struct HidDescriptor *parsed, enum HidReportKind kind, UBYTE id, UBYTE *report,
                       ULONG capacity)
{
    ULONG length = hid_report_length(parsed, kind, id);

    if (length == 0 || length > capacity)
    {
        return 0;
    }
    for (ULONG index = 0; index < length; index++)
    {
        report[index] = 0;
    }
    if (hid_report_prefix(parsed) > 0)
    {
        report[0] = id;
    }

    return length;
}

/**
 * hid_get_value() - Read one element of a field from a report.
 * @field: the field; the report must be of its kind and ID
 * @element: which element, counting from 0
 * @data: the report's data, without the report ID
 * @length: its length in octets
 * @value: where the value goes
 *
 * The value is signed when the field's logical minimum is negative, and
 * unsigned when not: one of 32 bits is then to be read through a ULONG.
 * Of an element larger than HID_VALUE_BITS the low bits are given.
 *
 * Return: FALSE when the field has no such element or the report is too short to hold it.
 */
BOOL hid_get_value(const struct HidField *field, ULONG element, const UBYTE *data, ULONG length, LONG *value)
{
    ULONG position;
    ULONG size = value_bits(field);

    if (!element_position(field, element, length, &position))
    {
        return FALSE;
    }

    ULONG raw = bits_read(data, position, size);

    if (field->logicalMinimum < 0 && ((raw >> (size - 1)) & 1) != 0)
    {
        raw |= ~low_bits(size);
    }
    *value = (LONG)raw;

    return TRUE;
}

/**
 * hid_set_value() - Write one element of a field into a report.
 * @field: the field; the report must be of its kind and ID
 * @element: which element, counting from 0
 * @value: the value; the bits that do not fit the element are dropped
 * @data: the report's data, without the report ID
 * @length: its length in octets
 *
 * Only the element's own bits change; of an element larger than
 * HID_VALUE_BITS, only its low bits.
 *
 * Return: FALSE when the field has no such element or the data is too short to hold it.
 */
BOOL hid_set_value(const struct HidField *field, ULONG element, LONG value, UBYTE *data, ULONG length)
{
    ULONG position;

    if (!element_position(field, element, length, &position))
    {
        return FALSE;
    }
    bits_write(data, position, value_bits(field), (ULONG)value);

    return TRUE;
}

/**
 * hid_in_range() - Whether a value is within a field's logical extents.
 * @field: the field
 * @value: a value as hid_get_value() gave it
 *
 * A value outside them means "no control" in an array field and "no
 * value" in a variable field with a null state.
 *
 * Return: TRUE when it is.
 */
BOOL hid_in_range(const struct HidField *field, LONG value)
{
    if (field->logicalMinimum < 0)
    {
        return value >= field->logicalMinimum && value <= field->logicalMaximum;
    }

    return (ULONG)value >= (ULONG)field->logicalMinimum && (ULONG)value <= (ULONG)field->logicalMaximum;
}

/**
 * hid_get_array_usage() - Read which usage one element of an array field selects.
 * @parsed: the parsed descriptor
 * @field: one of its array fields
 * @element: which element, counting from 0
 * @data: the report's data, without the report ID
 * @length: its length in octets
 *
 * The element holds an index: the logical minimum selects the field's
 * first usage, the next value the second, and so on.
 *
 * Return: the usage; HID_USAGE_NONE when the index is outside the logical extents or beyond the field's usages,
 * the field is a variable one, it has no such element, or the report is too short.
 */
ULONG hid_get_array_usage(const struct HidDescriptor *parsed, const struct HidField *field, ULONG element,
                          const UBYTE *data, ULONG length)
{
    LONG value;

    if ((field->flags & HID_FIELD_VARIABLE) != 0 || !hid_get_value(field, element, data, length, &value)
        || !hid_in_range(field, value))
    {
        return HID_USAGE_NONE;
    }

    return hid_field_usage(parsed, field, (ULONG)value - (ULONG)field->logicalMinimum);
}
