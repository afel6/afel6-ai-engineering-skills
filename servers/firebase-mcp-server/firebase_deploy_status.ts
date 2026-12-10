export const firebase_deploy_status = {
  name: "firebase_deploy_status",
  description: "Check the status of a background deployment job using its Job ID.",
  inputSchema: {
    type: "object",
    properties: {
        "jobId": {
            "description": "The Job ID returned by the deploy tool",
            "type": "string"
        }
    },
    required: ["jobId"],
  },
};
