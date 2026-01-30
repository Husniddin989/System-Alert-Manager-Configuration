from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import List, Optional


@dataclass
class ProcessInfo:
    pid: int
    name: str
    value: float
    percent: float


@dataclass
class MetricResult:
    name: str
    value: float
    total: Optional[float] = None
    available: Optional[float] = None
    unit: str = '%'
    top_processes: Optional[List[ProcessInfo]] = None
    extra: Optional[dict] = None


class BaseCollector(ABC):
    @abstractmethod
    def collect(self, top_n: int = 5) -> List[MetricResult]:
        pass
