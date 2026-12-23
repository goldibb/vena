#include <stdlib.h>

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

// Include skipped subtrees: even an unindexed neighbor can cross a line.
// Treat whole templates as opaque, including interpolations.
static bool mark_lines(TSNode root, const uint8_t *src, size_t len, uint32_t *out, size_t used, size_t width) {
    size_t lines = (size_t)ts_node_end_point(root).row + 1;
    unsigned char *unsafe = calloc(lines, 1);
    if (!unsafe) return false;
    // A module line shared by two statements cannot prove isolation.
    TSTreeCursor top = ts_tree_cursor_new(root);
    if (ts_tree_cursor_goto_first_child(&top)) {
        uint32_t previous = UINT32_MAX;
        do {
            TSNode child = ts_tree_cursor_current_node(&top);
            if (ts_node_is_extra(child) || !ts_node_is_named(child)) continue;
            uint32_t first = ts_node_start_point(child).row;
            if (first == previous) unsafe[first] = 1;
            previous = ts_node_end_point(child).row;
        } while (ts_tree_cursor_goto_next_sibling(&top));
    }
    ts_tree_cursor_delete(&top);
    TSTreeCursor cursor = ts_tree_cursor_new(root);
    for (;;) {
        TSNode node = ts_tree_cursor_current_node(&cursor);
        uint32_t first = ts_node_start_point(node).row, last = ts_node_end_point(node).row;
        if (last > first) {
            const char *type = ts_node_type(node);
            if (!ts_node_child_count(node) || !strcmp(type, "template_string") ||
                !strcmp(type, "raw_string_literal") || !strcmp(type, "string") ||
                !strcmp(type, "comment") || !strcmp(type, "jsx_text"))
                memset(unsafe + first, 1, (size_t)last - first + 1);
            else if (ts_tree_cursor_goto_first_child(&cursor)) continue;
        }
        while (!ts_tree_cursor_goto_next_sibling(&cursor)) {
            if (!ts_tree_cursor_goto_parent(&cursor)) goto done;
        }
    }
done:
    ts_tree_cursor_delete(&cursor);
    // Last two slots enter as owner bounds and leave as a safe full line.
    // Precompute non-whitespace extents once even for many calls on one line.
    struct Line { uint32_t start, first, last, end; };
    struct Line *bounds = calloc(lines, sizeof *bounds);
    if (!bounds) { free(unsafe); return false; }
    size_t pos = 0;
    for (size_t i = 0; i < lines; ++i) {
        struct Line *line = bounds + i;
        line->start = (uint32_t)pos;
        line->first = UINT32_MAX;
        while (pos < len) {
            uint8_t c = src[pos++];
            if (c == '\n') break;
            if (c == ' ' || c == '\t' || c == '\r') continue;
            if (line->first == UINT32_MAX) line->first = (uint32_t)pos - 1;
            line->last = (uint32_t)pos;
        }
        line->end = (uint32_t)pos;
    }
    for (size_t i = 0; i < used; i += width) {
        size_t row = out[i + 3] - 1;
        uint32_t *range = out + i + width - 2;
        struct Line line = bounds[row];
        bool ok = !unsafe[row] && (!range[1] ||
                  (line.first >= range[0] && line.last <= range[1]));
        range[0] = ok ? line.start : 0;
        range[1] = ok ? line.end : 0;
    }
    free(bounds);
    free(unsafe);
    return true;
}
