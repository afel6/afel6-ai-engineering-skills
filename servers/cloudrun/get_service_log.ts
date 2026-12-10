export const get_service_log = {
  name: "get_service_log",
  description: "Gets Logs and Error Messages for a specific Cloud Run service.",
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
