export const get_usage_guide = {
  name: "get_usage_guide",
  description: "Use this tool to look up the Genkit usage guide before implementing any AI feature",
  inputSchema: {
    type: "object",
    properties: {
        "language": {
            "default": "js",
            "description": "which language this usage guide is for",
            "enum": [
                "js",
                "go"
            ],
            "type": "string"
        }
    },
  },
};
