export const widget_inspector = {
  name: "widget_inspector",
  description: "Interact with the Flutter widget inspector in the active Flutter application. Requires an active DTD connection.",
  inputSchema: {
    type: "object",
    properties: {
        "appUri": {
            "description": "The app URI to use. Required if multiple apps are connected. This may also be referred to as a VM Service URI.",
            "type": "string"
        },
        "command": {
            "description": "The widget inspector command to run.",
            "enum": [
                "get_widget_tree",
                "get_selected_widget",
                "set_widget_selection_mode"
            ],
            "type": "string"
        },
        "enabled": {
            "description": "Required for \"set_widget_selection_mode\".",
            "title": "New widget selection mode state",
            "type": "boolean"
        },
        "summaryOnly": {
            "description": "Only for \"get_widget_tree\". Defaults to false. If true, only widgets created by user code are returned.",
            "type": "boolean"
        }
    },
    required: ["command"],
  },
};
