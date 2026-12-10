export const flutter_driver_command = {
  name: "flutter_driver_command",
  description: "Run a flutter driver command",
  inputSchema: {
    type: "object",
    properties: {
        "action": {
            "description": "Required for send_text_input_action, the input action to send",
            "enum": [
                "none",
                "unspecified",
                "done",
                "go",
                "search",
                "send",
                "next",
                "previous",
                "continueAction",
                "join",
                "route",
                "emergencyCall",
                "newline"
            ],
            "type": "string"
        },
        "alignment": {
            "description": "Required for the scrollIntoView command, how the widget should be aligned",
            "type": "string"
        },
        "appUri": {
            "description": "The app URI to execute the driver command on. Required if multiple apps are connected.",
            "type": "string"
        },
        "command": {
            "description": "The name of the driver command",
            "enum": [
                "get_health",
                "enter_text",
                "send_text_input_action",
                "get_text",
                "scroll",
                "scrollIntoView",
                "set_frame_sync",
                "set_semantics",
                "set_text_entry_emulation",
                "tap",
                "waitFor",
                "waitForAbsent",
                "waitForTappable",
                "get_offset",
                "get_diagnostics_tree",
                "screenshot"
            ],
            "type": "string"
        },
        "diagnosticsType": {
            "description": "Required for get_diagnostics_tree, the type of diagnostics tree to request",
            "enum": [
                "renderObject",
                "widget"
            ],
            "type": "string"
        },
        "duration": {
            "description": "Required for the scroll command, the duration of the scrolling action in MICROSECONDS as a stringified integer.",
            "type": "string"
        },
        "dx": {
            "description": "Required for the scroll command, the delta X offset for move event as a stringified double",
            "type": "string"
        },
        "dy": {
            "description": "Required for the scroll command, the delta Y offset for move event as a stringified double",
            "type": "string"
        },
        "enabled": {
            "description": "Used by set_text_entry_emulation and set_frame_sync, defaults to false",
            "enum": [
                "true",
                "false"
            ],
            "type": "string"
        },
        "finderType": {
            "description": "Required for get_text, scroll, scroll_into_view, tap, waitFor, waitForAbsent, waitForTappable, get_offset, and get_diagnostics_tree. The kind of finder to use.",
            "enum": [
                "ByType",
                "ByValueKey",
                "ByTooltipMessage",
                "BySemanticsLabel",
                "ByText",
                "PageBack",
                "Descendant",
                "Ancestor"
            ],
            "type": "string"
        },
        "firstMatchOnly": {
            "description": "Required by the Descendent and Ancestor finders. If true then only the first ancestor or descendent matching `matching` will be returned.",
            "enum": [
                "true",
                "false"
            ],
            "type": "string"
        },
        "frequency": {
            "description": "Required for the scroll command, the frequency in Hz of the generated move events as a stringified integer",
            "type": "string"
        },
        "includeProperties": {
            "description": "Whether the properties of a diagnostics node should be included in get_diagnostics_tree results",
            "enum": [
                "true",
                "false"
            ],
            "type": "string"
        },
        "isRegExp": {
            "description": "Used by the BySemanticsLabel finder, indicates whether the value should be treated as a regex",
            "enum": [
                "true",
                "false"
            ],
            "type": "string"
        },
        "keyValueString": {
            "description": "Required for the ByValueKey finder, the String value of the key",
            "type": "string"
        },
        "keyValueType": {
            "description": "Required for the ByValueKey finder, the type of the key",
            "enum": [
                "int",
                "String"
            ],
            "type": "string"
        },
        "label": {
            "description": "Required for the BySemanticsLabel finder, the label to search for",
            "type": "string"
        },
        "matchRoot": {
            "description": "Required by the Descendent and Ancestor finders. Whether the widget matching `of` will be considered for a match",
            "enum": [
                "true",
                "false"
            ],
            "type": "string"
        },
        "matching": {
            "additionalProperties": true,
            "description": "Required by the Descendent and Ancestor finders. Value should be a nested finder for the descendent or ancestor",
            "properties": {},
            "type": "object"
        },
        "of": {
            "additionalProperties": true,
            "description": "Required by the Descendent and Ancestor finders. Value should be a nested finder for the widget to start the match from",
            "properties": {},
            "type": "object"
        },
        "offsetType": {
            "description": "Required for get_offset, the offset type to get",
            "enum": [
                "topLeft",
                "topRight",
                "bottomLeft",
                "bottomRight",
                "center"
            ],
            "type": "string"
        },
        "subtreeDepth": {
            "description": "Required for get_diagnostics_tree, how many levels of children to include in the result, as a stringified integer",
            "type": "string"
        },
        "text": {
            "description": "Required for the ByText and ByTooltipMessage finders, as well as the enter_text command. The relevant text for the command",
            "type": "string"
        },
        "timeout": {
            "description": "Maximum time in milliseconds to wait for the command to complete. Defaults to \"5000\".",
            "type": "string"
        },
        "type": {
            "description": "Required for the ByType finder, the runtimeType of the widget in String form",
            "type": "string"
        }
    },
    required: ["command"],
  },
};
