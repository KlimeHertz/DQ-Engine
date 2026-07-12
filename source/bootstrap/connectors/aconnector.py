

from abc import ABC, abstractmethod


class abstractConnector(ABC):
    @abstractmethod
    def load(self, params : dict):
        pass
