export const replace_cell = {
  name: "replace_cell",
  description: "Replace the content of a specific cell in a notebook",
  inputSchema: {
    type: "object",
    properties: {
        "cellIndex": {
            "description": "0-based index of the cell to replace",
            "type": "number"
        },
        "content": {
            "description": "New content of the cell",
            "type": "string"
        },
        "notebookPath": {
            "description": "Path to the notebook file",
            "type": "string"
        }
    },
    required: ["notebookPath","cellIndex","content"],
  },
};
