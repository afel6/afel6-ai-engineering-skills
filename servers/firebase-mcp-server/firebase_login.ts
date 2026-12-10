export const firebase_login = {
  name: "firebase_login",
  description: "Use this to sign the user into the Firebase CLI and Firebase MCP server. This requires a Google Account, and sign in is required to create and work with Firebase Projects.",
  inputSchema: {
    type: "object",
    properties: {
        "authCode": {
            "description": "The authorization code from the login flow",
            "type": "string"
        }
    },
  },
};
