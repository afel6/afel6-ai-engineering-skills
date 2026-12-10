export const list_flows = {
  name: "list_flows",
  description: "Use this to discover available Genkit flows or inspect the input schema of Genkit flows to know how to successfully call them.",
  inputSchema: {
    type: "object",
    properties: {
        "projectRoot": {
            "description": "The path to the current project root (a.k.a workspace directory or project directory)",
            "type": "string"
        }
    },
    required: ["projectRoot"],
  },
};
