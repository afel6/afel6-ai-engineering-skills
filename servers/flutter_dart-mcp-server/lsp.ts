export const lsp = {
  name: "lsp",
  description: "Interacts with the Dart Language Server Protocol (LSP) to provide code intelligence features like hover, signature help, and symbol resolution.\nCommands:\n- hover: Get hover information (docs, types) at a position. Requires: uri, line, column.\n- signatureHelp: Get signature help at a position. Requires: uri, line, column.\n- resolveWorkspaceSymbol: Fuzzy search for symbols by name. Requires: query.",
  inputSchema: {
    type: "object",
    properties: {
        "column": {
            "description": "The zero-based column number. Required for \"hover\" and \"signatureHelp\".",
            "type": "integer"
        },
        "command": {
            "description": "The LSP command to execute.",
            "enum": [
                "hover",
                "signatureHelp",
                "resolveWorkspaceSymbol"
            ],
            "type": "string"
        },
        "line": {
            "description": "The zero-based line number. Required for \"hover\" and \"signatureHelp\".",
            "type": "integer"
        },
        "query": {
            "description": "The search query. Required for \"resolveWorkspaceSymbol\".",
            "type": "string"
        },
        "uri": {
            "description": "The URI of the file. Required for \"hover\" and \"signatureHelp\".",
            "type": "string"
        }
    },
    required: ["command"],
  },
};
