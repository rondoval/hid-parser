/* SPDX-License-Identifier: MPL-2.0 */
/*
 * hid_host.c - the library on the development host: parses a descriptor
 * and prints what the library found, then runs commands on it. The tests
 * (test_*.py) drive it and check what it prints.
 *
 *   hid_host <descriptor> [command...]
 *   hid_host --batch          the same lines from standard input, "---" after each
 *
 * A descriptor and every other run of octets is hexadecimal, "-" for none.
 * A kind is "input", "output" or "feature". Commands:
 *
 *   room:F,U,C,R              the sizes of the four tables (default: what hid_measure() says)
 *   read:KIND:REPORT          the values of a report as transferred
 *   data:KIND:ID:DATA         the values of a report's data, its ID apart
 *   start:KIND:ID:CAPACITY    hid_report_start() into a buffer of that size
 *   build:KIND:ID:USAGE=VALUE[,USAGE=VALUE...]   a report to send
 *   set:FIELD:ELEMENT:VALUE:DATA   hid_set_value() into data
 *   find:KIND:USAGE           the fields that list a usage
 *   length:KIND:ID            hid_report_length()
 *
 * Every buffer the library is given is allocated at its exact size, so the
 * address sanitizer sees a read or write one octet outside it.
 */

#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include <hid/parser.h>

#define PARTS_MAX 8        /* the most parts a command has */
#define ARGUMENTS_MAX 64   /* the most arguments on a batch line */
#define LINE_MAX_OCTETS 1000000 /* the longest batch line */
#define HEX_BASE 16        /* the base of hexadecimal */
#define HEX_DIGITS 2       /* digits in an octet */

/* One run of the program. */
struct Host
{
    UBYTE               *descriptor; /* the descriptor, allocated at its size */
    ULONG                length;     /* its length */
    struct HidStorage    storage;    /* the four tables, each allocated at its size */
    struct HidDescriptor parsed;     /* what hid_parse() made */
    enum HidError        error;      /* what hid_parse() said */
};

/* A command and the function that runs it. */
struct Command
{
    const char *name;                                      /* the command's first part */
    int         parts;                                     /* how many parts it has */
    void (*run)(const struct Host *host, char **parts);    /* runs it */
};

/**
 * error_name() - The name of an error.
 * @error: the error
 *
 * Return: its name without the HID_ERROR_ in front.
 */
static const char *error_name(enum HidError error)
{
    static const char *const names[] = {"OK",        "TRUNCATED",      "USAGE_PAGE",      "REPORT_ID",   "REPORT_SIZE",
                                        "LOGICAL_RANGE", "USAGE_RANGE", "DELIMITER",    "PUSH",        "POP",
                                        "COLLECTION_END", "COLLECTION_OPEN", "NO_ROOM"};

    return error < sizeof(names) / sizeof(names[0]) ? names[error] : "?";
}

/**
 * kind_name() - The name of a report kind.
 * @kind: the kind
 *
 * Return: "input", "output" or "feature".
 */
static const char *kind_name(UBYTE kind)
{
    static const char *const names[] = {"?", "input", "output", "feature"};

    return kind < sizeof(names) / sizeof(names[0]) ? names[kind] : "?";
}

/**
 * kind_of() - The report kind a name stands for.
 * @name: "input", "output" or "feature"
 *
 * Return: the kind; the program ends on another name.
 */
static enum HidReportKind kind_of(const char *name)
{
    for (UBYTE kind = HID_REPORT_INPUT; kind <= HID_REPORT_FEATURE; kind++)
    {
        if (strcmp(name, kind_name(kind)) == 0)
        {
            return (enum HidReportKind)kind;
        }
    }
    fprintf(stderr, "hid_host: no report kind %s\n", name);
    exit(2);
}

/**
 * exact() - Allocate a buffer the sanitizer guards on both sides.
 * @size: its size in octets, which may be 0
 *
 * Return: the buffer, filled with a pattern.
 */
static void *exact(size_t size)
{
    void *memory = malloc(size);

    if (memory == NULL)
    {
        fprintf(stderr, "hid_host: no memory\n");
        exit(2);
    }
    memset(memory, 0xA5, size);

    return memory;
}

/**
 * unhex() - Turn hexadecimal text into octets.
 * @text: the text, "-" for no octets
 * @length: where the number of octets goes
 *
 * Return: the octets in a buffer of exactly their size.
 */
static UBYTE *unhex(const char *text, ULONG *length)
{
    size_t digits = strcmp(text, "-") == 0 ? 0 : strlen(text);
    UBYTE *octets = exact(digits / HEX_DIGITS);

    for (size_t index = 0; index < digits / HEX_DIGITS; index++)
    {
        char pair[HEX_DIGITS + 1] = {text[index * HEX_DIGITS], text[index * HEX_DIGITS + 1], 0};

        octets[index] = (UBYTE)strtoul(pair, NULL, HEX_BASE);
    }
    *length = (ULONG)(digits / HEX_DIGITS);

    return octets;
}

/**
 * print_hex() - Print octets as hexadecimal text.
 * @octets: the octets
 * @length: how many; "-" is printed for none
 */
static void print_hex(const UBYTE *octets, ULONG length)
{
    if (length == 0)
    {
        printf("-");
    }
    for (ULONG index = 0; index < length; index++)
    {
        printf("%02x", octets[index]);
    }
}

/**
 * split() - Cut text into parts in place.
 * @text: the text
 * @separator: the character between two parts
 * @parts: where the parts go
 * @most: how many parts there is room for; the last one keeps the rest of the text
 *
 * Return: the number of parts.
 */
static int split(char *text, char separator, char **parts, int most)
{
    int count = 0;

    while (text != NULL && count < most)
    {
        char *end = count + 1 < most ? strchr(text, separator) : NULL;

        parts[count] = text;
        count++;
        if (end != NULL)
        {
            *end = 0;
            end++;
        }
        text = end;
    }

    return count;
}

/**
 * print_extents() - Print a pair of extents the way they are meant.
 * @name: what they are
 * @minimum: the minimum
 * @maximum: the maximum, unsigned when the minimum is not negative
 */
static void print_extents(const char *name, LONG minimum, LONG maximum)
{
    if (minimum < 0)
    {
        printf(" %s=%d..%d", name, minimum, maximum);
    }
    else
    {
        printf(" %s=%u..%u", name, (ULONG)minimum, (ULONG)maximum);
    }
}

/**
 * print_index() - Print a table index.
 * @name: what it is
 * @index: the index; "-" is printed for HID_NONE
 */
static void print_index(const char *name, UWORD index)
{
    if (index == HID_NONE)
    {
        printf(" %s=-", name);
    }
    else
    {
        printf(" %s=%u", name, index);
    }
}

/**
 * print_field() - Print one field.
 * @host: the run
 * @number: the field's place in the table
 */
static void print_field(const struct Host *host, ULONG number)
{
    const struct HidField *field = &host->parsed.fields[number];
    const struct HidCollection *application = hid_field_application(&host->parsed, field);

    printf("field %u kind=%s id=%u offset=%u size=%u count=%u flags=%03x", number, kind_name(field->kind),
           field->reportId, field->bitOffset, field->bitSize, field->count, field->flags);
    print_extents("logical", field->logicalMinimum, field->logicalMaximum);
    print_extents("physical", field->physicalMinimum, field->physicalMaximum);
    printf(" unit=%x exponent=%d", field->unit, field->unitExponent);
    print_index("collection", field->collection);
    printf(" application=%08x", application == NULL ? HID_USAGE_NONE : application->usage);
    printf(" nusages=%u usages=", hid_field_usage_count(&host->parsed, field));
    for (ULONG index = 0; index < field->usageRanges; index++)
    {
        const struct HidUsageRange *range = &host->parsed.usages[field->usageFirst + index];

        printf("%s%04x:%04x-%04x%s", index > 0 ? "," : "", range->page, range->first, range->last,
               range->extended ? "x" : "");
    }
    printf("\n");
}

/**
 * print_tables() - Print everything hid_parse() made.
 * @host: the run
 */
static void print_tables(const struct Host *host)
{
    const struct HidDescriptor *parsed = &host->parsed;

    for (ULONG index = 0; index < parsed->count.collections; index++)
    {
        const struct HidCollection *collection = &parsed->collections[index];

        printf("collection %u type=%u usage=%08x", index, collection->type, collection->usage);
        print_index("parent", collection->parent);
        printf("\n");
    }
    for (ULONG index = 0; index < parsed->count.reports; index++)
    {
        const struct HidReport *report = &parsed->reports[index];

        printf("report %u kind=%s id=%u bits=%u length=%u\n", index, kind_name(report->kind), report->id,
               report->bitSize, hid_report_length(parsed, (enum HidReportKind)report->kind, report->id));
    }
    for (ULONG index = 0; index < parsed->count.fields; index++)
    {
        print_field(host, index);
    }
}

/**
 * print_element() - Print what one element of a field holds in a report.
 * @host: the run
 * @number: the field's place in the table
 * @element: the element
 * @data: the report's data, allocated at its size
 * @length: its length
 */
static void print_element(const struct Host *host, ULONG number, ULONG element, const UBYTE *data, ULONG length)
{
    const struct HidField *field = &host->parsed.fields[number];
    LONG value;

    if (!hid_get_value(field, element, data, length, &value))
    {
        printf("short field=%u element=%u\n", number, element);
        return;
    }
    if ((field->flags & HID_FIELD_VARIABLE) != 0)
    {
        printf("value field=%u element=%u usage=%08x", number, element,
               hid_element_usage(&host->parsed, field, element));
    }
    else
    {
        printf("array field=%u element=%u usage=%08x", number, element,
               hid_get_array_usage(&host->parsed, field, element, data, length));
    }
    printf(field->logicalMinimum < 0 ? " value=%d" : " value=%u", value);
    printf(" inrange=%d\n", hid_in_range(field, value));
}

/**
 * print_values() - Print the values of all fields of a report.
 * @host: the run
 * @kind: the report's kind
 * @id: its report ID
 * @data: the report's data, allocated at its size
 * @length: its length
 */
static void print_values(const struct Host *host, enum HidReportKind kind, UBYTE id, const UBYTE *data,
                         ULONG length)
{
    for (ULONG number = 0; number < host->parsed.count.fields; number++)
    {
        const struct HidField *field = &host->parsed.fields[number];

        if (field->kind != kind || field->reportId != id)
        {
            continue;
        }
        for (ULONG element = 0; element < field->count; element++)
        {
            print_element(host, number, element, data, length);
        }
        /* one past the last element: must be refused */
        print_element(host, number, field->count, data, length);
    }
}

/**
 * command_read() - read:KIND:REPORT - print the values of a report as transferred.
 * @host: the run
 * @parts: the command's parts
 */
static void command_read(const struct Host *host, char **parts)
{
    ULONG length;
    UBYTE *report = unhex(parts[2], &length);
    struct HidReportData split;

    if (hid_report_split(&host->parsed, report, length, &split))
    {
        printf("read id=%u length=%u\n", split.id, split.length);
        /* the data again in a buffer of its own, so that its start is guarded too */
        UBYTE *data = exact(split.length);

        memcpy(data, split.data, split.length);
        print_values(host, kind_of(parts[1]), split.id, data, split.length);
        free(data);
    }
    else
    {
        printf("read rejected\n");
    }
    free(report);
}

/**
 * command_data() - data:KIND:ID:DATA - print the values of a report's data.
 * @host: the run
 * @parts: the command's parts
 */
static void command_data(const struct Host *host, char **parts)
{
    ULONG length;
    UBYTE *data = unhex(parts[3], &length);

    print_values(host, kind_of(parts[1]), (UBYTE)strtoul(parts[2], NULL, 0), data, length);
    free(data);
}

/**
 * command_start() - start:KIND:ID:CAPACITY - start a report in a buffer of a given size.
 * @host: the run
 * @parts: the command's parts
 */
static void command_start(const struct Host *host, char **parts)
{
    ULONG capacity = (ULONG)strtoul(parts[3], NULL, 0);
    UBYTE *report = exact(capacity);
    ULONG length = hid_report_start(&host->parsed, kind_of(parts[1]), (UBYTE)strtoul(parts[2], NULL, 0), report,
                                    capacity);

    printf("start length=%u report=", length);
    print_hex(report, length);
    printf("\n");
    free(report);
}

/**
 * build_set() - Set the element that carries a usage in a report being built.
 * @host: the run
 * @kind: the report's kind
 * @id: its report ID
 * @pair: "USAGE=VALUE"
 * @data: the report's data
 * @length: its length
 *
 * Return: FALSE when the report has no such usage, or the value was refused.
 */
static BOOL build_set(const struct Host *host, enum HidReportKind kind, UBYTE id, char *pair, UBYTE *data,
                      ULONG length)
{
    char *parts[2];
    const struct HidField *field = NULL;
    ULONG index = 0;

    if (split(pair, '=', parts, 2) != 2)
    {
        return FALSE;
    }

    ULONG usage = (ULONG)strtoul(parts[0], NULL, HEX_BASE);

    do
    {
        field = hid_find_usage(&host->parsed, kind, usage, field, &index);
    } while (field != NULL && field->reportId != id);

    return field != NULL && hid_set_value(field, index, (LONG)strtol(parts[1], NULL, 0), data, length);
}

/**
 * command_build() - build:KIND:ID:USAGE=VALUE,... - build a report to send.
 * @host: the run
 * @parts: the command's parts
 */
static void command_build(const struct Host *host, char **parts)
{
    enum HidReportKind kind = kind_of(parts[1]);
    UBYTE id = (UBYTE)strtoul(parts[2], NULL, 0);
    ULONG capacity = hid_report_length(&host->parsed, kind, id);
    UBYTE *report = exact(capacity);
    ULONG length = hid_report_start(&host->parsed, kind, id, report, capacity);
    ULONG prefix = hid_report_prefix(&host->parsed);
    char *pairs[ARGUMENTS_MAX];
    int count = split(parts[3], ',', pairs, ARGUMENTS_MAX);
    BOOL good = (BOOL)(length > 0);

    for (int index = 0; good && index < count; index++)
    {
        good = build_set(host, kind, id, pairs[index], report + prefix, length - prefix);
    }
    if (good)
    {
        printf("built ");
        print_hex(report, length);
        printf("\n");
    }
    else
    {
        printf("build failed\n");
    }
    free(report);
}

/**
 * command_set() - set:FIELD:ELEMENT:VALUE:DATA - set one element in data.
 * @host: the run
 * @parts: the command's parts
 */
static void command_set(const struct Host *host, char **parts)
{
    ULONG number = (ULONG)strtoul(parts[1], NULL, 0);
    ULONG length;
    UBYTE *data = unhex(parts[4], &length);

    if (number < host->parsed.count.fields)
    {
        BOOL good = hid_set_value(&host->parsed.fields[number], (ULONG)strtoul(parts[2], NULL, 0),
                                  (LONG)strtoll(parts[3], NULL, 0), data, length);

        printf("set ok=%d data=", good);
        print_hex(data, length);
        printf("\n");
    }
    else
    {
        printf("set nofield\n");
    }
    free(data);
}

/**
 * command_find() - find:KIND:USAGE - print the fields that list a usage.
 * @host: the run
 * @parts: the command's parts
 */
static void command_find(const struct Host *host, char **parts)
{
    enum HidReportKind kind = kind_of(parts[1]);
    ULONG usage = (ULONG)strtoul(parts[2], NULL, HEX_BASE);
    const struct HidField *field = NULL;
    ULONG index = 0;

    while ((field = hid_find_usage(&host->parsed, kind, usage, field, &index)) != NULL)
    {
        printf("found field=%u index=%u usage=%08x\n", (ULONG)(field - host->parsed.fields), index,
               hid_field_usage(&host->parsed, field, index));
    }
    /* the place is optional */
    printf("found end first=%d\n", hid_find_usage(&host->parsed, kind, usage, NULL, NULL) != NULL);
}

/**
 * command_length() - length:KIND:ID - print the length of a report.
 * @host: the run
 * @parts: the command's parts
 */
static void command_length(const struct Host *host, char **parts)
{
    enum HidReportKind kind = kind_of(parts[1]);
    UBYTE id = (UBYTE)strtoul(parts[2], NULL, 0);

    printf("length %u found=%d\n", hid_report_length(&host->parsed, kind, id),
           hid_find_report(&host->parsed, kind, id) != NULL);
}

/**
 * command() - Run one command.
 * @host: the run, with a parsed descriptor
 * @text: the command; cut into its parts in place
 */
static void command(const struct Host *host, char *text)
{
    static const struct Command commands[] = {
        {"read", 3, command_read},   {"data", 4, command_data}, {"start", 4, command_start},
        {"build", 4, command_build}, {"set", 5, command_set},   {"find", 3, command_find},
        {"length", 3, command_length},
    };
    char *parts[PARTS_MAX];
    int count = split(text, ':', parts, PARTS_MAX);

    for (size_t index = 0; index < sizeof(commands) / sizeof(commands[0]); index++)
    {
        if (strcmp(parts[0], commands[index].name) == 0 && count == commands[index].parts)
        {
            commands[index].run(host, parts);
            return;
        }
    }
    fprintf(stderr, "hid_host: bad command %s\n", parts[0]);
    exit(2);
}

/**
 * allocate() - Allocate the four tables, each at its exact size.
 * @host: the run
 * @capacity: how many entries each table gets
 */
static void allocate(struct Host *host, const struct HidCounts *capacity)
{
    host->storage.capacity = *capacity;
    host->storage.fields = exact(capacity->fields * sizeof(struct HidField));
    host->storage.usages = exact(capacity->usages * sizeof(struct HidUsageRange));
    host->storage.collections = exact(capacity->collections * sizeof(struct HidCollection));
    host->storage.reports = exact(capacity->reports * sizeof(struct HidReport));
}

/**
 * room() - Read the table sizes of a "room:F,U,C,R" argument.
 * @text: the argument
 * @capacity: where the sizes go
 */
static void room(const char *text, struct HidCounts *capacity)
{
    unsigned fields;
    unsigned usages;
    unsigned collections;
    unsigned reports;

    if (sscanf(text, "room:%u,%u,%u,%u", &fields, &usages, &collections, &reports) != 4)
    {
        fprintf(stderr, "hid_host: bad %s\n", text);
        exit(2);
    }
    capacity->fields = (UWORD)fields;
    capacity->usages = (UWORD)usages;
    capacity->collections = (UWORD)collections;
    capacity->reports = (UWORD)reports;
}

/**
 * run() - Parse a descriptor, print it and run the commands on it.
 * @count: the number of arguments
 * @arguments: the descriptor, then the commands
 */
static void run(int count, char **arguments)
{
    struct Host host;
    struct HidCounts needed;
    int next = 1;

    host.descriptor = unhex(arguments[0], &host.length);

    enum HidError error = hid_measure(host.descriptor, host.length, &needed);

    printf("measure error=%s fields=%u usages=%u collections=%u reports=%u\n", error_name(error), needed.fields,
           needed.usages, needed.collections, needed.reports);
    if (count > 1 && strncmp(arguments[1], "room:", strlen("room:")) == 0)
    {
        room(arguments[1], &needed);
        next++;
    }
    allocate(&host, &needed);
    host.error = hid_parse(host.descriptor, host.length, &host.storage, &host.parsed);
    printf("parse error=%s fields=%u usages=%u collections=%u reports=%u ids=%d\n", error_name(host.error),
           host.parsed.count.fields, host.parsed.count.usages, host.parsed.count.collections,
           host.parsed.count.reports, host.parsed.usesReportIds);
    print_tables(&host);
    for (; next < count && host.error == HID_OK; next++)
    {
        command(&host, arguments[next]);
    }
    free(host.storage.fields);
    free(host.storage.usages);
    free(host.storage.collections);
    free(host.storage.reports);
    free(host.descriptor);
}

/**
 * batch() - Run every line of standard input as a command line of its own.
 */
static void batch(void)
{
    char *line = exact(LINE_MAX_OCTETS);

    while (fgets(line, LINE_MAX_OCTETS, stdin) != NULL)
    {
        char *arguments[ARGUMENTS_MAX];

        line[strcspn(line, "\n")] = 0;

        int count = split(line, ' ', arguments, ARGUMENTS_MAX);

        if (count > 0 && arguments[0][0] != 0)
        {
            run(count, arguments);
        }
        printf("---\n");
    }
    free(line);
}

/**
 * main() - The program.
 * @count: the number of arguments
 * @arguments: the arguments
 *
 * Return: 0, or 2 when the arguments make no sense.
 */
int main(int count, char **arguments)
{
    if (count < 2)
    {
        fprintf(stderr, "usage: hid_host <descriptor> [command...] | --batch\n");
        return 2;
    }
    if (strcmp(arguments[1], "--batch") == 0)
    {
        batch();
    }
    else
    {
        run(count - 1, arguments + 1);
    }

    return 0;
}
