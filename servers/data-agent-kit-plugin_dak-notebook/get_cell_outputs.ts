export const get_cell_outputs = {
  name: "get_cell_outputs",
  description: "Read outputs from a code cell by index",
  inputSchema: {
    type: "object",
    properties: {
        "cellIndex": {
            "description": "0-based index of the cell to inspect",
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
