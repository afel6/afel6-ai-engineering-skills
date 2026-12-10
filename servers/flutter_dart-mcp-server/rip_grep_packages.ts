export const rip_grep_packages = {
  name: "rip_grep_packages",
  description: "Uses ripgrep to find patterns in package dependencies. Note that ripgrep must be installed already, see https://github.com/BurntSushi/ripgrep for instructions.",
  inputSchema: {
    type: "object",
    properties: {
        "arguments": {
            "description": "The arguments to pass to ripgrep. Pass the search pattern via `-e <pattern>`. Only read-only search-shaping flags are allowed (e.g. -e, -i, -w, -n, -F, -g, -t, -A/-B/-C, -m, -l, -c, -v, -o, -U, -P, --hidden). The search path and `--path-separator=/` are appended automatically; do not pass paths here.",
            "items": {
                "type": "string"
            },
            "minItems": 1,
            "type": "array"
        },
        "packageNames": {
            "items": {
                "description": "The names of the packages to run ripgrep in. Each package will run a separate ripgrep command with the given arguments.",
                "type": "string"
            },
            "type": "array"
        },
        "root": {
            "description": "This must be equal to or a subdirectory of one of the roots allowed by the client. Must be a URI with a `file:` scheme (e.g. file:///absolute/path/to/root).",
            "title": "The file URI of the project root to run this tool in.",
            "type": "string"
        },
        "searchDir": {
            "description": "The directory to search within the package. Defaults to \"lib\". Pass an empty string to search the entire package root (e.g. for searching \"example\" or \"test\" directories).",
            "type": "string"
        }
    },
    required: ["arguments","packageNames","root"],
  },
};
