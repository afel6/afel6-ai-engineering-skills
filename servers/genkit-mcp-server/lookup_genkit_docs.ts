export const lookup_genkit_docs = {
  name: "lookup_genkit_docs",
  description: "Use this to look up documentation for the Genkit AI framework.",
  inputSchema: {
    type: "object",
    properties: {
        "files": {
            "description": "Specific docs files to look up. If empty or not specified an index will be returned. Always lookup index first for exact file names.",
            "items": {
                "type": "string"
            },
            "type": "array"
        },
        "language": {
            "default": "js",
            "description": "which language these docs are for (default js).",
            "enum": [
                "js",
                "go",
                "python"
            ],
            "type": "string"
        }
    },
  },
};
