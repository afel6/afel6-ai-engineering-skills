export const start_runtime = {
  name: "start_runtime",
  description: "Use this to start a Genkit runtime process (This is typically the entry point to the users app). Once started, the runtime will be picked up by the `genkit start` command to power the Dev UI features like model and flow playgrounds. The inputSchema for this tool matches the function prototype for `NodeJS.child_process.spawn`.\n        \n      Examples: \n        {command: \"go\", args: [\"run\", \"main.go\"]}\n        {command: \"npm\", args: [\"run\", \"dev\"]}\n        {command: \"npm\", args: [\"run\", \"dev\"], projectRoot: \"path/to/project\"}",
  inputSchema: {
    type: "object",
    properties: {
        "args": {
            "description": "The array of string args for the command to run. Eg: `[\"run\", \"dev\"]`.",
            "items": {
                "type": "string"
            },
            "type": "array"
        },
        "command": {
            "description": "The command to run",
            "type": "string"
        },
        "projectRoot": {
            "description": "The path to the current project root (a.k.a workspace directory or project directory)",
            "type": "string"
        }
    },
    required: ["projectRoot","command","args"],
  },
};
