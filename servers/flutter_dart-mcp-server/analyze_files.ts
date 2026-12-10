export const analyze_files = {
  name: "analyze_files",
  description: "Analyzes specific paths, or the entire project, for errors.",
  inputSchema: {
    type: "object",
    properties: {
        "applyFixes": {
            "description": "Whether or not to automatically apply quick fixes before returning diagnostics. Defaults to false.",
            "type": "boolean"
        },
        "roots": {
            "items": {
                "properties": {
                    "paths": {
                        "items": {
                            "type": "string"
                        },
                        "title": "Paths to run this tool on. Must resolve to a path that is within the \"root\".",
                        "type": "array"
                    },
                    "root": {
                        "description": "This must be equal to or a subdirectory of one of the roots allowed by the client. Must be a URI with a `file:` scheme (e.g. file:///absolute/path/to/root).",
                        "title": "The file URI of the project root to run this tool in.",
                        "type": "string"
                    }
                },
                "required": [
                    "root"
                ],
                "type": "object"
            },
            "title": "The project roots to run this tool in.",
            "type": "array"
        }
    },
  },
};
