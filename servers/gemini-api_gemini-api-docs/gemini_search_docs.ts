export const gemini_search_docs = {
  name: "gemini_search_docs",
  description: "Search current upstream Google Gemini API and SDK documentation. For implementation questions, first filter by language and use scope sdk; use scope type-reference only when exact symbol or type details are needed. Prefer SDK root documentation, official examples, and upstream source. SDK results can include generated compatibility evidence: never reproduce a form labelled Previous SDK—do not use, even as an alternative; use only forms labelled Current SDK. When generating an implementation answer, return one current-SDK solution and do not add previous-SDK alternatives. Use scope migration or deprecated only when that material is explicitly requested. Use exact identifiers and method names.",
  inputSchema: {
    type: "object",
    properties: {
        "api": {
            "description": "Generation API: interactions (modern API) or generate-content (classic API).",
            "enum": [
                "generate-content",
                "interactions"
            ],
            "type": "string"
        },
        "cursor": {
            "description": "Opaque pagination token returned from a previous search. Omit for the first page.",
            "type": "string"
        },
        "language": {
            "description": "Filter results by language.",
            "enum": [
                "dotnet",
                "go",
                "java",
                "javascript",
                "python"
            ],
            "type": "string"
        },
        "limit": {
            "default": 10,
            "description": "Maximum number of results to return. Default is 10.",
            "maximum": 50,
            "minimum": 1,
            "type": "integer"
        },
        "query": {
            "description": "The search query — use method names, class names, error types, or describe what you want to do (e.g., 'links.create', 'RateLimitError', 'how to paginate').",
            "type": "string"
        },
        "scope": {
            "description": "Filter results by scope.",
            "enum": [
                "api-reference",
                "deprecated",
                "guide",
                "migration",
                "sdk",
                "type-reference"
            ],
            "type": "string"
        },
        "source": {
            "description": "Filter results by source.",
            "enum": [
                "dotnet-sdk",
                "gemini-api-guides",
                "gemini-api-reference",
                "gemini-api-schema",
                "go-sdk",
                "java-sdk",
                "javascript-sdk",
                "python-sdk"
            ],
            "type": "string"
        }
    },
    required: ["query"],
  },
};
