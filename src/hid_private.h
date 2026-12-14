/* SPDX-License-Identifier: MPL-2.0 */
/*
 * hid_private.h - what the library's sources share: the items of a report
 * descriptor (section 6.2.2 of the HID specification) and their reader.
 */

#ifndef HID_PRIVATE_H
#define HID_PRIVATE_H

#include <hid/parser.h>

#define HID_OCTET_BITS 8u /* bits in an octet */

/* The type of an item: bits 2 and 3 of its first octet. */
enum HidItemType : UBYTE
{
    HID_ITEM_MAIN = 0,     /* makes fields and collections */
    HID_ITEM_GLOBAL = 1,   /* holds until changed */
    HID_ITEM_LOCAL = 2,    /* holds until the next Main item */
    HID_ITEM_RESERVED = 3, /* reserved; long items are of this type */
};

/* One short item. */
struct HidItem
{
    ULONG value; /* its data as an unsigned number, 0 when it has none */
    UBYTE size;  /* the data's size in octets: 0, 1, 2 or 4 */
    UBYTE type;  /* enum HidItemType */
    UBYTE tag;   /* what the item is, within its type */
};

/* A place in a descriptor. */
struct HidCursor
{
    const UBYTE *data;     /* the descriptor */
    ULONG        length;   /* its length in octets */
    ULONG        position; /* the next octet to read */
};

BOOL hid_item_next(struct HidCursor *cursor, struct HidItem *item);
LONG hid_item_signed(const struct HidItem *item);

#endif /* HID_PRIVATE_H */
