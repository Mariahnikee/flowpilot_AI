import json

from app.tools.registry import TOOLS_BY_AGENT

ALL_TOOLS = {tool.name: tool for tools in TOOLS_BY_AGENT.values() for tool in tools}


def test_each_agent_has_exactly_the_agreed_tools() -> None:
    """Giving an agent a new power should need a deliberate change here too."""
    assert {agent: {tool.name for tool in tools} for agent, tools in TOOLS_BY_AGENT.items()} == {
        "lead_management_agent": {
            "check_duplicate_leads",
            "create_lead",
            "get_lead",
            "update_lead",
            "update_lead_status",
        },
        "response_agent": {"get_workflow_history", "propose_reply"},
        "follow_up_agent": {
            "get_follow_up_status",
            "get_workflow_history",
            "propose_follow_up_email",
            "propose_follow_up_task",
        },
    }


def test_no_tool_lets_the_model_choose_a_record_recipient_or_workspace() -> None:
    for tool in ALL_TOOLS.values():
        for argument in tool.args_type.model_fields:
            assert "id" not in argument.split("_"), tool.name
            assert argument not in {"email", "to_email", "phone", "recipient", "workspace"}


def test_schemas_are_strict_and_free_of_regex() -> None:
    for tool in ALL_TOOLS.values():
        schema = tool.for_sdk().params_json_schema
        assert schema["additionalProperties"] is False
        assert set(schema["required"]) == set(schema["properties"])
        assert '"pattern"' not in json.dumps(schema)
