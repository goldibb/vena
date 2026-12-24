#include "graph_ranges.h"

extern const TSLanguage *tree_sitter_typescript(void);
extern const TSLanguage *tree_sitter_tsx(void);

static bool is(TSNode n, const char *type) {
    return !ts_node_is_null(n) && !strcmp(ts_node_type(n), type);
}

static TSNode field(TSNode n, const char *key) {
    return ts_node_child_by_field_name(n, key, (uint32_t)strlen(key));
}

// Indexed child access restarts at the first child, so scan with a cursor.
static TSNode child_of_type(TSNode n, const char *key) {
    TSNode found = {0};
    TSTreeCursor cursor = ts_tree_cursor_new(n);
    if (ts_tree_cursor_goto_first_child(&cursor)) {
        do {
            TSNode child = ts_tree_cursor_current_node(&cursor);
            if (is(child, key)) found = child;
        } while (ts_node_is_null(found) && ts_tree_cursor_goto_next_sibling(&cursor));
    }
    ts_tree_cursor_delete(&cursor);
    return found;
}

static bool token(TSNode n, const char *key) {
    return !ts_node_is_null(child_of_type(n, key));
}

// SCOPE_END and ALIAS_START share a slot, since only imports have an alias.
// BODY is a variable's whole initializer or a function's body. IMPLEMENTATION
// is where the executable part of it starts. In graph mode owner extents fill
// the line slots until mark_lines replaces them.
enum { WEB_SCOPE_END = NODE_LINE + 1, WEB_ALIAS_START = WEB_SCOPE_END, WEB_ALIAS_END, WEB_SPEC_START, WEB_SPEC_END,
       WEB_SCOPE_START, WEB_BODY_START, WEB_BODY_END, WEB_FLAGS,
       WEB_SIGNATURE_END, WEB_IMPLEMENTATION, WEB_EXPOSURE, WEB_LINE_START, WEB_LINE_END, WEB_WIDTH };
enum { WEB_UNCERTAIN = 1, WEB_CALLBACK = 2 };

static bool skipped_binding(TSNode n) {
    return is(n, "class_declaration") || is(n, "abstract_class_declaration") ||
           is(n, "generator_function_declaration");
}

static bool runtime_function(TSNode n) {
    return is(n, "function_declaration") || is(n, "arrow_function") ||
           is(n, "function_expression");
}

// A skipped declaration can still shadow a value in the enclosing function.
static bool uncertain_scope(TSNode n, bool recorded, const uint8_t *src) {
    // Computed method keys run in the enclosing scope even when we skip
    // the method body. Their expressions can contain direct eval.
    if (is(n, "method_definition")) return is(field(n, "name"), "computed_property_name");
    // Direct eval can introduce bindings into a non-strict function.
    // Check identifiers so parentheses around eval cannot hide it.
    if (is(n, "identifier")) {
        const uint8_t *name = src + ts_node_start_byte(n);
        size_t length = ts_node_end_byte(n) - ts_node_start_byte(n);
        return (length == 4 && !memcmp(name, "eval", 4)) || memchr(name, '\\', length);
    }
    if (is(n, "required_parameter") || is(n, "optional_parameter"))
        return !recorded && runtime_function(ts_node_parent(ts_node_parent(n)));
    return is(n, "with_statement") || skipped_binding(n) || is(n, "variable_declarator") || is(n, "catch_clause") ||
           is(n, "function_declaration") || is(n, "function_signature") ||
           is(n, "enum_declaration") || is(n, "for_in_statement") ||
           is(n, "internal_module") || is(n, "module") || is(n, "import_alias") ||
           is(n, "import_statement") || is(n, "ambient_declaration");
}

// Classes, generators and nested declarations are outside the supported subset:
// their bodies resolve names through untracked parameters and local
// declarations, so calls recorded there would be false callers. Arrow
// functions, including JSX callbacks, stay supported.
static bool skip_subtree(TSNode n) {
    if (is(n, "method_definition") || is(n, "class") || is(n, "generator_function") ||
        skipped_binding(n)) return true;
    if (is(n, "function_declaration")) {
        TSNode parent = ts_node_parent(n);
        return !is(parent, "program") && !is(parent, "export_statement");
    }
    return false;
}

static bool declares(uint32_t tag) {
    return tag == 1 || tag == 2 || tag == 8 || tag == 9;
}

// An export list, a default expression, an export assignment, a global
// namespace name or an exported alias can expose any local binding, also from
// inside a namespace. An empty list only marks the file as a module.
static bool exports_indirectly(TSNode n) {
    if (!is(n, "export_statement") || !ts_node_is_null(field(n, "source"))) return false;
    TSNode declaration = field(n, "declaration");
    if (!ts_node_is_null(declaration)) return is(declaration, "import_alias");
    TSNode list = child_of_type(n, "export_clause");
    return ts_node_is_null(list) || ts_node_named_child_count(list) != 0;
}

// Emit only top-level callable bindings, named imports and bare uses.
// Tag 7 is a type-only import, 8/9 are local/exported prototypes.
static bool record(TSNode n, bool graph, uint32_t *out, size_t cap, size_t *used) {
    TSNode name = {0}, alias = {0}, source = {0};
    uint32_t tag, exposure = EXPOSURE_LOCAL;
    TSNode scope = n;
    if (is(n, "import_specifier")) {
        TSNode stmt = ts_node_parent(ts_node_parent(ts_node_parent(n)));
        if (!is(stmt, "import_statement") || !is(ts_node_parent(stmt), "program")) return true;
        name = field(n, "name");
        alias = field(n, "alias");
        source = field(stmt, "source");
        if (!is(source, "string")) return true;
        tag = token(stmt, "type") || token(n, "type") ? 7 : 3;
    } else if (is(n, "function_declaration") || is(n, "function_signature") || is(n, "variable_declarator")) {
        TSNode parent = ts_node_parent(n);
        if (is(n, "variable_declarator")) {
            TSNode value = field(n, "value");
            if (!is(value, "arrow_function") && !is(value, "function_expression")) return true;
            parent = ts_node_parent(parent);
        }
        if (is(parent, "ambient_declaration")) parent = ts_node_parent(parent);
        bool exported = is(parent, "export_statement");
        if (!is(exported ? ts_node_parent(parent) : parent, "program")) return true;
        name = field(n, "name");
        tag = exported && !token(parent, "default") ? 2 : 1;
        if (exported) exposure = tag == 2 ? EXPOSURE_EXPORT : EXPOSURE_DEFAULT;
        if (is(n, "function_signature")) tag += 7;
    } else if (is(n, "required_parameter") || is(n, "optional_parameter")) {
        scope = ts_node_parent(ts_node_parent(n));
        if (!runtime_function(scope)) return true;
        TSNode pattern = field(n, "pattern");
        name = pattern;
        if (is(pattern, "rest_pattern")) {
            name = (TSNode){0};
            for (uint32_t i = 0; i < ts_node_child_count(pattern); ++i) {
                TSNode child = ts_node_child(pattern, i);
                if (is(child, "identifier")) { name = child; break; }
            }
        }
        tag = 6;
    } else if (is(n, "function_expression")) {
        // A named expression binds its own name only inside the expression.
        name = field(n, "name");
        tag = 6;
    } else if (is(n, "arrow_function")) {
        name = field(n, "parameter");
        tag = 6;
    } else if (is(n, "call_expression")) {
        name = field(n, "function");
        tag = 4;
    } else if (is(n, "jsx_self_closing_element") || is(n, "jsx_opening_element")) {
        name = field(n, "name");
        tag = 5;
    } else return true;
    if (!graph && tag >= 7) return true;
    if (!is(name, "identifier")) return true;
    if (cap - *used < WEB_WIDTH) return false;
    uint32_t *r = out + *used;
    r[NODE_KIND] = tag;
    r[NODE_NAME_START] = ts_node_start_byte(name);
    r[NODE_NAME_END] = ts_node_end_byte(name);
    r[NODE_LINE] = ts_node_start_point(ts_node_is_null(alias) ? name : alias).row + 1;
    r[WEB_SCOPE_END] = ts_node_is_null(alias) ? ts_node_end_byte(scope) : ts_node_start_byte(alias);
    r[WEB_ALIAS_END] = ts_node_is_null(alias) ? 0 : ts_node_end_byte(alias);
    r[WEB_SPEC_START] = ts_node_is_null(source) ? 0 : ts_node_start_byte(source) + 1;
    r[WEB_SPEC_END] = ts_node_is_null(source) ? 0 : ts_node_end_byte(source) - 1;
    TSNode body = is(n, "variable_declarator") ? field(n, "value") : field(n, "body");
    r[WEB_SCOPE_START] = ts_node_start_byte(scope);
    r[WEB_BODY_START] = ts_node_is_null(body) ? 0 : ts_node_start_byte(body);
    r[WEB_BODY_END] = ts_node_is_null(body) ? 0 : ts_node_end_byte(body);
    r[WEB_FLAGS] = 0;
    r[WEB_SIGNATURE_END] = r[WEB_IMPLEMENTATION] = 0;
    if (declares(tag)) {
        TSNode callable = is(n, "variable_declarator") ? body : n;
        TSNode executable = field(callable, "body");
        r[WEB_SIGNATURE_END] = header_end(callable, executable);
        if (!ts_node_is_null(executable)) r[WEB_IMPLEMENTATION] = ts_node_start_byte(executable);
    }
    r[WEB_EXPOSURE] = exposure;
    r[WEB_LINE_START] = r[WEB_LINE_END] = 0;
    *used += WEB_WIDTH;
    return true;
}

int32_t vena_web_nodes(uint32_t tsx, uint32_t graph_limit, const uint8_t *src, size_t len, uint32_t *out, size_t cap) {
    if (len > UINT32_MAX || cap > INT32_MAX) return -1;
    TSParser *parser = ts_parser_new();
    TSTree *tree = NULL;
    int32_t result = -1;
    if (!parser || !ts_parser_set_language(parser, tsx ? tree_sitter_tsx() : tree_sitter_typescript())) goto done;
    tree = ts_parser_parse_string(parser, NULL, (const char *)src, (uint32_t)len);
    if (!tree) goto done;
    TSNode root = ts_tree_root_node(tree);
    if (ts_node_has_error(root)) {
        result = -2;
        goto done;
    }
    TSTreeCursor cursor = ts_tree_cursor_new(root);
    size_t used = 0;
    if (graph_limit > cap / WEB_WIDTH) goto finish;
    size_t probe_left = cap / WEB_WIDTH - graph_limit;
    size_t graph_left = graph_limit;
    uint32_t *owner = NULL;
    uint32_t callback_end = 0;
    bool indirect = false;
    for (;;) {
        TSNode current = ts_tree_cursor_current_node(&cursor);
        indirect = indirect || exports_indirectly(current);
        uint32_t start = ts_node_start_byte(current);
        if (owner && start >= owner[WEB_SCOPE_END]) owner = NULL;
        size_t before = used;
        if (!record(current, graph_limit != 0, out, cap, &used)) {
            result = -3;
            break;
        }
        if (before != used) {
            if (owner && graph_limit) {
                out[before + WEB_LINE_START] = owner[WEB_SCOPE_START];
                out[before + WEB_LINE_END] = owner[WEB_SCOPE_END];
            }
            size_t *left = out[before] >= 7 ? &graph_left : &probe_left;
            if (!*left) { result = -3; break; }
            --*left;
        }
        if (before != used && out[before] <= 2) {
            owner = out + before;
        } else if (owner) {
            if (uncertain_scope(current, before != used, src)) owner[WEB_FLAGS] = WEB_UNCERTAIN;
            if ((is(current, "arrow_function") || is(current, "function_expression")) &&
                start != owner[WEB_BODY_START] && start >= callback_end)
                callback_end = ts_node_end_byte(current);
            if (before != used && start < callback_end) out[before + WEB_FLAGS] = WEB_CALLBACK;
        }
        if (!skip_subtree(current) && ts_tree_cursor_goto_first_child(&cursor)) continue;
        while (!ts_tree_cursor_goto_next_sibling(&cursor)) {
            if (!ts_tree_cursor_goto_parent(&cursor)) {
                for (size_t i = 0; indirect && i < used; i += WEB_WIDTH)
                    if (declares(out[i]) && out[i + WEB_EXPOSURE] == EXPOSURE_LOCAL)
                        out[i + WEB_EXPOSURE] = EXPOSURE_UNKNOWN;
                result = (!graph_limit || mark_lines(root, src, len, out, used, WEB_WIDTH)) ? (int32_t)used : -1;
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
