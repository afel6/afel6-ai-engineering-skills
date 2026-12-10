export const get_trace = {
  name: "get_trace",
  description: "Returns the trace details",
  inputSchema: {
    type: "object",
    properties: {
        "projectRoot": {
            "description": "The path to the current project root (a.k.a workspace directory or project directory)",
            "type": "string"
        },
        "traceId": {
            "description": "trace id (typically returned after running a flow or other actions)",
            "type": "string"
        }
    },
    required: ["projectRoot","traceId"],
  },
};
