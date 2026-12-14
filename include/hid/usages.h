/* SPDX-License-Identifier: MPL-2.0 */
/*
 * usages.h - the usage pages and usage IDs that keyboards, mice and their
 * LEDs use (HID Usage Tables 1.5). A full usage is HID_USAGE(page, id).
 */

#ifndef HID_USAGES_H
#define HID_USAGES_H

#include <exec/types.h>

/* Usage pages. */
enum HidUsagePage : UWORD
{
    HID_PAGE_GENERIC_DESKTOP = 0x0001, /* pointers, mice, keyboards as devices, axes */
    HID_PAGE_KEYBOARD = 0x0007,        /* the keys of keyboards and keypads */
    HID_PAGE_LED = 0x0008,             /* indicators */
    HID_PAGE_BUTTON = 0x0009,          /* buttons: the usage ID is the button's number, from 1 */
    HID_PAGE_CONSUMER = 0x000C,        /* media and application keys */
    HID_PAGE_VENDOR_FIRST = 0xFF00,    /* from here on the vendor's own */
};

/* Generic Desktop page. */
enum HidDesktopUsage : UWORD
{
    HID_DESKTOP_POINTER = 0x01,        /* a physical collection of axes */
    HID_DESKTOP_MOUSE = 0x02,          /* application collection */
    HID_DESKTOP_JOYSTICK = 0x04,       /* application collection */
    HID_DESKTOP_GAMEPAD = 0x05,        /* application collection */
    HID_DESKTOP_KEYBOARD = 0x06,       /* application collection */
    HID_DESKTOP_KEYPAD = 0x07,         /* application collection */
    HID_DESKTOP_X = 0x30,              /* left to right */
    HID_DESKTOP_Y = 0x31,              /* far to near */
    HID_DESKTOP_Z = 0x32,              /* high to low */
    HID_DESKTOP_WHEEL = 0x38,          /* the scroll wheel */
    HID_DESKTOP_HAT_SWITCH = 0x39,     /* a direction switch */
    HID_DESKTOP_RESOLUTION_MULTIPLIER = 0x48, /* a feature that scales a wheel */
    HID_DESKTOP_SYSTEM_CONTROL = 0x80, /* application collection: power, sleep, wake */
};

/* Keyboard/Keypad page: the ends of its ranges. Usage n between HID_KEY_A and HID_KEY_Z is that letter. */
enum HidKeyUsage : UWORD
{
    HID_KEY_NONE = 0x00,            /* no key in this array element */
    HID_KEY_ERROR_ROLLOVER = 0x01,  /* too many keys down: in every element of the array */
    HID_KEY_POST_FAIL = 0x02,       /* the keyboard's self-test failed */
    HID_KEY_ERROR_UNDEFINED = 0x03, /* an error with no better name */
    HID_KEY_A = 0x04,               /* the first key that is a key */
    HID_KEY_Z = 0x1D,               /* the last letter */
    HID_KEY_CAPS_LOCK = 0x39,       /* Caps Lock */
    HID_KEY_SCROLL_LOCK = 0x47,     /* Scroll Lock */
    HID_KEY_NUM_LOCK = 0x53,        /* Num Lock and Clear on the keypad */
    HID_KEY_LEFT_CONTROL = 0xE0,    /* the first modifier */
    HID_KEY_LEFT_SHIFT = 0xE1,      /* left Shift */
    HID_KEY_LEFT_ALT = 0xE2,        /* left Alt */
    HID_KEY_LEFT_GUI = 0xE3,        /* left GUI (Amiga, Windows, Command) */
    HID_KEY_RIGHT_CONTROL = 0xE4,   /* right Control */
    HID_KEY_RIGHT_SHIFT = 0xE5,     /* right Shift */
    HID_KEY_RIGHT_ALT = 0xE6,       /* right Alt */
    HID_KEY_RIGHT_GUI = 0xE7,       /* the last modifier */
};

/* LED page. */
enum HidLedUsage : UWORD
{
    HID_LED_NUM_LOCK = 0x01,    /* Num Lock */
    HID_LED_CAPS_LOCK = 0x02,   /* Caps Lock */
    HID_LED_SCROLL_LOCK = 0x03, /* Scroll Lock */
    HID_LED_COMPOSE = 0x04,     /* Compose */
    HID_LED_KANA = 0x05,        /* Kana */
};

/* Button page. */
enum HidButtonUsage : UWORD
{
    HID_BUTTON_1 = 0x01, /* the primary button (left) */
    HID_BUTTON_2 = 0x02, /* the secondary button (right) */
    HID_BUTTON_3 = 0x03, /* the third button (middle) */
};

/* Consumer page. */
enum HidConsumerUsage : UWORD
{
    HID_CONSUMER_CONTROL = 0x0001,          /* application collection */
    HID_CONSUMER_SCAN_NEXT_TRACK = 0x00B5,  /* next track */
    HID_CONSUMER_SCAN_PREVIOUS_TRACK = 0x00B6, /* previous track */
    HID_CONSUMER_PLAY_PAUSE = 0x00CD,       /* play or pause */
    HID_CONSUMER_MUTE = 0x00E2,             /* mute */
    HID_CONSUMER_VOLUME_INCREMENT = 0x00E9, /* volume up */
    HID_CONSUMER_VOLUME_DECREMENT = 0x00EA, /* volume down */
    HID_CONSUMER_AC_PAN = 0x0238,           /* the horizontal scroll wheel */
};

#endif /* HID_USAGES_H */
