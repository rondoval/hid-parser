/* SPDX-License-Identifier: MPL-2.0 */
/*
 * descriptor.c - parsing a report descriptor into the caller's tables.
 *
 * The descriptor is walked once. Global items change the item state table,
 * Push and Pop save and restore it, Local items collect usages, and each
 * Main item uses what has gathered: Input, Output and Feature make a field
 * and lengthen their report, Collection and End Collection open and close
 * a collection. Then the usages are forgotten.
 *
 * A table that is too small is counted past its end but not written, so
 * that hid_measure() can run the same code with no tables at all.
 */

#include "hid_private.h"

#define REPORT_KINDS 3u   /* Input, Output and Feature */
#define REPORT_IDS 256u   /* the report IDs an octet holds, 0 included */
#define REPORT_ID_LAST 255u /* the highest report ID */
#define SEEN_OCTETS (REPORT_IDS / HID_OCTET_BITS) /* a bit for every report ID */
#define REPORT_BITS_MAX ((HID_REPORT_OCTETS_MAX - 1u) * HID_OCTET_BITS) /* the longest report's data: one octet is the ID's */
#define USAGE_PAGE_LAST 0xFFFFu /* the highest usage page */
#define COLLECTION_TYPE_MASK 0xFFu /* the type in a Collection item's data */
#define FIELD_FLAGS_MASK 0xFFFFu /* the flags kept of an Input, Output or Feature item's data */
#define EXTENDED_USAGE_SIZE 4u /* a usage item of this many octets names its page */
#define EXPONENT_NIBBLE_SIZE 1u /* a Unit Exponent of one octet can be a four-bit code */
#define EXPONENT_NIBBLE_LAST 15u /* the highest four-bit code */
#define EXPONENT_NIBBLE_NEGATIVE 8u /* codes from here on are negative */
#define EXPONENT_NIBBLE_VALUES 16 /* how many codes there are */

/* Main item tags. */
enum MainTag : UBYTE
{
    MAIN_INPUT = 0x8,          /* an input field */
    MAIN_OUTPUT = 0x9,         /* an output field */
    MAIN_COLLECTION = 0xA,     /* opens a collection */
    MAIN_FEATURE = 0xB,        /* a feature field */
    MAIN_END_COLLECTION = 0xC, /* closes a collection */
};

/* Global item tags. */
enum GlobalTag : UBYTE
{
    GLOBAL_USAGE_PAGE = 0x0,       /* the page of the usages that name none */
    GLOBAL_LOGICAL_MINIMUM = 0x1,  /* the first of the four extents */
    GLOBAL_LOGICAL_MAXIMUM = 0x2,  /* the highest value reported */
    GLOBAL_PHYSICAL_MINIMUM = 0x3, /* the logical minimum in units */
    GLOBAL_PHYSICAL_MAXIMUM = 0x4, /* the last of the four extents */
    GLOBAL_UNIT_EXPONENT = 0x5,    /* the unit's power of ten */
    GLOBAL_UNIT = 0x6,             /* the unit */
    GLOBAL_REPORT_SIZE = 0x7,      /* bits in an element */
    GLOBAL_REPORT_ID = 0x8,        /* the report the next fields go to */
    GLOBAL_REPORT_COUNT = 0x9,     /* elements in a field */
    GLOBAL_PUSH = 0xA,             /* saves the global items */
    GLOBAL_POP = 0xB,              /* brings them back */
};

/* Local item tags; the others (designators, strings) are passed over. */
enum LocalTag : UBYTE
{
    LOCAL_USAGE = 0x0,         /* one usage */
    LOCAL_USAGE_MINIMUM = 0x1, /* the first usage of a run */
    LOCAL_USAGE_MAXIMUM = 0x2, /* the last usage of a run */
    LOCAL_DELIMITER = 0xA,     /* opens or closes a set of alternative usages */
};

/* The four extents, in the order of their tags. */
enum Extent : UBYTE
{
    EXTENT_LOGICAL_MINIMUM = 0,  /* Logical Minimum */
    EXTENT_LOGICAL_MAXIMUM = 1,  /* Logical Maximum */
    EXTENT_PHYSICAL_MINIMUM = 2, /* Physical Minimum */
    EXTENT_PHYSICAL_MAXIMUM = 3, /* Physical Maximum */
    EXTENT_COUNT = 4,            /* how many there are */
};

/* The data of a Delimiter item. */
enum DelimiterData : UBYTE
{
    DELIMITER_CLOSE = 0, /* the set ends */
    DELIMITER_OPEN = 1,  /* a set starts */
};

/* Where the parser is in a set of alternative usages. */
enum DelimiterState : UBYTE
{
    DELIMITER_OUTSIDE = 0, /* in no set */
    DELIMITER_WAITING = 1, /* in a set, before its first usage */
    DELIMITER_TAKEN = 2,   /* in a set, behind its first usage: the others are passed over */
};

/* The global items: what Push saves and Pop brings back. */
struct Globals
{
    struct HidItem extent[EXTENT_COUNT]; /* the extents as their items: the sign is decided at the Main item */
    ULONG          unit;                 /* Unit */
    LONG           unitExponent;         /* Unit Exponent */
    ULONG          reportSize;           /* Report Size */
    ULONG          reportCount;          /* Report Count */
    UWORD          usagePage;            /* Usage Page */
    UBYTE          reportId;             /* Report ID, 0 before the first */
};

/* The local items: what the next Main item uses up. */
struct Locals
{
    struct HidUsageRange minimum;      /* the Usage Minimum waiting for its Maximum */
    struct HidUsageRange maximum;      /* the Usage Maximum waiting for its Minimum */
    ULONG                pending;      /* the usage ranges gathered, behind the kept ones in the usage table */
    BOOL                 haveMinimum;  /* minimum is set */
    BOOL                 haveMaximum;  /* maximum is set */
    UBYTE                delimiter;    /* enum DelimiterState */
};

/* The parser. */
struct Parser
{
    struct Globals    globals;                 /* the item state table */
    struct Globals    stack[HID_PUSH_DEPTH];   /* what Push saved */
    struct Locals     locals;                  /* the usages since the last Main item */
    struct HidStorage storage;                 /* the caller's tables */
    struct HidCounts  count;                   /* the entries made, written or not */
    struct HidReport  spare;                   /* stands in for a report the table has no room for */
    ULONG             usagePeak;               /* the most usage entries in use at once, pending ones included */
    ULONG             pushed;                  /* entries of stack in use */
    ULONG             depth;                   /* collections open */
    UWORD             collection;              /* the innermost open collection, HID_NONE for none */
    BOOL              usesReportIds;           /* a Report ID item was seen */
    UBYTE             seen[REPORT_KINDS][SEEN_OCTETS]; /* a bit for every report that has a field */
};

/**
 * clear() - Fill memory with zeroes.
 * @memory: the memory
 * @size: its size in octets
 */
static void clear(void *memory, ULONG size)
{
    UBYTE *octets = memory;

    for (ULONG index = 0; index < size; index++)
    {
        octets[index] = 0;
    }
}

/**
 * copy_globals() - Copy the global items.
 * @to: where they go
 * @from: where they are
 *
 * Octet by octet: a structure assignment of this size can become a call to
 * memcpy(), and the library calls nothing.
 */
static void copy_globals(struct Globals *to, const struct Globals *from)
{
    UBYTE *target = (UBYTE *)to;
    const UBYTE *source = (const UBYTE *)from;

    for (ULONG index = 0; index < sizeof(*to); index++)
    {
        target[index] = source[index];
    }
}

/**
 * make_usage() - The usage a range starts with.
 * @parser: the parser, for the usage page
 * @range: a range whose page may still be open
 *
 * Return: the range's first usage, on its own page or else on the current one.
 */
static ULONG make_usage(const struct Parser *parser, const struct HidUsageRange *range)
{
    UWORD page = range->extended ? range->page : parser->globals.usagePage;

    return HID_USAGE(page, range->first);
}

/**
 * usage_add() - Gather a usage range for the next Main item.
 * @parser: the parser
 * @range: the range; its page is still open unless it is extended
 *
 * Return: HID_ERROR_NO_ROOM when no table could hold as many.
 */
static enum HidError usage_add(struct Parser *parser, const struct HidUsageRange *range)
{
    ULONG index = parser->count.usages + parser->locals.pending;

    if (index + 1 >= HID_NONE)
    {
        return HID_ERROR_NO_ROOM;
    }
    if (index < parser->storage.capacity.usages)
    {
        parser->storage.usages[index] = *range;
    }
    parser->locals.pending++;
    if (index + 1 > parser->usagePeak)
    {
        parser->usagePeak = index + 1;
    }
    if (parser->locals.delimiter == DELIMITER_WAITING)
    {
        parser->locals.delimiter = DELIMITER_TAKEN;
    }

    return HID_OK;
}

/**
 * range_add() - Gather the run of usages between a Usage Minimum and its Maximum.
 * @parser: the parser, with both set
 *
 * Return: HID_ERROR_USAGE_RANGE when the two do not make a run.
 */
static enum HidError range_add(struct Parser *parser)
{
    struct Locals *locals = &parser->locals;
    struct HidUsageRange range = locals->minimum;

    locals->haveMinimum = FALSE;
    locals->haveMaximum = FALSE;
    if (locals->minimum.extended != locals->maximum.extended || locals->minimum.page != locals->maximum.page
        || locals->maximum.first < locals->minimum.first)
    {
        return HID_ERROR_USAGE_RANGE;
    }
    range.last = locals->maximum.first;

    return usage_add(parser, &range);
}

/**
 * delimiter_item() - Open or close a set of alternative usages.
 * @parser: the parser
 * @item: the Delimiter item
 *
 * Only the first usage of a set is kept: the one the device prefers.
 *
 * Return: HID_ERROR_DELIMITER when the item does not fit where it stands.
 */
static enum HidError delimiter_item(struct Parser *parser, const struct HidItem *item)
{
    BOOL inside = parser->locals.delimiter != DELIMITER_OUTSIDE;

    if (item->value == DELIMITER_OPEN && !inside)
    {
        parser->locals.delimiter = DELIMITER_WAITING;
        return HID_OK;
    }
    if (item->value == DELIMITER_CLOSE && inside)
    {
        parser->locals.delimiter = DELIMITER_OUTSIDE;
        return HID_OK;
    }

    return HID_ERROR_DELIMITER;
}

/**
 * local_item() - Take in a Local item.
 * @parser: the parser
 * @item: the item
 *
 * Return: HID_OK, or what is wrong with the item.
 */
static enum HidError local_item(struct Parser *parser, const struct HidItem *item)
{
    struct Locals *locals = &parser->locals;
    BOOL extended = item->size == EXTENDED_USAGE_SIZE;
    UWORD id = HID_USAGE_ID(item->value);
    struct HidUsageRange usage = {extended ? HID_USAGE_PAGE(item->value) : 0, id, id, extended};

    if (item->tag == LOCAL_DELIMITER)
    {
        return delimiter_item(parser, item);
    }
    if (item->tag > LOCAL_USAGE_MAXIMUM || locals->delimiter == DELIMITER_TAKEN)
    {
        return HID_OK;
    }
    if (item->tag == LOCAL_USAGE)
    {
        return usage_add(parser, &usage);
    }
    if (item->tag == LOCAL_USAGE_MINIMUM)
    {
        locals->minimum = usage;
        locals->haveMinimum = TRUE;
    }
    else
    {
        locals->maximum = usage;
        locals->haveMaximum = TRUE;
    }

    return locals->haveMinimum && locals->haveMaximum ? range_add(parser) : HID_OK;
}

/**
 * unit_exponent() - The value of a Unit Exponent item.
 * @item: the item
 *
 * One octet from 0 to 15 is the four-bit code of the Unit item's nibbles,
 * where 8 to 15 stand for -8 to -1; anything else is a signed number.
 *
 * Return: the exponent.
 */
static LONG unit_exponent(const struct HidItem *item)
{
    LONG exponent = hid_item_signed(item);

    if (item->size == EXPONENT_NIBBLE_SIZE && item->value <= EXPONENT_NIBBLE_LAST
        && item->value >= EXPONENT_NIBBLE_NEGATIVE)
    {
        exponent -= EXPONENT_NIBBLE_VALUES;
    }

    return exponent;
}

/**
 * report_id_item() - Take in a Report ID item.
 * @parser: the parser
 * @item: the item
 *
 * Return: HID_ERROR_REPORT_ID when the ID is none a report can have.
 */
static enum HidError report_id_item(struct Parser *parser, const struct HidItem *item)
{
    if (item->value == 0 || item->value > REPORT_ID_LAST)
    {
        return HID_ERROR_REPORT_ID;
    }
    parser->globals.reportId = (UBYTE)item->value;
    parser->usesReportIds = TRUE;

    return HID_OK;
}

/**
 * usage_page_item() - Take in a Usage Page item.
 * @parser: the parser
 * @item: the item
 *
 * Return: HID_ERROR_USAGE_PAGE when the page is beyond 16 bits.
 */
static enum HidError usage_page_item(struct Parser *parser, const struct HidItem *item)
{
    if (item->value > USAGE_PAGE_LAST)
    {
        return HID_ERROR_USAGE_PAGE;
    }
    parser->globals.usagePage = (UWORD)item->value;

    return HID_OK;
}

/**
 * stack_item() - Take in a Push or a Pop item.
 * @parser: the parser
 * @item: the item
 *
 * Return: HID_ERROR_PUSH or HID_ERROR_POP when the stack is full or empty.
 */
static enum HidError stack_item(struct Parser *parser, const struct HidItem *item)
{
    if (item->tag == GLOBAL_PUSH)
    {
        if (parser->pushed == HID_PUSH_DEPTH)
        {
            return HID_ERROR_PUSH;
        }
        copy_globals(&parser->stack[parser->pushed], &parser->globals);
        parser->pushed++;
        return HID_OK;
    }
    if (parser->pushed == 0)
    {
        return HID_ERROR_POP;
    }
    parser->pushed--;
    copy_globals(&parser->globals, &parser->stack[parser->pushed]);

    return HID_OK;
}

/**
 * number_item() - Take in a Global item that sets one number.
 * @parser: the parser
 * @item: the item; a tag that is not known is passed over
 *
 * Return: HID_OK, or what is wrong with the number.
 */
static enum HidError number_item(struct Parser *parser, const struct HidItem *item)
{
    struct Globals *globals = &parser->globals;

    switch (item->tag)
    {
        case GLOBAL_USAGE_PAGE:
            return usage_page_item(parser, item);
        case GLOBAL_UNIT_EXPONENT:
            globals->unitExponent = unit_exponent(item);
            break;
        case GLOBAL_UNIT:
            globals->unit = item->value;
            break;
        case GLOBAL_REPORT_SIZE:
            globals->reportSize = item->value;
            break;
        case GLOBAL_REPORT_ID:
            return report_id_item(parser, item);
        case GLOBAL_REPORT_COUNT:
            globals->reportCount = item->value;
            break;
        default:
            break;
    }

    return HID_OK;
}

/**
 * global_item() - Take in a Global item.
 * @parser: the parser
 * @item: the item
 *
 * Return: HID_OK, or what is wrong with the item.
 */
static enum HidError global_item(struct Parser *parser, const struct HidItem *item)
{
    if (item->tag >= GLOBAL_LOGICAL_MINIMUM && item->tag <= GLOBAL_PHYSICAL_MAXIMUM)
    {
        parser->globals.extent[item->tag - GLOBAL_LOGICAL_MINIMUM] = *item;
        return HID_OK;
    }
    if (item->tag == GLOBAL_PUSH || item->tag == GLOBAL_POP)
    {
        return stack_item(parser, item);
    }

    return number_item(parser, item);
}

/**
 * report_claim() - Find the report a field goes to, adding it when it is new.
 * @parser: the parser
 * @kind: the report's kind
 * @id: its report ID
 *
 * Return: the report; a stand-in of no length when the table has no room for it.
 */
static struct HidReport *report_claim(struct Parser *parser, enum HidReportKind kind, UBYTE id)
{
    UBYTE *seen = &parser->seen[kind - HID_REPORT_INPUT][id / HID_OCTET_BITS];
    UBYTE bit = (UBYTE)(1u << (id % HID_OCTET_BITS));
    ULONG capacity = parser->storage.capacity.reports;
    struct HidReport *report = &parser->spare;

    if ((*seen & bit) == 0)
    {
        *seen |= bit;
        if (parser->count.reports < capacity)
        {
            report = &parser->storage.reports[parser->count.reports];
            report->kind = kind;
            report->id = id;
        }
        report->bitSize = 0;
        parser->count.reports++;
        return report;
    }
    for (ULONG index = 0; index < parser->count.reports && index < capacity; index++)
    {
        report = &parser->storage.reports[index];
        if (report->kind == kind && report->id == id)
        {
            return report;
        }
    }
    parser->spare.bitSize = 0;

    return &parser->spare;
}

/**
 * extents() - Give a field one pair of extents.
 * @minimum: the minimum's item
 * @maximum: the maximum's item
 * @low: where the minimum goes
 * @high: where the maximum goes
 *
 * The maximum is signed only when the minimum is negative, so that a
 * maximum of 255 written in one octet stays 255.
 *
 * Return: FALSE when the maximum is below the minimum.
 */
static BOOL extents(const struct HidItem *minimum, const struct HidItem *maximum, LONG *low, LONG *high)
{
    *low = hid_item_signed(minimum);
    if (*low < 0)
    {
        *high = hid_item_signed(maximum);
        return *high >= *low;
    }
    *high = (LONG)maximum->value;

    return maximum->value >= minimum->value;
}

/**
 * field_fill() - Give a new field what the global items say.
 * @parser: the parser
 * @field: the field
 *
 * Physical extents that are both 0, as they are until an item sets them,
 * stand for the logical ones.
 *
 * Return: HID_ERROR_LOGICAL_RANGE when the logical maximum is below the minimum.
 */
static enum HidError field_fill(const struct Parser *parser, struct HidField *field)
{
    const struct Globals *globals = &parser->globals;
    const struct HidItem *extent = globals->extent;

    field->unit = globals->unit;
    field->unitExponent = globals->unitExponent;
    field->bitSize = (UWORD)globals->reportSize;
    field->count = (UWORD)globals->reportCount;
    field->reportId = globals->reportId;
    field->collection = parser->collection;
    field->usageFirst = parser->count.usages;
    field->usageRanges = (UWORD)parser->locals.pending;
    if (!extents(&extent[EXTENT_LOGICAL_MINIMUM], &extent[EXTENT_LOGICAL_MAXIMUM], &field->logicalMinimum,
                 &field->logicalMaximum))
    {
        return HID_ERROR_LOGICAL_RANGE;
    }
    field->physicalMinimum = field->logicalMinimum;
    field->physicalMaximum = field->logicalMaximum;
    if (extent[EXTENT_PHYSICAL_MINIMUM].value != 0 || extent[EXTENT_PHYSICAL_MAXIMUM].value != 0)
    {
        (void)extents(&extent[EXTENT_PHYSICAL_MINIMUM], &extent[EXTENT_PHYSICAL_MAXIMUM], &field->physicalMinimum,
                      &field->physicalMaximum);
    }

    return HID_OK;
}

/**
 * usages_keep() - Make the gathered usages a new field's own.
 * @parser: the parser
 *
 * The usages that named no page are given the page current now, at the
 * Main item.
 */
static void usages_keep(struct Parser *parser)
{
    ULONG end = parser->count.usages + parser->locals.pending;

    for (ULONG index = parser->count.usages; index < end && index < parser->storage.capacity.usages; index++)
    {
        struct HidUsageRange *range = &parser->storage.usages[index];

        if (!range->extended)
        {
            range->page = parser->globals.usagePage;
        }
    }
    parser->count.usages = (UWORD)end;
}

/**
 * field_add() - Add the field of an Input, Output or Feature item with usages.
 * @parser: the parser
 * @kind: the kind of report the item makes
 * @item: the item
 * @bitOffset: where the field starts in its report
 *
 * A field has at least one entry in the usage table, so there are never
 * more fields than usage_add() lets usages be.
 *
 * Return: HID_OK, or HID_ERROR_LOGICAL_RANGE.
 */
static enum HidError field_add(struct Parser *parser, enum HidReportKind kind, const struct HidItem *item,
                               ULONG bitOffset)
{
    struct HidField spare;
    struct HidField *field = &spare;

    if (parser->count.fields < parser->storage.capacity.fields)
    {
        field = &parser->storage.fields[parser->count.fields];
    }
    field->kind = kind;
    field->bitOffset = bitOffset;
    field->flags = (UWORD)(item->value & FIELD_FLAGS_MASK);

    enum HidError error = field_fill(parser, field);

    if (error == HID_OK)
    {
        parser->count.fields++;
        usages_keep(parser);
    }

    return error;
}

/**
 * data_item() - Take in an Input, Output or Feature item.
 * @parser: the parser
 * @kind: the kind of report the item makes
 * @item: the item
 *
 * An item without usages is padding: it lengthens the report and makes no
 * field. An item of no size or no count makes nothing.
 *
 * Return: HID_OK, or what is wrong with the field.
 */
static enum HidError data_item(struct Parser *parser, enum HidReportKind kind, const struct HidItem *item)
{
    ULONG size = parser->globals.reportSize;
    ULONG count = parser->globals.reportCount;

    if (size == 0 || count == 0)
    {
        return HID_OK;
    }
    if (size > HID_FIELD_SIZE_MAX || count > HID_FIELD_SIZE_MAX)
    {
        return HID_ERROR_REPORT_SIZE;
    }

    struct HidReport *report = report_claim(parser, kind, parser->globals.reportId);
    ULONG bits = size * count;
    enum HidError error = HID_OK;

    if (bits > REPORT_BITS_MAX - report->bitSize)
    {
        return HID_ERROR_REPORT_SIZE;
    }
    if (parser->locals.pending > 0)
    {
        error = field_add(parser, kind, item, report->bitSize);
    }
    report->bitSize += bits;

    return error;
}

/**
 * collection_open() - Take in a Collection item.
 * @parser: the parser
 * @item: the item
 *
 * The collection's usage is the first one gathered.
 *
 * Return: HID_ERROR_NO_ROOM when no table could hold as many collections.
 */
static enum HidError collection_open(struct Parser *parser, const struct HidItem *item)
{
    UWORD index = parser->count.collections;

    if (index + 1u >= HID_NONE)
    {
        return HID_ERROR_NO_ROOM;
    }
    if (index < parser->storage.capacity.collections)
    {
        struct HidCollection *collection = &parser->storage.collections[index];

        collection->usage = HID_USAGE_NONE;
        if (parser->locals.pending > 0 && parser->count.usages < parser->storage.capacity.usages)
        {
            collection->usage = make_usage(parser, &parser->storage.usages[parser->count.usages]);
        }
        collection->parent = parser->collection;
        collection->type = (UBYTE)(item->value & COLLECTION_TYPE_MASK);
    }
    parser->count.collections++;
    parser->collection = index;
    parser->depth++;

    return HID_OK;
}

/**
 * collection_close() - Take in an End Collection item.
 * @parser: the parser
 *
 * Return: HID_ERROR_COLLECTION_END when no collection is open.
 */
static enum HidError collection_close(struct Parser *parser)
{
    UWORD index = parser->collection;

    if (parser->depth == 0)
    {
        return HID_ERROR_COLLECTION_END;
    }
    parser->depth--;
    parser->collection = HID_NONE;
    if (index < parser->storage.capacity.collections)
    {
        parser->collection = parser->storage.collections[index].parent;
    }

    return HID_OK;
}

/**
 * main_item() - Take in a Main item, and forget the Local items before it.
 * @parser: the parser
 * @item: the item; a tag that is not known only forgets the Local items
 *
 * Return: HID_OK, or what is wrong with the item.
 */
static enum HidError main_item(struct Parser *parser, const struct HidItem *item)
{
    enum HidError error = HID_OK;

    if (parser->locals.delimiter != DELIMITER_OUTSIDE)
    {
        return HID_ERROR_DELIMITER;
    }
    switch (item->tag)
    {
        case MAIN_INPUT:
            error = data_item(parser, HID_REPORT_INPUT, item);
            break;
        case MAIN_OUTPUT:
            error = data_item(parser, HID_REPORT_OUTPUT, item);
            break;
        case MAIN_FEATURE:
            error = data_item(parser, HID_REPORT_FEATURE, item);
            break;
        case MAIN_COLLECTION:
            error = collection_open(parser, item);
            break;
        case MAIN_END_COLLECTION:
            error = collection_close(parser);
            break;
        default:
            break;
    }
    parser->locals.pending = 0;
    parser->locals.haveMinimum = FALSE;
    parser->locals.haveMaximum = FALSE;

    return error;
}

/**
 * take_item() - Take in one item.
 * @parser: the parser
 * @item: the item; one of a reserved type is passed over
 *
 * Return: HID_OK, or what is wrong with the item.
 */
static enum HidError take_item(struct Parser *parser, const struct HidItem *item)
{
    switch (item->type)
    {
        case HID_ITEM_MAIN:
            return main_item(parser, item);
        case HID_ITEM_GLOBAL:
            return global_item(parser, item);
        case HID_ITEM_LOCAL:
            return local_item(parser, item);
        default:
            return HID_OK;
    }
}

/**
 * fits() - Whether the caller's tables hold everything the descriptor needs.
 * @parser: the parser, at the end of the descriptor
 *
 * Return: FALSE when a table is too small.
 */
static BOOL fits(const struct Parser *parser)
{
    const struct HidCounts *capacity = &parser->storage.capacity;

    return parser->count.fields <= capacity->fields && parser->usagePeak <= capacity->usages
           && parser->count.collections <= capacity->collections && parser->count.reports <= capacity->reports;
}

/**
 * run() - Parse a descriptor.
 * @parser: the parser, which need not be set up
 * @descriptor: the report descriptor
 * @length: its length in octets
 * @storage: the caller's tables, NULL for none
 *
 * Return: HID_OK, or what is wrong with the descriptor; whether the tables were large enough is not looked at.
 */
static enum HidError run(struct Parser *parser, const UBYTE *descriptor, ULONG length,
                         const struct HidStorage *storage)
{
    struct HidCursor cursor = {descriptor, length, 0};
    enum HidError error = HID_OK;

    clear(parser, sizeof(*parser));
    parser->collection = HID_NONE;
    if (storage != NULL)
    {
        parser->storage = *storage;
    }
    while (error == HID_OK && cursor.position < cursor.length)
    {
        struct HidItem item;

        error = hid_item_next(&cursor, &item) ? take_item(parser, &item) : HID_ERROR_TRUNCATED;
    }
    if (error == HID_OK && parser->depth > 0)
    {
        error = HID_ERROR_COLLECTION_OPEN;
    }

    return error;
}

/**
 * hid_measure() - Find out how large the tables for a descriptor must be.
 * @descriptor: the report descriptor
 * @length: its length in octets
 * @needed: where the table sizes go; all 0 unless HID_OK is returned
 *
 * Everything hid_parse() checks is checked here too, except the length of
 * the reports: a descriptor that measures well can still be refused there
 * with HID_ERROR_REPORT_SIZE.
 *
 * Return: HID_OK, or what is wrong with the descriptor.
 */
enum HidError hid_measure(const UBYTE *descriptor, ULONG length, struct HidCounts *needed)
{
    struct Parser parser;
    enum HidError error = run(&parser, descriptor, length, NULL);

    clear(needed, sizeof(*needed));
    if (error == HID_OK)
    {
        *needed = parser.count;
        needed->usages = (UWORD)parser.usagePeak;
    }

    return error;
}

/**
 * hid_parse() - Parse a report descriptor into the caller's tables.
 * @descriptor: the report descriptor
 * @length: its length in octets
 * @storage: the tables; they must outlive every use of @parsed
 * @parsed: where the result goes; it has no entries unless HID_OK is returned
 *
 * The usage table needs room for the usages of all fields and, while
 * parsing, for those of the item being read: hid_measure() counts both.
 *
 * Return: HID_OK; what is wrong with the descriptor; or HID_ERROR_NO_ROOM when it is sound and a table is too small.
 */
enum HidError hid_parse(const UBYTE *descriptor, ULONG length, const struct HidStorage *storage,
                        struct HidDescriptor *parsed)
{
    struct Parser parser;
    enum HidError error = run(&parser, descriptor, length, storage);

    if (error == HID_OK && !fits(&parser))
    {
        error = HID_ERROR_NO_ROOM;
    }
    clear(parsed, sizeof(*parsed));
    parsed->fields = storage->fields;
    parsed->usages = storage->usages;
    parsed->collections = storage->collections;
    parsed->reports = storage->reports;
    if (error == HID_OK)
    {
        parsed->count = parser.count;
        parsed->usesReportIds = parser.usesReportIds;
    }

    return error;
}
