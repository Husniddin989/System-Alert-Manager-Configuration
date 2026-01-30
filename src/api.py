from fastapi import FastAPI, HTTPException
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from pydantic import BaseModel
from typing import List, Optional, Dict, Any
from datetime import datetime
from pathlib import Path

from .config import Config
from .collectors import CPUCollector, MemoryCollector, DiskCollector, NetworkCollector
from .alerting.telegram import TelegramNotifier
from .database import get_db, init_db

# Pydantic models
class ThresholdUpdate(BaseModel):
    warning: Optional[int] = None
    critical: Optional[int] = None

class ProcessResponse(BaseModel):
    pid: int
    name: str
    value: float
    percent: float

class MetricResponse(BaseModel):
    name: str
    value: float
    unit: str
    status: str
    total: Optional[float] = None
    available: Optional[float] = None
    top_processes: Optional[List[ProcessResponse]] = None
    extra: Optional[Dict[str, Any]] = None

class HealthResponse(BaseModel):
    status: str
    timestamp: str
    telegram_connected: bool

class AlertResponse(BaseModel):
    success: bool
    message: str

class ConfigResponse(BaseModel):
    check_interval: int
    alert_cooldown: int
    top_processes: int
    thresholds: Dict[str, Dict[str, int]]


class HistoryPointResponse(BaseModel):
    timestamp: str
    value: float
    status: Optional[str] = None


class MetricHistoryResponse(BaseModel):
    metric_name: str
    data: List[HistoryPointResponse]


class AlertHistoryResponse(BaseModel):
    timestamp: str
    metric_name: str
    level: str
    value: float
    message: Optional[str] = None


class StatsResponse(BaseModel):
    metrics_count: int
    alerts_count: int
    peaks: Dict[str, Dict[str, float]]
    since: str


# Global state
config: Config = None
notifier: TelegramNotifier = None


def create_app(cfg: Config) -> FastAPI:
    global config, notifier
    config = cfg
    notifier = TelegramNotifier(
        bot_token=config.telegram.bot_token,
        chat_id=config.telegram.chat_id
    )

    # Initialize database
    init_db()

    app = FastAPI(
        title="System Alert Manager API",
        description="""
## System Alert Manager

Monitor your system resources and receive Telegram alerts.

### Features:
- 📊 Real-time CPU, Memory, Disk, Network metrics
- 🔔 Telegram alerts when thresholds exceeded
- ⚙️ Configurable thresholds
- 📈 Top processes by resource usage
        """,
        version="1.0.0",
        docs_url="/docs",
        redoc_url="/redoc"
    )

    # Health check
    @app.get("/health", response_model=HealthResponse, tags=["Health"])
    async def health_check():
        """Check if the service is running and Telegram is connected."""
        telegram_ok = await notifier.test_connection_async()
        return HealthResponse(
            status="healthy" if telegram_ok else "degraded",
            timestamp=datetime.now().isoformat(),
            telegram_connected=telegram_ok
        )

    # Get all metrics
    @app.get("/metrics", response_model=List[MetricResponse], tags=["Metrics"])
    async def get_all_metrics():
        """Get all system metrics (CPU, Memory, Disk, Network)."""
        collectors = [
            CPUCollector(),
            MemoryCollector(),
            DiskCollector(),
            NetworkCollector()
        ]

        results = []
        for collector in collectors:
            for metric in collector.collect(top_n=config.top_processes):
                threshold = config.get_threshold(metric.name.split(':')[0])

                status = "ok"
                if metric.unit == '%':
                    if metric.value >= threshold.critical:
                        status = "critical"
                    elif metric.value >= threshold.warning:
                        status = "warning"

                top_procs = None
                if metric.top_processes:
                    top_procs = [
                        ProcessResponse(
                            pid=p.pid,
                            name=p.name,
                            value=p.value,
                            percent=p.percent
                        ) for p in metric.top_processes
                    ]

                results.append(MetricResponse(
                    name=metric.name,
                    value=metric.value,
                    unit=metric.unit,
                    status=status,
                    total=metric.total,
                    available=metric.available,
                    top_processes=top_procs,
                    extra=metric.extra
                ))

        return results

    # Get CPU metrics
    @app.get("/metrics/cpu", response_model=MetricResponse, tags=["Metrics"])
    async def get_cpu_metrics():
        """Get CPU usage and top processes."""
        collector = CPUCollector()
        metric = collector.collect(top_n=config.top_processes)[0]
        threshold = config.get_threshold('cpu')

        status = "ok"
        if metric.value >= threshold.critical:
            status = "critical"
        elif metric.value >= threshold.warning:
            status = "warning"

        return MetricResponse(
            name=metric.name,
            value=metric.value,
            unit=metric.unit,
            status=status,
            top_processes=[
                ProcessResponse(pid=p.pid, name=p.name, value=p.value, percent=p.percent)
                for p in (metric.top_processes or [])
            ],
            extra=metric.extra
        )

    # Get Memory metrics
    @app.get("/metrics/memory", response_model=List[MetricResponse], tags=["Metrics"])
    async def get_memory_metrics():
        """Get RAM and Swap usage with top processes."""
        collector = MemoryCollector()
        results = []

        for metric in collector.collect(top_n=config.top_processes):
            threshold = config.get_threshold(metric.name)

            status = "ok"
            if metric.value >= threshold.critical:
                status = "critical"
            elif metric.value >= threshold.warning:
                status = "warning"

            top_procs = None
            if metric.top_processes:
                top_procs = [
                    ProcessResponse(pid=p.pid, name=p.name, value=p.value, percent=p.percent)
                    for p in metric.top_processes
                ]

            results.append(MetricResponse(
                name=metric.name,
                value=metric.value,
                unit=metric.unit,
                status=status,
                total=metric.total,
                available=metric.available,
                top_processes=top_procs
            ))

        return results

    # Get Disk metrics
    @app.get("/metrics/disk", response_model=List[MetricResponse], tags=["Metrics"])
    async def get_disk_metrics():
        """Get disk usage for all partitions."""
        collector = DiskCollector()
        results = []

        for metric in collector.collect():
            if metric.unit != '%':
                continue

            threshold = config.get_threshold('disk')

            status = "ok"
            if metric.value >= threshold.critical:
                status = "critical"
            elif metric.value >= threshold.warning:
                status = "warning"

            results.append(MetricResponse(
                name=metric.name,
                value=metric.value,
                unit=metric.unit,
                status=status,
                total=metric.total,
                available=metric.available,
                extra=metric.extra
            ))

        return results

    # Get Network metrics
    @app.get("/metrics/network", response_model=MetricResponse, tags=["Metrics"])
    async def get_network_metrics():
        """Get network I/O statistics."""
        collector = NetworkCollector()
        metric = collector.collect()[0]

        return MetricResponse(
            name=metric.name,
            value=metric.value,
            unit=metric.unit,
            status="ok",
            extra=metric.extra
        )

    # Send test alert
    @app.post("/alerts/test", response_model=AlertResponse, tags=["Alerts"])
    async def send_test_alert():
        """Send a test alert to Telegram."""
        message = """🧪 <b>Test Alert</b>

━━━━━━━━━━━━━━━━━━━━━

✅ <b>Connection Successful!</b>

System Alert Manager API test.

━━━━━━━━━━━━━━━━━━━━━

🤖 <i>Powered by AlertManager</i>"""
        success = await notifier.send_message_async(message)
        return AlertResponse(
            success=success,
            message="Test alert sent successfully" if success else "Failed to send test alert"
        )

    # Get configuration
    @app.get("/config", response_model=ConfigResponse, tags=["Configuration"])
    async def get_config():
        """Get current configuration."""
        thresholds = {}
        for name, t in config.thresholds.items():
            thresholds[name] = {"warning": t.warning, "critical": t.critical}

        return ConfigResponse(
            check_interval=config.check_interval,
            alert_cooldown=config.alert_cooldown,
            top_processes=config.top_processes,
            thresholds=thresholds
        )

    # Update threshold
    @app.patch("/config/thresholds/{metric_name}", response_model=AlertResponse, tags=["Configuration"])
    async def update_threshold(metric_name: str, threshold: ThresholdUpdate):
        """Update threshold for a specific metric (runtime only, not persisted)."""
        if metric_name not in config.thresholds:
            raise HTTPException(status_code=404, detail=f"Metric '{metric_name}' not found")

        current = config.thresholds[metric_name]
        if threshold.warning is not None:
            current.warning = threshold.warning
        if threshold.critical is not None:
            current.critical = threshold.critical

        return AlertResponse(
            success=True,
            message=f"Threshold for '{metric_name}' updated"
        )

    # History endpoints
    @app.get("/history/{metric_name}", response_model=MetricHistoryResponse, tags=["History"])
    async def get_metric_history(metric_name: str, hours: int = 24):
        """Get historical data for a specific metric."""
        try:
            db = get_db()
            data = db.get_metric_history(metric_name, hours=hours)
            return MetricHistoryResponse(
                metric_name=metric_name,
                data=[
                    HistoryPointResponse(
                        timestamp=d['timestamp'],
                        value=d['value'],
                        status=d['status']
                    ) for d in data
                ]
            )
        except Exception as e:
            raise HTTPException(status_code=500, detail=str(e))

    @app.get("/history", response_model=Dict[str, List[HistoryPointResponse]], tags=["History"])
    async def get_all_history(hours: int = 24):
        """Get historical data for all metrics."""
        try:
            db = get_db()
            all_data = db.get_all_metrics_history(hours=hours)
            result = {}
            for metric_name, data in all_data.items():
                result[metric_name] = [
                    HistoryPointResponse(
                        timestamp=d['timestamp'],
                        value=d['value'],
                        status=d['status']
                    ) for d in data
                ]
            return result
        except Exception as e:
            raise HTTPException(status_code=500, detail=str(e))

    @app.get("/history/processes/{metric_name}", tags=["History"])
    async def get_processes_at_time(metric_name: str, timestamp: str):
        """Get top processes at a specific timestamp."""
        try:
            db = get_db()
            processes = db.get_processes_at_time(metric_name, timestamp)
            return processes
        except Exception as e:
            raise HTTPException(status_code=500, detail=str(e))

    @app.get("/history/alerts", response_model=List[AlertHistoryResponse], tags=["History"])
    async def get_alerts_history(hours: int = 24):
        """Get alerts history."""
        try:
            db = get_db()
            alerts = db.get_alerts_history(hours=hours)
            return [
                AlertHistoryResponse(
                    timestamp=a['timestamp'],
                    metric_name=a['metric_name'],
                    level=a['level'],
                    value=a['value'],
                    message=a['message']
                ) for a in alerts
            ]
        except Exception as e:
            raise HTTPException(status_code=500, detail=str(e))

    @app.get("/stats", response_model=StatsResponse, tags=["History"])
    async def get_stats(hours: int = 24):
        """Get database statistics and peak values."""
        try:
            db = get_db()
            stats = db.get_stats(hours=hours)
            return StatsResponse(**stats)
        except Exception as e:
            raise HTTPException(status_code=500, detail=str(e))

    # Static files
    static_dir = Path(__file__).parent / "static"
    if static_dir.exists():
        app.mount("/static", StaticFiles(directory=str(static_dir)), name="static")

        @app.get("/", include_in_schema=False)
        async def serve_frontend():
            """Serve the frontend dashboard."""
            return FileResponse(str(static_dir / "index.html"))

    return app
