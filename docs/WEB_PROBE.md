# TypeScript and TSX · second feasibility result

Blood 0.0.19 on macOS arm64. The same executable links Go, TypeScript and TSX parsers. Both web grammars include their external scanners. Only libSystem appeared in the dynamic dependency list. See [pinned sources](../native/README.md).

The [native adapter](../native/web.c) emits bounded syntax records. [Blood](../web.blood) resolves named imports against the explicit input set, collects references for the requested spelling and checks whether the unique target is exported by the referenced file. The CLI rejects multiple matching definitions across all supplied languages. It never follows imports to read additional files.

## Reproduce

Run the [build steps](../README.md) then [web checks](../tests/web.sh). The sample has two different kinds of evidence.

- Querying createProject identifies createDemo in api.ts at line 5 and the aliased call inside ProjectForm at line 4. A callback is attributed to its enclosing top-level function.
- Querying ProjectForm identifies the JSX use in App at line 4. JSX tag use indicates a component reference. It does not establish a direct runtime call.

A separate manual check used the public [shadcn/ui sidebar](https://github.com/shadcn-ui/ui/blob/b37b8de86abf8da35698ac8a0249118959330ed6/apps/v4/registry/new-york-v4/ui/sidebar.tsx) ([MIT](https://github.com/shadcn-ui/ui/blob/b37b8de86abf8da35698ac8a0249118959330ed6/LICENSE.md), input only, SHA-256 2ba1a9b9422f4172373f4cd0587b675d2331a41f4fa68f65dab2b23ca98fd9d2). For useSidebar, manual source inspection confirmed Sidebar at 166, SidebarTrigger at 261, SidebarRail at 283 and SidebarMenuButton at 512. The declaration at 47 was excluded. This is one correctness example.

## Limits

Only top-level named functions and variables initialized with arrows or function expressions are targets. Local bare calls and simple JSX identifiers are candidates. Cross-file matching requires inline named exports and relative named imports. Aliases work. Type-only imports, nonrelative packages and ambiguous extensionless matches are skipped. Default imports, barrel exports, tsconfig paths, full shadowing, class methods and dynamic dispatch are outside scope. Only program-level imports participate. Directory imports are ignored, including trailing slashes. Classes, generators, method bodies and nested function declarations are skipped. A named function expression shadows its own name inside its body. Simple and rest parameters shadow imports. Local variables and destructuring may still cause false matches. Unresolved cases can yield empty output. Results cannot prove a symbol is unused.

The adapter rejects parse errors and more than 8,192 records per file. Use trusted UTF-8 files only. No TypeScript compiler or React runtime is invoked. No persistent index, semantic graph, cross-language contract inference or MCP was tested.
