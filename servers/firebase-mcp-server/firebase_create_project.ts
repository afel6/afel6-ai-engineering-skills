export const firebase_create_project = {
  name: "firebase_create_project",
  description: "Use this to create a new Firebase Project.",
  inputSchema: {
    type: "object",
    properties: {
        "display_name": {
            "description": "The user-friendly display name for the project.",
            "type": "string"
        },
        "project_id": {
            "description": "The project ID to create or use.",
            "type": "string"
        }
    },
    required: ["project_id"],
  },
};
