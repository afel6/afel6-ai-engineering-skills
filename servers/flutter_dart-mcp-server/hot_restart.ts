export const hot_restart = {
  name: "hot_restart",
  description: "Performs a hot restart of the active Flutter application. This applies the latest code changes to the running application, including changes to global const values, while resetting application state. Requires an active DTD connection. Doesn't work for Non-Flutter Dart CLI programs.",
  inputSchema: {
    type: "object",
    properties: {
        "appUri": {
            "description": "The app URI to perform the hot restart on. Required if multiple apps are connected. This may also be referred to as a VM Service URI.",
            "type": "string"
        }
    },
  },
};
