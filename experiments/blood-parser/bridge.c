#include <tree_sitter/api.h>
#include <string.h>

extern const TSLanguage *tree_sitter_blood(void);
extern const TSLanguage *tree_sitter_go(void);
extern const TSLanguage *tree_sitter_typescript(void);
extern const TSLanguage *tree_sitter_tsx(void);

// Named nodes in preorder. Zero preserves unsupported shapes for the Blood reader.
static uint32_t kind(const char *type) {
    static const char *names[] = {
        "", "source_file", "namespace_item", "identifier", "line_comment",
        "fn_item", "visibility", "parameters", "scalar_type", "block",
        "statement", "primary", "number", "call_expr", "path", "path_segment"
    };
    for (uint32_t i = 1; i < sizeof names / sizeof *names; ++i)
        if (!strcmp(type, names[i])) return i;
    return 0;
}

static bool register_blood(TSParser *parser) {
    const TSLanguage *blood = tree_sitter_blood();
    return blood && ts_language_abi_version(blood) == 15 &&
           ts_parser_set_language(parser, blood);
}

int32_t probe_host_languages(void) {
    TSParser *parser = ts_parser_new();
    if (!parser) return 0;
    const TSLanguage *go = tree_sitter_go();
    const TSLanguage *ts = tree_sitter_typescript();
    const TSLanguage *tsx = tree_sitter_tsx();
    bool ok = go && ts && tsx && ts_parser_set_language(parser, go) &&
              ts_parser_set_language(parser, ts) && ts_parser_set_language(parser, tsx) &&
              register_blood(parser);
    ts_parser_delete(parser);
    return ok;
}

// Four words per record: kind, start, end, depth (including unnamed parents).
int32_t probe_nodes(const uint8_t *src, size_t len, uint32_t *out, size_t cap) {
    if (len > UINT32_MAX) return -1;
    TSParser *parser = ts_parser_new();
    if (!parser) return -1;
    TSTree *tree = NULL;
    int32_t result = -1;
    if (!register_blood(parser)) goto done;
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
        // Keep the anonymous block header as an unsupported shape.
        if (ts_node_is_named(node) || !strcmp(ts_node_type(node), "=>")) {
            if (cap - pos < 4 || pos > INT32_MAX - 4) {
                result = -3;
                break;
            }
            out[pos++] = kind(ts_node_type(node));
            out[pos++] = ts_node_start_byte(node);
            out[pos++] = ts_node_end_byte(node);
            out[pos++] = ts_tree_cursor_current_depth(&cursor);
        }
        if (ts_tree_cursor_goto_first_child(&cursor)) continue;
        while (!ts_tree_cursor_goto_next_sibling(&cursor)) {
            if (!ts_tree_cursor_goto_parent(&cursor)) {
                result = (int32_t)pos;
                goto finished;
            }
        }
    }
finished:
    ts_tree_cursor_delete(&cursor);
done:
    if (tree) ts_tree_delete(tree);
    ts_parser_delete(parser);
    return result;
}
