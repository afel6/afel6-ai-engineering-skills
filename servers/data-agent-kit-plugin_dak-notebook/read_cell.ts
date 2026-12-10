export const read_cell = {
  name: "read_cell",
  description: "Read the content of a specific cell in a notebook",
  inputSchema: {
    type: "object",
    properties: {
        "cellIndex": {
            "description": "0-based index of the cell",
            "type": "number"
        },
        "notebookPath": {
            "description": "Path to the notebook file",
            "type": "string"
        }
    },
    required: ["notebookPath","cellIndex"],
  },
};
