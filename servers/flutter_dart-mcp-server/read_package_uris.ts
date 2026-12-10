export const read_package_uris = {
  name: "read_package_uris",
  description: "Reads \"package\" and \"package-root\" scheme URIs which represent paths under Dart package dependencies. \"package\" URIs are always relative to the \"lib\" directory and \"package-root\" URIs are relative to the true root directory of the package. For example, the URI \"package:test/test.dart\" represents the path \"lib/test.dart\" under the \"test\" package. \"package-root:test/example/test.dart\" represents the path \"example/test.dart\". This API supports both reading files and listing directories.",
  inputSchema: {
    type: "object",
    properties: {
        "root": {
            "description": "This must be equal to or a subdirectory of one of the roots allowed by the client. Must be a URI with a `file:` scheme (e.g. file:///absolute/path/to/root).",
            "title": "The file URI of the project root to run this tool in.",
            "type": "string"
        },
        "uris": {
            "description": "All the package URIs to read.",
            "items": {
                "type": "string"
            },
            "type": "array"
        }
    },
    required: ["uris","root"],
  },
};
