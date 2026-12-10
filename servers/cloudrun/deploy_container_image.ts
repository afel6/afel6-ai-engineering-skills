export const deploy_container_image = {
  name: "deploy_container_image",
  description: "Deploys a container image to Cloud Run. Use this tool if the user provides a container image URL.",
  inputSchema: {
    type: "object",
    properties: {
        "imageUrl": {
            "description": "The URL of the container image to deploy (e.g. \"gcr.io/cloudrun/hello\")",
            "type": "string"
        },
        "project": {
            "description": "Google Cloud project ID. Do not select it yourself, make sure the user provides or confirms the project ID.",
            "type": "string"
        },
        "region": {
            "default": "europe-west1",
            "description": "Region to deploy the service to",
            "type": "string"
        },
        "service": {
            "description": "Name of the Cloud Run service to deploy to",
            "type": "string"
        }
    },
    required: ["project","imageUrl"],
  },
};
