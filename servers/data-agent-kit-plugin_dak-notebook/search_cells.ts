export const search_cells = {
  name: "search_cells",
  description: "Search for text within cells of a notebook",
  inputSchema: {
    type: "object",
    properties: {
        "caseSensitive": {
            "description": "Whether search is case sensitive (optional)",
            "type": "boolean"
        },
        "notebookPath": {
            "description": "Path to the notebook file",
            "type": "string"
        },
        "query": {
            "description": "Text to search for",
            "type": "string"
        }
    },
    required: ["notebookPath","query"],
  },
};
