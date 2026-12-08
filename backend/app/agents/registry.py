"""Registry exposing metadata for all specialised agents in ResQSwarm."""

from app.agents.base import BaseAgent
from app.agents.contracts import AgentDescriptor


class AgentRegistry:
    """Central directory of active specialised agents."""

    def __init__(self, agents: list[BaseAgent]) -> None:
        self._agents = list(agents)
        self._by_id: dict[str, BaseAgent] = {agent.agent_id: agent for agent in agents}

    def list_descriptors(self) -> list[AgentDescriptor]:
        """Return ordered descriptors for all registered agents."""
        return [agent.describe() for agent in self._agents]

    def get(self, agent_id: str) -> BaseAgent | None:
        """Retrieve a registered agent by its unique ID."""
        return self._by_id.get(agent_id)
