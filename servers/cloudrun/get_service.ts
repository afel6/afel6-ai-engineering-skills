export const get_service = {
  name: "get_service",
  description: "Gets details for a specific Cloud Run service.",
  inputSchema: {
    type: "object",
    properties: {
        "project": {
            "description": "Google Cloud project ID containing the service",
            "type": "string"
        },
        "region": {
            "default": "europe-west1",
            "description": "Region where the service is located",
            "type": "string"
        },
        "service": {
            "description": "Name of the Cloud Run service",
            "type": "string"
        }
    },
    required: ["project","service"],
  },
};
