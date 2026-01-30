import psutil
from typing import List
from .base import BaseCollector, MetricResult, ProcessInfo


class MemoryCollector(BaseCollector):
    def collect(self, top_n: int = 5) -> List[MetricResult]:
        results = []

        # RAM
        mem = psutil.virtual_memory()
        top_processes = []
        for proc in sorted(
            psutil.process_iter(['pid', 'name', 'memory_info', 'memory_percent']),
            key=lambda p: p.info.get('memory_percent') or 0,
            reverse=True
        )[:top_n]:
            try:
                info = proc.info
                if info['memory_percent'] and info['memory_percent'] > 0:
                    mem_bytes = info['memory_info'].rss if info['memory_info'] else 0
                    top_processes.append(ProcessInfo(
                        pid=info['pid'],
                        name=info['name'] or 'unknown',
                        value=mem_bytes,
                        percent=info['memory_percent']
                    ))
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                continue

        results.append(MetricResult(
            name='memory',
            value=mem.percent,
            total=mem.total,
            available=mem.available,
            unit='%',
            top_processes=top_processes
        ))

        # Swap
        swap = psutil.swap_memory()
        if swap.total > 0:
            results.append(MetricResult(
                name='swap',
                value=swap.percent,
                total=swap.total,
                available=swap.free,
                unit='%'
            ))

        return results
