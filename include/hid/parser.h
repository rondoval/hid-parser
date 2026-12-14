/* SPDX-License-Identifier: MPL-2.0 */
/*
 * parser.h - a parser for HID report descriptors, and a reader and writer
 * of the reports they describe (Device Class Definition for Human
 * Interface Devices 1.11, sections 5, 6.2.2 and 8).
 *
 * hid_parse() turns a report descriptor into four tables in memory the
 * caller gives it: fields, the usages of the fields, collections and
 * reports. hid_measure() says how large the tables must be. The rest reads
 * values out of received reports, puts values into reports to send, and
 * finds fields by what they are for.
 *
 * The library calls nothing, allocates nothing and has no data of its own.
 * A descriptor and a report are the device's to decide: nothing here reads
 * or writes outside the descriptor, the report or the tables, whatever
 * they hold.
 *
 * A usage is one number here: the usage page in its upper half and the
 * usage ID in its lower half, HID_USAGE(page, id).
 */

#ifndef HID_PARSER_H
#define HID_PARSER_H

#include <exec/types.h>

#define HID_USAGE_PAGE_SHIFT 16u /* the usage page sits above the usage ID */
#define HID_USAGE_ID_MASK 0xFFFFu /* the usage ID */
#define HID_USAGE_NONE 0u /* no usage: nothing is set, or nothing is known */
#define HID_NONE 0xFFFFu /* no collection: a field outside all of them, a collection with no parent */
#define HID_PUSH_DEPTH 4u /* how many Push items may be open at once */
#define HID_VALUE_BITS 32u /* a value is read from and written to at most this many bits */
#define HID_FIELD_SIZE_MAX 0xFFFFu /* the largest Report Size and Report Count taken */
#define HID_REPORT_OCTETS_MAX 0xFFFFu /* the longest report, its ID included: what a transfer's 16-bit length holds */

/* A usage from its page and its ID. */
#define HID_USAGE(page, id) (((ULONG)(page) << HID_USAGE_PAGE_SHIFT) | (ULONG)(id))
/* The page of a usage. */
#define HID_USAGE_PAGE(usage) ((UWORD)((ULONG)(usage) >> HID_USAGE_PAGE_SHIFT))
/* The ID of a usage. */
#define HID_USAGE_ID(usage) ((UWORD)((ULONG)(usage) & HID_USAGE_ID_MASK))

/* What hid_parse() and hid_measure() say. */
enum HidError : UBYTE
{
    HID_OK = 0,                    /* the descriptor is parsed */
    HID_ERROR_TRUNCATED = 1,       /* the descriptor ends inside an item */
    HID_ERROR_USAGE_PAGE = 2,      /* a Usage Page above 16 bits */
    HID_ERROR_REPORT_ID = 3,       /* a Report ID of 0 or above 255 */
    HID_ERROR_REPORT_SIZE = 4,     /* a Report Size or Report Count above HID_FIELD_SIZE_MAX, or a report longer than HID_REPORT_OCTETS_MAX */
    HID_ERROR_LOGICAL_RANGE = 5,   /* a field's Logical Maximum is below its Logical Minimum */
    HID_ERROR_USAGE_RANGE = 6,     /* a Usage Maximum below its Usage Minimum, or the two on different pages */
    HID_ERROR_DELIMITER = 7,       /* a Delimiter inside a set, a close without a set, or a set left open */
    HID_ERROR_PUSH = 8,            /* more than HID_PUSH_DEPTH Push items open */
    HID_ERROR_POP = 9,             /* a Pop with no Push open */
    HID_ERROR_COLLECTION_END = 10, /* an End Collection with no collection open */
    HID_ERROR_COLLECTION_OPEN = 11,/* the descriptor ends with a collection open */
    HID_ERROR_NO_ROOM = 12,        /* the descriptor is sound, but the caller's tables are too small for it, or it needs more than the HID_NONE - 1 entries a table can have */
};

/* The kind of a report; the numbers are the report types of Get_Report and Set_Report. */
enum HidReportKind : UBYTE
{
    HID_REPORT_INPUT = 1,   /* from the device */
    HID_REPORT_OUTPUT = 2,  /* to the device */
    HID_REPORT_FEATURE = 3, /* the device's settings, both ways */
};

/* The data of an Input, Output or Feature item: struct HidField's flags. */
enum HidFieldFlag : UWORD
{
    HID_FIELD_CONSTANT = 0x0001,       /* constant, not data */
    HID_FIELD_VARIABLE = 0x0002,       /* one control an element, not an array of indices */
    HID_FIELD_RELATIVE = 0x0004,       /* the change since the last report, not a position */
    HID_FIELD_WRAP = 0x0008,           /* the value rolls over at its ends */
    HID_FIELD_NONLINEAR = 0x0010,      /* the value is not linear in what is measured */
    HID_FIELD_NO_PREFERRED = 0x0020,   /* the control has no state it returns to */
    HID_FIELD_NULL_STATE = 0x0040,     /* a value outside the logical range means "no value" */
    HID_FIELD_VOLATILE = 0x0080,       /* Output and Feature: the value can change without the host */
    HID_FIELD_BUFFERED_BYTES = 0x0100, /* a run of octets, not a number */
};

/* The type of a collection. */
enum HidCollectionType : UBYTE
{
    HID_COLLECTION_PHYSICAL = 0x00,       /* data from one geometric point */
    HID_COLLECTION_APPLICATION = 0x01,    /* a mouse, a keyboard */
    HID_COLLECTION_LOGICAL = 0x02,        /* data that belongs together */
    HID_COLLECTION_REPORT = 0x03,         /* all the fields of a report */
    HID_COLLECTION_NAMED_ARRAY = 0x04,    /* an array of selector usages */
    HID_COLLECTION_USAGE_SWITCH = 0x05,   /* changes the meaning of the usages inside */
    HID_COLLECTION_USAGE_MODIFIER = 0x06, /* changes the meaning of the collection around it */
    HID_COLLECTION_VENDOR_FIRST = 0x80,   /* from here on the vendor's own */
};

/* How many entries of each table. */
struct HidCounts
{
    UWORD fields;      /* struct HidField */
    UWORD usages;      /* struct HidUsageRange */
    UWORD collections; /* struct HidCollection */
    UWORD reports;     /* struct HidReport */
};

/* A run of usages on one page: a Usage item, or a Usage Minimum and Maximum pair. */
struct HidUsageRange
{
    UWORD page;     /* the usage page */
    UWORD first;    /* the first usage ID */
    UWORD last;     /* the last usage ID, the first again for a single usage */
    BOOL  extended; /* the item named the page itself (a 32-bit usage) */
};

/* A collection. */
struct HidCollection
{
    ULONG usage;  /* what it is, HID_USAGE_NONE when the descriptor does not say */
    UWORD parent; /* the collection around it, HID_NONE at the top level */
    UBYTE type;   /* enum HidCollectionType, or a reserved or vendor value */
};

/* One report: all the fields of one kind and one report ID. */
struct HidReport
{
    ULONG bitSize; /* the length of its data in bits, without the report ID */
    UBYTE kind;    /* enum HidReportKind */
    UBYTE id;      /* the report ID, 0 for the fields declared before any */
};

/*
 * A field: the elements one Input, Output or Feature item puts into a
 * report. A variable field has one control an element; an array field has
 * an index an element, which selects one of the field's usages.
 *
 * The four extents are signed when the minimum is negative. When it is
 * not, the maximum is unsigned: read it through a ULONG, since a 32-bit
 * one does not fit a LONG.
 */
struct HidField
{
    ULONG bitOffset;       /* where its first element starts in the report's data, in bits after the report ID */
    ULONG unit;            /* the Unit item's value, 0 for none */
    LONG  logicalMinimum;  /* the lowest value an element reports */
    LONG  logicalMaximum;  /* the highest */
    LONG  physicalMinimum; /* what the logical minimum stands for in units; the logical one when the descriptor gives none */
    LONG  physicalMaximum; /* the same for the maximum */
    LONG  unitExponent;    /* the power of ten the unit is scaled by */
    UWORD bitSize;         /* the size of one element in bits, at least 1 */
    UWORD count;           /* the number of elements, at least 1 */
    UWORD flags;           /* enum HidFieldFlag bits */
    UWORD usageFirst;      /* its first entry in the usage table */
    UWORD usageRanges;     /* how many entries it has there, at least 1 */
    UWORD collection;      /* the collection it is in, HID_NONE for none */
    UBYTE kind;            /* enum HidReportKind */
    UBYTE reportId;        /* the report it is in */
};

/* The caller's memory for the tables. */
struct HidStorage
{
    struct HidField      *fields;      /* room for capacity.fields of them */
    struct HidUsageRange *usages;      /* room for capacity.usages */
    struct HidCollection *collections; /* room for capacity.collections */
    struct HidReport     *reports;     /* room for capacity.reports */
    struct HidCounts      capacity;    /* how many entries each has room for */
};

/* A parsed descriptor: the tables, in the caller's memory. */
struct HidDescriptor
{
    const struct HidField      *fields;      /* the fields, in the descriptor's order */
    const struct HidUsageRange *usages;      /* the usages of all fields */
    const struct HidCollection *collections; /* the collections, in the descriptor's order: a parent comes before its children */
    const struct HidReport     *reports;     /* the reports, in the order their first field appears */
    struct HidCounts            count;       /* how many entries each table has; all 0 after an error */
    BOOL                        usesReportIds; /* the descriptor has a Report ID item: every report starts with its ID octet */
};

/* A received report, taken apart. */
struct HidReportData
{
    const UBYTE *data;   /* the report's data: what follows the report ID */
    ULONG        length; /* its length in octets */
    UBYTE        id;     /* the report ID, 0 when the descriptor uses none */
};

/* The descriptor. */
enum HidError hid_measure(const UBYTE *descriptor, ULONG length, struct HidCounts *needed);
enum HidError hid_parse(const UBYTE *descriptor, ULONG length, const struct HidStorage *storage,
                        struct HidDescriptor *parsed);

/* Finding things in a parsed descriptor. */
const struct HidReport *hid_find_report(const struct HidDescriptor *parsed, enum HidReportKind kind, UBYTE id);
ULONG hid_report_prefix(const struct HidDescriptor *parsed);
ULONG hid_report_length(const struct HidDescriptor *parsed, enum HidReportKind kind, UBYTE id);
ULONG hid_field_usage_count(const struct HidDescriptor *parsed, const struct HidField *field);
ULONG hid_field_usage(const struct HidDescriptor *parsed, const struct HidField *field, ULONG index);
ULONG hid_element_usage(const struct HidDescriptor *parsed, const struct HidField *field, ULONG element);
const struct HidField *hid_find_usage(const struct HidDescriptor *parsed, enum HidReportKind kind, ULONG usage,
                                      const struct HidField *after, ULONG *index);
const struct HidCollection *hid_field_application(const struct HidDescriptor *parsed, const struct HidField *field);

/* Reports. Every data and length below is a report's data, without the report ID. */
BOOL hid_report_split(const struct HidDescriptor *parsed, const UBYTE *report, ULONG length,
                      struct HidReportData *split);
ULONG hid_report_start(const struct HidDescriptor *parsed, enum HidReportKind kind, UBYTE id, UBYTE *report,
                       ULONG capacity);
BOOL hid_get_value(const struct HidField *field, ULONG element, const UBYTE *data, ULONG length, LONG *value);
BOOL hid_set_value(const struct HidField *field, ULONG element, LONG value, UBYTE *data, ULONG length);
BOOL hid_in_range(const struct HidField *field, LONG value);
ULONG hid_get_array_usage(const struct HidDescriptor *parsed, const struct HidField *field, ULONG element,
                          const UBYTE *data, ULONG length);

#endif /* HID_PARSER_H */
