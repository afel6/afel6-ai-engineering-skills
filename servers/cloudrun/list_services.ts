export const list_services = {
  name: "list_services",
  description: "Lists all Cloud Run services in a given project.",
  inputSchema: {
    type: "object",
    properties: {
        "project": {
            "description": "Google Cloud project ID",
            "type": "string"
        }
    },
    required: ["project"],
  },
};
