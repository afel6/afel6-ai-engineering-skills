export const create_project = {
  name: "create_project",
  description: "Creates a new GCP project and attempts to attach it to the first available billing account. A project ID can be optionally specified; otherwise it will be automatically generated.",
  inputSchema: {
    type: "object",
    properties: {
        "projectId": {
            "description": "Optional. The desired ID for the new GCP project. If not provided, an ID will be auto-generated.",
            "type": "string"
        }
    },
  },
};
