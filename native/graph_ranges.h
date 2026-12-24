#ifndef VENA_GRAPH_RANGES_H
#define VENA_GRAPH_RANGES_H

#include <stdbool.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include <tree_sitter/api.h>

// Both adapters start a record with these slots and end it with a line range.
// Keep every slot in step with records.blood.
enum { NODE_KIND, NODE_NAME_START, NODE_NAME_END, NODE_LINE };
enum { EXPOSURE_LOCAL, EXPOSURE_EXPORT, EXPOSURE_DEFAULT, EXPOSURE_UNKNOWN };

// Body is the grammar's executable node and a direct child of callable, never
// the variable initializer. One forward pass keeps the last non-comment child
// before it. Sibling lookups restart at the parent, so walking back is quadratic.
static uint32_t header_end(TSNode callable, TSNode body) {
    if (ts_node_is_null(body)) return ts_node_end_byte(callable);
    uint32_t end = 0;
    TSTreeCursor cursor = ts_tree_cursor_new(callable);
    if (ts_tree_cursor_goto_first_child(&cursor)) {
        do {
            TSNode child = ts_tree_cursor_current_node(&cursor);
            if (ts_node_eq(child, body)) break;
            if (!ts_node_is_extra(child)) end = ts_node_end_byte(child);
        } while (ts_tree_cursor_goto_next_sibling(&cursor));
    }
    ts_tree_cursor_delete(&cursor);
    return end;
}

// Non-whitespace extent, full extent, and the bytes common to every
// declaration that starts or ends on the line.
struct Line { uint32_t first, last, start, end, common_start, common_end; bool unsafe; };

static struct Line *measure_lines(const uint8_t *src, size_t len, size_t count) {
    struct Line *lines = calloc(count, sizeof *lines);
    if (!lines) return NULL;
    size_t pos = 0;
    for (size_t i = 0; i < count; ++i) {
        struct Line *line = lines + i;
        line->start = (uint32_t)pos;
        line->first = line->common_end = UINT32_MAX;
        while (pos < len) {
            uint8_t c = src[pos++];
            if (c == '\n') break;
            if (c == ' ' || c == '\t' || c == '\r') continue;
            if (line->first == UINT32_MAX) line->first = (uint32_t)pos - 1;
            line->last = (uint32_t)pos;
        }
        line->end = (uint32_t)pos;
    }
    return lines;
}

// Everything the grammars call a declaration, plus the nodes that bind or
// expose names without being called one.
static bool is_declaration(TSNode node, const char *type) {
    if (!ts_node_is_named(node)) return false;
    size_t len = strlen(type);
    return (len > 12 && !strcmp(type + len - 12, "_declaration")) ||
           !strcmp(type, "variable_declarator") || !strcmp(type, "function_signature") ||
           !strcmp(type, "method_definition") || !strcmp(type, "internal_module") || !strcmp(type, "module") ||
           !strcmp(type, "import_alias") || !strcmp(type, "import_statement") || !strcmp(type, "export_statement");
}

// Whole templates are opaque, including interpolations. Other multiline tokens
// have no children, or keep their line breaks in a child without any.
static bool is_opaque(TSNode node, const char *type) {
    return !ts_node_child_count(node) || !strcmp(type, "template_string") ||
           !strcmp(type, "template_literal_type");
}

static void narrow(struct Line *line, uint32_t start, uint32_t end) {
    if (start > line->common_start) line->common_start = start;
    if (end < line->common_end) line->common_end = end;
}

// Mark lines that cut a multiline token or are shared by two module statements.
// Include skipped subtrees: even an unindexed neighbor can cross a line.
static void inspect_lines(TSNode root, struct Line *lines) {
    TSTreeCursor cursor = ts_tree_cursor_new(root);
    uint32_t depth = 0, previous = UINT32_MAX;
    for (;;) {
        TSNode node = ts_tree_cursor_current_node(&cursor);
        const char *type = ts_node_type(node);
        uint32_t first = ts_node_start_point(node).row, last = ts_node_end_point(node).row;
        if (depth == 1 && ts_node_is_named(node) && !ts_node_is_extra(node)) {
            if (first == previous) lines[first].unsafe = true;
            previous = last;
        }
        if (is_declaration(node, type)) {
            narrow(lines + first, ts_node_start_byte(node), ts_node_end_byte(node));
            narrow(lines + last, ts_node_start_byte(node), ts_node_end_byte(node));
        }
        if (last > first && is_opaque(node, type)) {
            for (uint32_t row = first; row <= last; ++row) lines[row].unsafe = true;
        } else if (ts_tree_cursor_goto_first_child(&cursor)) {
            ++depth;
            continue;
        }
        while (!ts_tree_cursor_goto_next_sibling(&cursor)) {
            if (!ts_tree_cursor_goto_parent(&cursor)) {
                ts_tree_cursor_delete(&cursor);
                return;
            }
            --depth;
        }
    }
}

// The last two slots enter as the owner's extent, or zeros at module scope.
// They leave as the full line if it holds nothing outside the owner, or zeros.
// At module scope every declaration touching the line must contain the use.
static bool mark_lines(TSNode root, const uint8_t *src, size_t len, uint32_t *out, size_t used, size_t width) {
    struct Line *lines = measure_lines(src, len, (size_t)ts_node_end_point(root).row + 1);
    if (!lines) return false;
    inspect_lines(root, lines);
    for (size_t i = 0; i < used; i += width) {
        const uint32_t *node = out + i;
        uint32_t *range = out + i + width - 2;
        const struct Line *line = lines + node[NODE_LINE] - 1;
        bool safe = !line->unsafe && (range[1]
            ? line->first >= range[0] && line->last <= range[1]
            : node[NODE_NAME_START] >= line->common_start && node[NODE_NAME_END] <= line->common_end);
        range[0] = safe ? line->start : 0;
        range[1] = safe ? line->end : 0;
    }
    free(lines);
    return true;
}

#endif
