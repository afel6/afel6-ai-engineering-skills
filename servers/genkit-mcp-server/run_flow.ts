export const run_flow = {
  name: "run_flow",
  description: "Runs the flow with the provided input",
  inputSchema: {
    type: "object",
    properties: {
        "flowName": {
            "description": "name of the flow",
            "type": "string"
        },
        "input": {
            "description": "Flow input as JSON object encoded as string (it will be passed through `JSON.parse`). Must conform to the schema.",
            "type": "string"
        },
        "projectRoot": {
            "description": "The path to the current project root (a.k.a workspace directory or project directory)",
            "type": "string"
        }
    },
    required: ["projectRoot","flowName"],
  },
};
