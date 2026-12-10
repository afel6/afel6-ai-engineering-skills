export const roots = {
  name: "roots",
  description: "Manage project roots.",
  inputSchema: {
    type: "object",
    properties: {
        "command": {
            "description": "The command to execute.",
            "enum": [
                "add",
                "remove"
            ],
            "type": "string"
        },
        "uris": {
            "description": "The URIs to add or remove as roots.",
            "items": {
                "type": "string"
            },
            "type": "array"
        }
    },
    required: ["command","uris"],
  },
};
