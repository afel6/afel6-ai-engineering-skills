export const get_notebook_info = {
  name: "get_notebook_info",
  description: "Get summary information about a notebook",
  inputSchema: {
    type: "object",
    properties: {
        "notebookPath": {
            "description": "Path to the notebook file",
            "type": "string"
        }
    },
    required: ["notebookPath"],
  },
};
