import psutil
from typing import List
from .base import BaseCollector, MetricResult


class NetworkCollector(BaseCollector):
    def collect(self, top_n: int = 5) -> List[MetricResult]:
        results = []

        io = psutil.net_io_counters()
        results.append(MetricResult(
            name='network',
            value=0,
            unit='bytes',
            extra={
                'bytes_sent': io.bytes_sent,
                'bytes_recv': io.bytes_recv,
                'packets_sent': io.packets_sent,
                'packets_recv': io.packets_recv,
                'errin': io.errin,
                'errout': io.errout,
                'dropin': io.dropin,
                'dropout': io.dropout
            }
        ))

        return results
