/* SPDX-License-Identifier: MPL-2.0 */
/*
 * exec/types.h for the native build of the tests: the Amiga types the
 * library uses, with the sizes they have on the Amiga.
 */

#ifndef EXEC_TYPES_H
#define EXEC_TYPES_H

#include <stddef.h>
#include <stdint.h>

typedef int32_t LONG;
typedef uint32_t ULONG;
typedef int16_t WORD;
typedef uint16_t UWORD;
typedef int8_t BYTE;
typedef uint8_t UBYTE;
typedef int16_t BOOL;

#ifndef TRUE
#define TRUE 1
#endif
#ifndef FALSE
#define FALSE 0
#endif

#endif /* EXEC_TYPES_H */
