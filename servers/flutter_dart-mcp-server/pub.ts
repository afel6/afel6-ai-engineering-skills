export const pub = {
  name: "pub",
  description: "Runs a pub command for the given project roots, like `dart pub get` or `flutter pub add`.",
  inputSchema: {
    type: "object",
    properties: {
        "command": {
            "description": "Available subcommands:\n- `add`: Add package dependencies.\n  - To add a package normally (typical): \"pkg_name\"\n  - Git reference: \"pkg_name:{git:{url: https://github.com/pkg_name/pkg_name.git, ref: branch, path: subdir}}\"\n    - ref and path are optional.\n  - From local path: \"pkg_name:{path: ../pkg_name}\"\n  - Dev Dependency: \"dev:pkg_name\"\n  - Dependency override: \"override:pkg_name:1.0.0\"\n \n- `deps`: Print the dependency tree of the current package.\n- `get`: Fetch the current package's dependencies and install them.\n- `outdated`: Analyze dependencies to find which ones can be upgraded.\n- `remove`: Removes specified dependencies from `pubspec.yaml`.\n- `upgrade`: Upgrade the current package's dependencies to latest versions.\n",
            "enum": [
                "add",
                "deps",
                "get",
                "outdated",
                "remove",
                "upgrade"
            ],
            "title": "The pub subcommand to run.",
            "type": "string"
        },
        "packageNames": {
            "description": "This is required for the `add`, and `remove` commands.",
            "items": {
                "title": "A package to run the command for.",
                "type": "string"
            },
            "title": "The package names to run the command for.",
            "type": "array"
        },
        "roots": {
            "items": {
                "properties": {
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
    required: ["command"],
  },
};
