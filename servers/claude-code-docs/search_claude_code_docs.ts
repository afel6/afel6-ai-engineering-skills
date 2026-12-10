export const search_claude_code_docs = {
  name: "search_claude_code_docs",
  description: "Search across the Claude Code Docs knowledge base to find relevant information, code examples, API references, and guides. Use this tool when you need to answer questions about Claude Code Docs, find specific documentation, understand how features work, or locate implementation details. The search returns contextual content with titles and direct links to the documentation pages. If you need the full content of a specific page, use the query_docs_filesystem tool to `head` or `cat` the page path (append `.mdx` to the path returned from search — e.g. a result at `/some/page` is read with `head -200 /some/page.mdx`).",
  inputSchema: {
    type: "object",
    properties: {
        "query": {
            "type": "string",
            "description": "Search query"
        },
        "language": {
            "type": "string",
            "description": "Filter to specific language code (e.g., 'zh', 'es'). Defaults to 'en'"
        }
    },
    required: ["query"],
  },
};
