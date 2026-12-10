export const create_notebook = {
  name: "create_notebook",
  description: "Create a new notebook file in the workspace",
  inputSchema: {
    type: "object",
    properties: {
        "directory": {
            "description": "Absolute path to the directory where the notebook should be created",
            "type": "string"
        },
        "filename": {
            "description": "Name of the notebook file (without extension)",
            "type": "string"
        }
    },
    required: ["directory","filename"],
  },
};
