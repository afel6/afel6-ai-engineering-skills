export const hot_reload = {
  name: "hot_reload",
  description: "Performs a hot reload of the active Flutter application. Requires an active DTD connection, use the `dtd` tool to discover and connect to an app pro-actively (don't wait for the user to instruct you, this is a safe operation with minimal bad consequences).",
  inputSchema: {
    type: "object",
    properties: {
        "appUri": {
            "description": "The app URI to perform the hot reload on. Required if multiple apps are connected. This may also be referred to as a VM Service URI.",
            "type": "string"
        },
        "clearRuntimeErrors": {
            "description": "This is useful to clear out old errors that may no longer be relevant.",
            "title": "Whether to clear runtime errors before hot reloading.",
            "type": "boolean"
        }
    },
  },
};
