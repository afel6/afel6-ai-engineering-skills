export const vm_service = {
  name: "vm_service",
  description: "Manage and interact with VM service connections. This tool allows you to connect to an app using its VM service URI, disconnect from it, invoke VM service methods directly, or list the services that VM service clients registered on it. Connecting allows features like hot reload to work on apps not launched via DTD.",
  inputSchema: {
    type: "object",
    properties: {
        "appUri": {
            "description": "The app URI (vm service URI) to target. Required if multiple apps are connected, or when connecting or disconnecting.",
            "type": "string"
        },
        "arguments": {
            "additionalProperties": true,
            "description": "Arguments for the method (optional).",
            "properties": {},
            "type": "object"
        },
        "command": {
            "description": "The command to execute.",
            "enum": [
                "connect",
                "disconnect",
                "callMethod",
                "listRegisteredServices"
            ],
            "type": "string"
        },
        "isolateId": {
            "description": "The isolate ID to target, you can find isolate IDs using the `getVM` method. Only methods that require an isolate ID should be given one.",
            "type": "string"
        },
        "method": {
            "description": "The name of the vm service method to invoke. Required for callMethod. Services registered by other VM service clients can be called by the name they were registered with; use the listRegisteredServices command to list them.",
            "type": "string"
        }
    },
    required: ["command"],
  },
};
