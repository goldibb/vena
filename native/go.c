#include <tree_sitter/api.h>
#include <string.h>

extern const TSLanguage *tree_sitter_go(void);

// Flat records: kind, spelling start/end, one-based row, enclosing node end.
// All offsets refer to the caller's UTF-8 bytes. No native handle escapes.
int32_t vena_go_nodes(const uint8_t *src, size_t len, uint32_t *out, size_t cap) {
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
    for (;;) {
        TSNode node = ts_tree_cursor_current_node(&cursor);
        const char *type = ts_node_type(node);
        TSNode name = {0};
        uint32_t kind = 0;
        if (!strcmp(type, "package_clause")) {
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
            if (cap - pos < 5 || pos > INT32_MAX - 5) {
                result = -3;
                break;
            }
            out[pos++] = kind;
            out[pos++] = ts_node_start_byte(name);
            out[pos++] = ts_node_end_byte(name);
            out[pos++] = ts_node_start_point(name).row + 1;
            out[pos++] = ts_node_end_byte(node);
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
