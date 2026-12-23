#include <tree_sitter/api.h>
#include <string.h>

extern const TSLanguage *tree_sitter_go(void);

static bool directive(const uint8_t *p, const uint8_t *end, const char *word) {
    size_t n = strlen(word);
    return (size_t)(end - p) >= n && !memcmp(p, word, n) &&
           (p + n == end || p[n] == ' ' || p[n] == '\t' || p[n] == '\r');
}

enum { GO_DOT_IMPORT = 1, GO_CONDITIONAL = 2 };

// Graph extension after the five probe fields: node start, body range, scope flags.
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
    if (graph_limit > cap / 9) goto finish;
    size_t probe_left = cap / 9 - graph_limit;
    size_t graph_left = graph_limit;
    uint32_t *owner = NULL;
    bool build_constraint = false;
    for (;;) {
        TSNode node = ts_tree_cursor_current_node(&cursor);
        const char *type = ts_node_type(node);
        if (owner && ts_node_start_byte(node) >= owner[4]) owner = NULL;
        if (owner && (!strcmp(type, "short_var_declaration") ||
                      !strcmp(type, "var_spec") || !strcmp(type, "const_spec") ||
                      !strcmp(type, "type_spec") || !strcmp(type, "type_alias") ||
                      !strcmp(type, "range_clause") || !strcmp(type, "receive_statement") ||
                      !strcmp(type, "type_switch_statement") || !strcmp(type, "type_parameter_list")))
            owner[8] = 1;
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
                out[8] |= GO_DOT_IMPORT;
            } else {
                kind = 5;
            }
            if (!ts_node_is_null(path)) {
                const uint8_t *lit = src + ts_node_start_byte(path);
                size_t n = ts_node_end_byte(path) - ts_node_start_byte(path);
                if ((n == 3 && lit[1] == 'C') || memchr(lit, 92, n)) out[8] |= GO_CONDITIONAL;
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
            if (!*left || cap - pos < 9 || pos > INT32_MAX - 9) {
                result = -3;
                break;
            }
            --*left;
            TSNode body = ts_node_child_by_field_name(node, "body", 4);
            if (kind == 2) owner = out + pos;
            out[pos++] = kind;
            out[pos++] = ts_node_start_byte(name);
            out[pos++] = ts_node_end_byte(name);
            out[pos++] = ts_node_start_point(name).row + 1;
            out[pos++] = ts_node_end_byte(node);
            out[pos++] = ts_node_start_byte(node);
            out[pos++] = ts_node_is_null(body) ? 0 : ts_node_start_byte(body);
            out[pos++] = ts_node_is_null(body) ? 0 : ts_node_end_byte(body);
            out[pos++] = kind == 1 && build_constraint ? GO_CONDITIONAL : 0;
        }
        if (!strcmp(type, "func_literal") || !strcmp(type, "method_declaration")) {
            // Skip nested owners outside this probe's scope.
        } else if (ts_tree_cursor_goto_first_child(&cursor)) continue;
        while (!ts_tree_cursor_goto_next_sibling(&cursor)) {
            if (!ts_tree_cursor_goto_parent(&cursor)) {
                result = (int32_t)pos;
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
