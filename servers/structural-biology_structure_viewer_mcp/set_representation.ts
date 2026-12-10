export const set_representation = {
  name: "set_representation",
  description: "Changes the 3D rendering style (cartoon, stick, sphere, surface, line) and optional component visibility.",
  inputSchema: {
    type: "object",
    properties: {
        "components": {
            "description": "Optional visibility flags for waters, sugars, ligands, and sidechains.",
            "properties": {
                "ligands": {
                    "type": "boolean"
                },
                "sidechains": {
                    "type": "boolean"
                },
                "sugars": {
                    "type": "boolean"
                },
                "waters": {
                    "type": "boolean"
                }
            },
            "type": "object"
        },
        "style": {
            "description": "Rendering style.",
            "enum": [
                "cartoon",
                "stick",
                "sphere",
                "surface",
                "line"
            ],
            "type": "string"
        }
    },
    required: ["style"],
  },
};
