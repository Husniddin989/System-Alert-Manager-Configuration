import psutil
import time
from typing import List
from .base import BaseCollector, MetricResult, ProcessInfo


class CPUCollector(BaseCollector):
    def collect(self, top_n: int = 5) -> List[MetricResult]:
        # 1. Avval barcha processlar uchun cpu_percent ni boshlash (interval=None)
        processes = []
        for proc in psutil.process_iter(['pid', 'name']):
            try:
                proc.cpu_percent(interval=None)  # Initialize
                processes.append(proc)
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                continue

        # 2. 1 sekund kutish - bu vaqtda ham umumiy CPU, ham process CPU o'lchanadi
        time.sleep(1)

        # 3. Umumiy CPU foizini olish
        cpu_percent = psutil.cpu_percent(interval=None)
        load_avg = psutil.getloadavg()

        # 4. Endi process CPU foizlarini olish (ayni 1 sekund ichidagi)
        process_cpu = []
        for proc in processes:
            try:
                cpu = proc.cpu_percent(interval=None)
                if cpu and cpu > 0:
                    process_cpu.append({
                        'pid': proc.pid,
                        'name': proc.name(),
                        'cpu': cpu
                    })
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                continue

        # 5. CPU bo'yicha saralash va top N ni olish
        process_cpu.sort(key=lambda x: x['cpu'], reverse=True)
        top_processes = [
            ProcessInfo(
                pid=p['pid'],
                name=p['name'],
                value=p['cpu'],
                percent=p['cpu']
            )
            for p in process_cpu[:top_n]
        ]

        return [MetricResult(
            name='cpu',
            value=cpu_percent,
            unit='%',
            top_processes=top_processes,
            extra={
                'load_1m': load_avg[0],
                'load_5m': load_avg[1],
                'load_15m': load_avg[2],
                'cores': psutil.cpu_count()
            }
        )]
