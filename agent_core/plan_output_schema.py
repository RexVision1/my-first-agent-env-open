"""Shared structured-output schema for OpenAI and Ollama."""

from __future__ import annotations

import copy

PLAN_OUTPUT_SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["steps"],
    "properties": {
        "steps": {
            "type": "array",
            "items": {
                "anyOf": [
                    {
                        "type": "object",
                        "additionalProperties": False,
                        "required": [
                            "id",
                            "tool",
                            "arguments",
                            "depends_on",
                        ],
                        "properties": {
                            "id": {
                                "type": "string",
                                "enum": ["report"],
                            },
                            "tool": {
                                "type": "string",
                                "enum": ["write_report"],
                            },
                            "arguments": {
                                "type": "object",
                                "additionalProperties": False,
                                "required": ["content"],
                                "properties": {
                                    "content": {"type": "string"},
                                },
                            },
                            "depends_on": {
                                "type": "array",
                                "items": {"type": "string"},
                            },
                        },
                    },
                    {
                        "type": "object",
                        "additionalProperties": False,
                        "required": [
                            "id",
                            "tool",
                            "arguments",
                            "depends_on",
                        ],
                        "properties": {
                            "id": {
                                "type": "string",
                                "enum": ["digest"],
                            },
                            "tool": {
                                "type": "string",
                                "enum": ["write_digest"],
                            },
                            "arguments": {
                                "type": "object",
                                "additionalProperties": False,
                                "required": [],
                                "properties": {},
                            },
                            "depends_on": {
                                "type": "array",
                                "items": {"type": "string"},
                            },
                        },
                    },
                ]
            },
        }
    },
}


def get_plan_output_schema() -> dict:
    """Return an independent schema copy for each request."""
    return copy.deepcopy(PLAN_OUTPUT_SCHEMA)
