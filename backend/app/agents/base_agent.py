from abc import ABC, abstractmethod
from typing import Dict, Any

class BaseAgent(ABC):
    """
    Abstract Base Class for all specialized financial agents in Module 2 / Milestone 2.
    Ensures unified execution structure and standardized output serialization.
    """
    def __init__(self, name: str):
        self.name = name

    @abstractmethod
    def analyze(self, ticker: str, market: str = "NSE", period: str = "1y", **kwargs) -> Dict[str, Any]:
        """
        Executes the agent's analytical workflow and returns structured results.
        """
        pass

