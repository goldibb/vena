#include "graph_ranges.h"

// In graph mode owner extents fill the line slots until mark_lines replaces them.
enum { GO_END = NODE_LINE + 1, GO_START, GO_BODY_START, GO_BODY_END, GO_FLAGS,
       GO_SIGNATURE_END, GO_EXPOSURE, GO_LINE_START, GO_LINE_END, GO_WIDTH };

// Tree-sitter identifiers arrive in a UTF-8 checked Blood string.
static bool exported(const uint8_t *p, size_t len) {
    static const uint32_t ranges[][2] = {
#include "uppercase.inc"
    };
    if (!len) return false;
    uint32_t c = p[0];
    if (c < 128) return c >= 'A' && c <= 'Z';
    size_t n = c < 224 ? 2 : c < 240 ? 3 : 4;
    if (n > len) return false;
    c &= 127u >> n;
    for (size_t i = 1; i < n; ++i) c = (c << 6) | (p[i] & 63);
    size_t lo = 0, hi = sizeof ranges / sizeof ranges[0];
    while (lo < hi) {
        size_t mid = lo + (hi - lo) / 2;
        if (c < ranges[mid][0]) hi = mid;
        else if (c > ranges[mid][1]) lo = mid + 1;
        else return true;
    }
    return false;
}

extern const TSLanguage *tree_sitter_go(void);

static bool directive(const uint8_t *p, const uint8_t *end, const char *word) {
    size_t n = strlen(word);
    return (size_t)(end - p) >= n && !memcmp(p, word, n) &&
           (p + n == end || p[n] == ' ' || p[n] == '\t' || p[n] == '\r');
}

enum { GO_DOT_IMPORT = 1, GO_CONDITIONAL = 2 };

// A declaration anywhere in the function can make lexical lookup uncertain.
// Mark the owner even if the use appears first.
// All offsets refer to the caller's UTF-8 bytes. No native handle escapes.
int32_t vena_go_nodes(uint32_t graph_limit, const uint8_t *src, size_t len, uint32_t *out, size_t cap) {
    if (len > UINT32_MAX) return -1;
    TSParser *parser = ts_parser_new();
    TSTree *tree = NULL;
    int32_t result = -1;
    if (!parser || !ts_parser_set_language(parser, tree_sitter_go())) goto done;
    tree = ts_parser_parse_string(parser, NULL, (const char *)src, (uint32_t)len);
    if (!tree) goto done;
    TSNode root = ts_tree_root_node(tree);
    if (ts_node_has_error(root)) {
        result = -2;
        goto done;
    }
    TSTreeCursor cursor = ts_tree_cursor_new(root);
    size_t pos = 0;
    if (graph_limit > cap / GO_WIDTH) goto finish;
    size_t probe_left = cap / GO_WIDTH - graph_limit;
    size_t graph_left = graph_limit;
    uint32_t *owner = NULL;
    bool build_constraint = false;
    for (;;) {
        TSNode node = ts_tree_cursor_current_node(&cursor);
        const char *type = ts_node_type(node);
        if (owner && ts_node_start_byte(node) >= owner[GO_END]) owner = NULL;
        if (owner && (!strcmp(type, "short_var_declaration") ||
                      !strcmp(type, "var_spec") || !strcmp(type, "const_spec") ||
                      !strcmp(type, "type_spec") || !strcmp(type, "type_alias") ||
                      !strcmp(type, "range_clause") || !strcmp(type, "receive_statement") ||
                      !strcmp(type, "type_switch_statement") || !strcmp(type, "type_parameter_list")))
            owner[GO_FLAGS] = 1;
        TSNode name = {0};
        uint32_t kind = 0;
        if (!pos && !strcmp(type, "comment")) {
            const uint8_t *p = src + ts_node_start_byte(node);
            const uint8_t *end = src + ts_node_end_byte(node);
            if (end - p >= 2 && !memcmp(p, "//", 2)) {
                p += 2;
                if (directive(p, end, "go:build")) build_constraint = true;
                while (p < end && (*p == ' ' || *p == '\t')) ++p;
                if (directive(p, end, "+build")) build_constraint = true;
            }
        }
        if (graph_limit && pos && !strcmp(type, "import_spec")) {
            // An unprofiled cgo import conditions declarations as well as uses.
            TSNode path = ts_node_child_by_field_name(node, "path", 4);
            name = ts_node_child_by_field_name(node, "name", 4);
            if (ts_node_is_null(name)) {
                name = path;
                kind = 6;
            } else if (!strcmp(ts_node_type(name), "dot")) {
                out[GO_FLAGS] |= GO_DOT_IMPORT;
            } else {
                kind = 5;
            }
            if (!ts_node_is_null(path)) {
                const uint8_t *lit = src + ts_node_start_byte(path);
                size_t n = ts_node_end_byte(path) - ts_node_start_byte(path);
                if ((n == 3 && lit[1] == 'C') || memchr(lit, 92, n)) out[GO_FLAGS] |= GO_CONDITIONAL;
            }
        } else if (!strcmp(type, "package_clause")) {
            uint32_t child_count = ts_node_named_child_count(node);
            for (uint32_t i = 0; i < child_count; i++) {
                TSNode child = ts_node_named_child(node, i);
                if (!strcmp(ts_node_type(child), "package_identifier")) {
                    kind = 1;
                    name = child;
                    break;
                }
            }
        } else if (!strcmp(type, "function_declaration")) {
            kind = 2;
            name = ts_node_child_by_field_name(node, "name", 4);
        } else if (!strcmp(type, "identifier")) {
            TSNode decl = ts_node_parent(node);
            if (!strcmp(ts_node_type(decl), "parameter_declaration") ||
                !strcmp(ts_node_type(decl), "variadic_parameter_declaration")) {
                TSNode list = ts_node_parent(decl);
                TSNode owner = ts_node_parent(list);
                if (!ts_node_is_null(owner) && !strcmp(ts_node_type(owner), "function_declaration")) {
                    kind = 4;
                    name = node;
                }
            }
        } else if (!strcmp(type, "call_expression")) {
            name = ts_node_child_by_field_name(node, "function", 8);
            if (!ts_node_is_null(name) && !strcmp(ts_node_type(name), "identifier")) kind = 3;
        }
        if (kind && !ts_node_is_null(name)) {
            size_t *left = kind >= 5 ? &graph_left : &probe_left;
            if (!*left || cap - pos < GO_WIDTH || pos > INT32_MAX - GO_WIDTH) {
                result = -3;
                break;
            }
            --*left;
            TSNode body = ts_node_child_by_field_name(node, "body", 4);
            uint32_t start = ts_node_start_byte(name), end = ts_node_end_byte(name);
            uint32_t *r = out + pos;
            if (kind == 2) owner = r;
            r[NODE_KIND] = kind;
            r[NODE_NAME_START] = start;
            r[NODE_NAME_END] = end;
            r[NODE_LINE] = ts_node_start_point(name).row + 1;
            r[GO_END] = ts_node_end_byte(node);
            r[GO_START] = ts_node_start_byte(node);
            r[GO_BODY_START] = ts_node_is_null(body) ? 0 : ts_node_start_byte(body);
            r[GO_BODY_END] = ts_node_is_null(body) ? 0 : ts_node_end_byte(body);
            r[GO_FLAGS] = kind == 1 && build_constraint ? GO_CONDITIONAL : 0;
            r[GO_SIGNATURE_END] = kind == 2 ? header_end(node, body) : 0;
            r[GO_EXPOSURE] = kind == 2 && exported(src + start, end - start) ? EXPOSURE_EXPORT : EXPOSURE_LOCAL;
            r[GO_LINE_START] = graph_limit && owner ? owner[GO_START] : 0;
            r[GO_LINE_END] = graph_limit && owner ? owner[GO_END] : 0;
            pos += GO_WIDTH;
        }
        if (!strcmp(type, "func_literal") || !strcmp(type, "method_declaration")) {
            // Skip nested owners outside this probe's scope.
        } else if (ts_tree_cursor_goto_first_child(&cursor)) continue;
        while (!ts_tree_cursor_goto_next_sibling(&cursor)) {
            if (!ts_tree_cursor_goto_parent(&cursor)) {
                result = (!graph_limit || mark_lines(root, src, len, out, pos, GO_WIDTH)) ? (int32_t)pos : -1;
                goto finish;
            }
        }
    }
finish:
    ts_tree_cursor_delete(&cursor);
done:
    ts_tree_delete(tree);
    if (parser) ts_parser_delete(parser);
    return result;
}
