export const deploy_file_contents = {
  name: "deploy_file_contents",
  description: "Deploy files to Cloud Run by providing their contents directly. Takes an array of file objects containing filename and content. Use this tool if the files only exist in the current chat context.",
  inputSchema: {
    type: "object",
    properties: {
        "files": {
            "description": "Array of file objects containing filename and content",
            "items": {
                "properties": {
                    "content": {
                        "description": "Text content of the file",
                        "type": "string"
                    },
                    "filename": {
                        "description": "Name and path of the file (e.g. \"src/index.js\" or \"data/config.json\")",
                        "type": "string"
                    }
                },
                "required": [
                    "filename"
                ],
                "type": "object"
            },
            "type": "array"
        },
        "project": {
            "description": "Google Cloud project ID. If provided, make sure the user confirms the project ID they want to deploy to.",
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
    required: ["project","files"],
  },
};
