"""Which agent may use which tool. An agent cannot call a tool that is not listed for it."""

from typing import Any

from app.tools import communication, leads
from app.tools.runner import AgentTool

# Classification and the Orchestrator are missing on purpose: neither reads or changes
# data through tools.
TOOLS_BY_AGENT: dict[str, tuple[AgentTool[Any], ...]] = {
    "lead_management_agent": (
        leads.check_duplicate_leads,
        leads.create_lead,
        leads.get_lead,
        leads.update_lead,
        leads.update_lead_status,
    ),
    "response_agent": (communication.get_workflow_history, communication.propose_reply),
    "follow_up_agent": (
        communication.get_follow_up_status,
        communication.get_workflow_history,
        communication.propose_follow_up_email,
        communication.propose_follow_up_task,
    ),
}
