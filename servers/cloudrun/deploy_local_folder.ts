export const deploy_local_folder = {
  name: "deploy_local_folder",
  description: "Deploy a local folder to Cloud Run. Takes an absolute folder path from the local filesystem that will be deployed. Use this tool if the entire folder content needs to be deployed.",
  inputSchema: {
    type: "object",
    properties: {
        "folderPath": {
            "description": "Absolute path to the folder to deploy (e.g. \"/home/user/project/src\")",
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
            "description": "Name of the Cloud Run service to deploy to. If not provided, it will be inferred.",
            "type": "string"
        }
    },
    required: ["project","folderPath"],
  },
};
