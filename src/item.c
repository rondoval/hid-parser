/* SPDX-License-Identifier: MPL-2.0 */
/*
 * item.c - reading the items of a report descriptor one by one.
 */

#include "hid_private.h"

#define PREFIX_SIZE_MASK 0x03u /* the size code in an item's first octet */
#define PREFIX_TYPE_SHIFT 2u   /* the type sits above it */
#define PREFIX_TYPE_MASK 0x03u /* the type, once shifted down */
#define PREFIX_TAG_SHIFT 4u    /* the tag sits above the type */
#define PREFIX_LONG 0xFEu      /* the first octet of a long item */
#define SIZE_CODE_FOUR 3u      /* this size code means four octets; the others mean themselves */
#define SIZE_FOUR 4u           /* the largest data of a short item, in octets */
#define LONG_HEADER 2u         /* a long item's data size and tag, one octet each */
#define SIGN_BIT 0x80u         /* the sign of a value's top octet */

/**
 * cursor_left() - How much of the descriptor is left.
 * @cursor: the place in the descriptor
 *
 * Return: the octets not yet read.
 */
static ULONG cursor_left(const struct HidCursor *cursor)
{
    return cursor->length - cursor->position;
}

/**
 * long_item() - Pass over the rest of a long item.
 * @cursor: behind the item's first octet; left behind the item
 *
 * Return: FALSE when the descriptor ends inside the item.
 */
static BOOL long_item(struct HidCursor *cursor)
{
    if (cursor_left(cursor) < LONG_HEADER)
    {
        return FALSE;
    }

    ULONG size = cursor->data[cursor->position];

    cursor->position += LONG_HEADER;
    if (cursor_left(cursor) < size)
    {
        return FALSE;
    }
    cursor->position += size;

    return TRUE;
}

/**
 * hid_item_next() - Read the next item of a descriptor.
 * @cursor: where the item starts, with at least one octet left; left behind the item
 * @item: where the item goes; a long item is given as a reserved item without data
 *
 * Return: FALSE when the descriptor ends inside the item.
 */
BOOL hid_item_next(struct HidCursor *cursor, struct HidItem *item)
{
    UBYTE prefix = cursor->data[cursor->position];
    ULONG code = prefix & PREFIX_SIZE_MASK;
    ULONG size = code == SIZE_CODE_FOUR ? SIZE_FOUR : code;

    cursor->position++;
    item->value = 0;
    item->size = 0;
    item->type = (UBYTE)((prefix >> PREFIX_TYPE_SHIFT) & PREFIX_TYPE_MASK);
    item->tag = (UBYTE)(prefix >> PREFIX_TAG_SHIFT);
    if (prefix == PREFIX_LONG)
    {
        return long_item(cursor);
    }
    if (cursor_left(cursor) < size)
    {
        return FALSE;
    }
    for (ULONG index = 0; index < size; index++)
    {
        ULONG octet = cursor->data[cursor->position + index];

        item->value |= octet << (index * HID_OCTET_BITS);
    }
    item->size = (UBYTE)size;
    cursor->position += size;

    return TRUE;
}

/**
 * hid_item_signed() - An item's data as a signed number.
 * @item: the item
 *
 * Return: the data, with the sign of its top octet; 0 when the item has none.
 */
LONG hid_item_signed(const struct HidItem *item)
{
    ULONG value = item->value;

    if (item->size > 0 && item->size < SIZE_FOUR)
    {
        ULONG bits = item->size * HID_OCTET_BITS;

        if (((value >> (bits - HID_OCTET_BITS)) & SIGN_BIT) != 0)
        {
            value |= ~0u << bits;
        }
    }

    return (LONG)value;
}
