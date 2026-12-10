export const dtd = {
  name: "dtd",
  description: "Manage live app connections to running Dart and Flutter apps using the Dart Tooling Daemon (DTD). A DTD connection is REQUIRED before listing apps or using any tool that interacts with a running app (hot reload/restart, runtime errors, widget inspector, flutter driver, vm service, etc). Workflow:\n1. `listDtdUris`: find available DTD instances and their URIs. If you see DTD instances with a working dir that looks like a home directory, these are likely connected to an IDE and you should connect to those to find IDE launched apps.\n2. `connect` with the chosen `uri`. All apps registered with that DTD instance are connected to automatically.\n3. `listConnectedApps` (optional): list the apps on all connected DTD instances. This only returns apps after step 2.\nUse `disconnect` to disconnect from a DTD instance.",
  inputSchema: {
    type: "object",
    properties: {
        "command": {
            "description": "The command to execute. Call \"listDtdUris\" and then \"connect\" before \"listConnectedApps\".",
            "enum": [
                "listDtdUris",
                "connect",
                "listConnectedApps",
                "disconnect"
            ],
            "type": "string"
        },
        "uri": {
            "description": "The DTD URI to connect to or disconnect from. Required for \"connect\", optional for \"disconnect\" (if only one DTD is connected).",
            "type": "string"
        }
    },
    required: ["command"],
  },
};
