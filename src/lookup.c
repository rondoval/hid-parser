/* SPDX-License-Identifier: MPL-2.0 */
/*
 * lookup.c - finding reports, usages, fields and collections in a parsed
 * descriptor.
 */

#include "hid_private.h"

/**
 * hid_find_report() - Find a report by its kind and its ID.
 * @parsed: the parsed descriptor
 * @kind: Input, Output or Feature
 * @id: the report ID, 0 when the descriptor uses none
 *
 * Return: the report, NULL when the descriptor puts no field into such a report.
 */
const struct HidReport *hid_find_report(const struct HidDescriptor *parsed, enum HidReportKind kind, UBYTE id)
{
    for (ULONG index = 0; index < parsed->count.reports; index++)
    {
        const struct HidReport *report = &parsed->reports[index];

        if (report->kind == kind && report->id == id)
        {
            return report;
        }
    }

    return NULL;
}

/**
 * hid_report_prefix() - How many octets stand before a report's data.
 * @parsed: the parsed descriptor
 *
 * Return: 1 when every report of the device starts with its report ID, 0 when none does.
 */
ULONG hid_report_prefix(const struct HidDescriptor *parsed)
{
    return parsed->usesReportIds ? sizeof(UBYTE) : 0;
}

/**
 * hid_report_length() - The length of a report as it is transferred.
 * @parsed: the parsed descriptor
 * @kind: Input, Output or Feature
 * @id: the report ID, 0 when the descriptor uses none
 *
 * Return: the report's length in octets, its ID octet included when the
 * descriptor uses report IDs; 0 when there is no such report.
 */
ULONG hid_report_length(const struct HidDescriptor *parsed, enum HidReportKind kind, UBYTE id)
{
    const struct HidReport *report = hid_find_report(parsed, kind, id);

    if (report == NULL)
    {
        return 0;
    }

    return hid_report_prefix(parsed) + (report->bitSize + HID_OCTET_BITS - 1) / HID_OCTET_BITS;
}

/**
 * hid_field_usage_count() - How many usages a field lists.
 * @parsed: the parsed descriptor
 * @field: one of its fields
 *
 * Return: the number of usages, which can be more or fewer than the field has elements.
 */
ULONG hid_field_usage_count(const struct HidDescriptor *parsed, const struct HidField *field)
{
    ULONG count = 0;

    for (ULONG index = 0; index < field->usageRanges; index++)
    {
        const struct HidUsageRange *range = &parsed->usages[field->usageFirst + index];

        count += (ULONG)(range->last - range->first) + 1;
    }

    return count;
}

/**
 * hid_field_usage() - The n-th usage a field lists.
 * @parsed: the parsed descriptor
 * @field: one of its fields
 * @index: which usage, counting from 0
 *
 * For an array field this is the usage an element selects with the value
 * @index + the logical minimum.
 *
 * Return: the usage, HID_USAGE_NONE when the field lists fewer.
 */
ULONG hid_field_usage(const struct HidDescriptor *parsed, const struct HidField *field, ULONG index)
{
    for (ULONG entry = 0; entry < field->usageRanges; entry++)
    {
        const struct HidUsageRange *range = &parsed->usages[field->usageFirst + entry];
        ULONG span = (ULONG)(range->last - range->first) + 1;

        if (index < span)
        {
            return HID_USAGE(range->page, range->first + index);
        }
        index -= span;
    }

    return HID_USAGE_NONE;
}

/**
 * hid_element_usage() - The usage of one element of a variable field.
 * @parsed: the parsed descriptor
 * @field: one of its variable fields
 * @element: which element, counting from 0
 *
 * When the field lists fewer usages than it has elements, the last usage
 * is that of all the elements left.
 *
 * Return: the usage, HID_USAGE_NONE when the field has no such element.
 */
ULONG hid_element_usage(const struct HidDescriptor *parsed, const struct HidField *field, ULONG element)
{
    ULONG count = hid_field_usage_count(parsed, field);

    if (element >= field->count)
    {
        return HID_USAGE_NONE;
    }

    return hid_field_usage(parsed, field, element < count ? element : count - 1);
}

/**
 * usage_index() - Where a field lists a usage.
 * @parsed: the parsed descriptor
 * @field: one of its fields
 * @usage: the usage looked for
 * @index: where its place in the field's list goes
 *
 * Return: FALSE when the field does not list the usage.
 */
static BOOL usage_index(const struct HidDescriptor *parsed, const struct HidField *field, ULONG usage, ULONG *index)
{
    ULONG before = 0;

    for (ULONG entry = 0; entry < field->usageRanges; entry++)
    {
        const struct HidUsageRange *range = &parsed->usages[field->usageFirst + entry];
        UWORD id = HID_USAGE_ID(usage);

        if (range->page == HID_USAGE_PAGE(usage) && id >= range->first && id <= range->last)
        {
            *index = before + (ULONG)(id - range->first);
            return TRUE;
        }
        before += (ULONG)(range->last - range->first) + 1;
    }

    return FALSE;
}

/**
 * hid_find_usage() - Find the next field of a kind that lists a usage.
 * @parsed: the parsed descriptor
 * @kind: Input, Output or Feature
 * @usage: the usage looked for
 * @after: the field to go on from, as returned before; NULL to start at the first
 * @index: where the usage's place in the field's list goes; may be NULL
 *
 * In a variable field the place is the element that carries the usage; in
 * an array field it is the value that selects it, less the logical minimum.
 *
 * Return: the field, NULL when no further one lists the usage.
 */
const struct HidField *hid_find_usage(const struct HidDescriptor *parsed, enum HidReportKind kind, ULONG usage,
                                      const struct HidField *after, ULONG *index)
{
    ULONG start = after == NULL ? 0 : (ULONG)(after - parsed->fields) + 1;
    ULONG place = 0;

    for (ULONG number = start; number < parsed->count.fields; number++)
    {
        const struct HidField *field = &parsed->fields[number];

        if (field->kind == kind && usage_index(parsed, field, usage, &place))
        {
            if (index != NULL)
            {
                *index = place;
            }
            return field;
        }
    }

    return NULL;
}

/**
 * hid_field_application() - The top-level collection a field is in.
 * @parsed: the parsed descriptor
 * @field: one of its fields
 *
 * Its usage says what the field belongs to: a keyboard, a mouse, consumer
 * controls. The specification wants it to be an application collection;
 * its type says whether it is.
 *
 * Return: the collection, NULL when the field is in none.
 */
const struct HidCollection *hid_field_application(const struct HidDescriptor *parsed, const struct HidField *field)
{
    const struct HidCollection *collection = NULL;
    ULONG index = field->collection;

    /* a parent comes before its children, so the walk ends */
    while (index < parsed->count.collections)
    {
        collection = &parsed->collections[index];
        index = collection->parent < index ? collection->parent : HID_NONE;
    }

    return collection;
}
