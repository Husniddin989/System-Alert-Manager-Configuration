#!/usr/bin/env python3
import argparse
import logging
import signal
import sys
import time
import threading
from typing import List

from .config import Config
from .collectors import CPUCollector, MemoryCollector, DiskCollector, NetworkCollector
from .collectors.base import BaseCollector
from .alerting import AlertManager
from .database import init_db, get_db

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger('alertmanager')

running = True


def signal_handler(signum, frame):
    global running
    logger.info("Shutdown signal received")
    running = False


def create_collectors() -> List[BaseCollector]:
    return [
        CPUCollector(),
        MemoryCollector(),
        DiskCollector(),
        NetworkCollector()
    ]


def run_once(config: Config, alert_manager: AlertManager, collectors: List[BaseCollector]):
    db = get_db()
    for collector in collectors:
        try:
            metrics = collector.collect(top_n=config.top_processes)
            for metric in metrics:
                logger.debug(f"Collected {metric.name}: {metric.value}{metric.unit}")

                # Check and send alert
                alert_manager.check_and_alert(metric)

                # Save to database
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
                        {'pid': p.pid, 'name': p.name, 'value': p.value, 'percent': p.percent}
                        for p in metric.top_processes
                    ]

                db.save_metric(
                    metric_name=metric.name,
                    value=metric.value,
                    unit=metric.unit,
                    status=status,
                    total=metric.total,
                    available=metric.available,
                    extra=metric.extra,
                    top_processes=top_procs
                )
        except Exception as e:
            logger.error(f"Error collecting metrics from {collector.__class__.__name__}: {e}")


def run_daemon(config: Config):
    logger.info("Starting System Alert Manager daemon")
    logger.info(f"Check interval: {config.check_interval}s, Alert cooldown: {config.alert_cooldown}s")

    # Initialize database
    db = init_db()
    logger.info(f"Database initialized at {db.db_path}")

    alert_manager = AlertManager(config)
    collectors = create_collectors()

    # Test connection on startup
    if not alert_manager.test_connection():
        logger.error("Failed to connect to Telegram. Check your bot token.")
        sys.exit(1)

    logger.info("Connected to Telegram successfully")

    while running:
        run_once(config, alert_manager, collectors)
        time.sleep(config.check_interval)

    logger.info("System Alert Manager stopped")


def run_api_server(config: Config, host: str = "0.0.0.0", port: int = 8000):
    import uvicorn
    from .api import create_app

    app = create_app(config)
    logger.info(f"Starting API server on http://{host}:{port}")
    logger.info(f"Swagger UI: http://{host}:{port}/docs")
    logger.info(f"ReDoc: http://{host}:{port}/redoc")

    uvicorn.run(app, host=host, port=port, log_level="info")


def run_full(config: Config, api_port: int = 8000):
    """Run both daemon and API server."""
    signal.signal(signal.SIGINT, signal_handler)
    signal.signal(signal.SIGTERM, signal_handler)

    # Start API server in a separate thread
    api_thread = threading.Thread(
        target=run_api_server,
        args=(config, "0.0.0.0", api_port),
        daemon=True
    )
    api_thread.start()

    # Run daemon in main thread
    run_daemon(config)


def test_mode(config: Config):
    logger.info("Running in test mode (single check)")

    alert_manager = AlertManager(config)
    collectors = create_collectors()

    # Test Telegram connection
    logger.info("Testing Telegram connection...")
    if alert_manager.test_connection():
        logger.info("✓ Telegram connection successful")
        logger.info("Sending test alert...")
        if alert_manager.send_test_alert():
            logger.info("✓ Test alert sent")
        else:
            logger.error("✗ Failed to send test alert")
    else:
        logger.error("✗ Telegram connection failed")
        return

    # Collect and display metrics
    logger.info("\nCollecting system metrics...")
    for collector in collectors:
        metrics = collector.collect(top_n=config.top_processes)
        for metric in metrics:
            status = "OK"
            threshold = config.get_threshold(metric.name.split(':')[0])
            if metric.unit == '%':
                if metric.value >= threshold.critical:
                    status = "CRITICAL"
                elif metric.value >= threshold.warning:
                    status = "WARNING"
            logger.info(f"  {metric.name}: {metric.value:.1f}{metric.unit} [{status}]")


def main():
    parser = argparse.ArgumentParser(description='System Alert Manager')
    parser.add_argument('-c', '--config', help='Path to config file')
    parser.add_argument('--test', action='store_true', help='Run once and exit (test mode)')
    parser.add_argument('--api-only', action='store_true', help='Run only API server (no daemon)')
    parser.add_argument('--no-api', action='store_true', help='Run only daemon (no API server)')
    parser.add_argument('--port', type=int, default=8000, help='API server port (default: 8000)')
    parser.add_argument('-v', '--verbose', action='store_true', help='Enable debug logging')
    args = parser.parse_args()

    if args.verbose:
        logging.getLogger().setLevel(logging.DEBUG)

    try:
        config = Config.load(args.config)
    except FileNotFoundError as e:
        logger.error(f"Config file not found: {e}")
        sys.exit(1)
    except Exception as e:
        logger.error(f"Failed to load config: {e}")
        sys.exit(1)

    if args.test:
        test_mode(config)
    elif args.api_only:
        signal.signal(signal.SIGINT, signal_handler)
        signal.signal(signal.SIGTERM, signal_handler)
        run_api_server(config, "0.0.0.0", args.port)
    elif args.no_api:
        signal.signal(signal.SIGINT, signal_handler)
        signal.signal(signal.SIGTERM, signal_handler)
        run_daemon(config)
    else:
        run_full(config, args.port)


if __name__ == '__main__':
    main()
