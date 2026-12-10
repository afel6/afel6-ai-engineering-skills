export const insert_cell = {
  name: "insert_cell",
  description: "Insert a new cell into a notebook",
  inputSchema: {
    type: "object",
    properties: {
        "cellIndex": {
            "description": "Index at which to insert the cell (omitted to append)",
            "type": "number"
        },
        "cellType": {
            "description": "Type of cell",
            "enum": [
                "code",
                "markdown"
            ],
            "type": "string"
        },
        "content": {
            "description": "Content of the cell",
            "type": "string"
        },
        "notebookPath": {
            "description": "Path to the notebook file",
            "type": "string"
        }
    },
    required: ["notebookPath","cellType","content"],
  },
};
