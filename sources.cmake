# SPDX-License-Identifier: MPL-2.0
#
# The library's sources: the one list that every user and the tests compile, so no
# tested code can differ from shipped code. Include this file and add
# ${HID_PARSER_SOURCES} to a target, with ${HID_PARSER_INCLUDE} on its include path.

set(HID_PARSER_SOURCES
    ${CMAKE_CURRENT_LIST_DIR}/src/descriptor.c
    ${CMAKE_CURRENT_LIST_DIR}/src/item.c
    ${CMAKE_CURRENT_LIST_DIR}/src/lookup.c
    ${CMAKE_CURRENT_LIST_DIR}/src/report.c
)

set(HID_PARSER_INCLUDE ${CMAKE_CURRENT_LIST_DIR}/include)

# What every build of this C is warned about.
set(HID_PARSER_WARNINGS
    -Wall
    -Wextra
    -Werror
    -Wconversion
    -Wsign-conversion
    -Wshadow
    -Wmissing-prototypes
    -Wstrict-prototypes
)
