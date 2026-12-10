export const delete_cell = {
  name: "delete_cell",
  description: "Delete a specific cell from a notebook",
  inputSchema: {
    type: "object",
    properties: {
        "cellIndex": {
            "description": "0-based index of the cell to delete",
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
