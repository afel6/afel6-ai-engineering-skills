export const restart_runtime = {
  name: "restart_runtime",
  description: "Use this to restart an existing runtime that was started using the `start_runtime` tool",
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
