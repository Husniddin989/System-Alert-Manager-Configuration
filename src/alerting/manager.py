import logging
import time
from typing import Dict, Optional
from ..config import Config
from ..collectors.base import MetricResult
from ..utils.formatter import format_alert_message
from .telegram import TelegramNotifier
from ..database import get_db

logger = logging.getLogger(__name__)


class AlertManager:
    def __init__(self, config: Config):
        self.config = config
        self.notifier = TelegramNotifier(
            bot_token=config.telegram.bot_token,
            chat_id=config.telegram.chat_id
        )
        self.last_alert_time: Dict[str, float] = {}
        self.last_alert_level: Dict[str, str] = {}

    def _get_metric_key(self, metric: MetricResult) -> str:
        return metric.name

    def _should_alert(self, metric_key: str, level: str) -> bool:
        now = time.time()
        last_time = self.last_alert_time.get(metric_key, 0)
        last_level = self.last_alert_level.get(metric_key, '')

        # Always alert if level escalated
        if level == 'CRITICAL' and last_level == 'WARNING':
            return True

        # Check cooldown
        if now - last_time < self.config.alert_cooldown:
            return False

        return True

    def _record_alert(self, metric_key: str, level: str):
        self.last_alert_time[metric_key] = time.time()
        self.last_alert_level[metric_key] = level

    def check_and_alert(self, metric: MetricResult) -> Optional[str]:
        # Skip non-percentage metrics (like disk_io, network)
        if metric.unit != '%':
            return None

        # Get base metric name for threshold lookup
        base_name = metric.name.split(':')[0] if ':' in metric.name else metric.name
        threshold = self.config.get_threshold(base_name)

        level = None
        threshold_value = None

        if metric.value >= threshold.critical:
            level = 'CRITICAL'
            threshold_value = threshold.critical
        elif metric.value >= threshold.warning:
            level = 'WARNING'
            threshold_value = threshold.warning
        else:
            # Clear last level if we're back to normal
            metric_key = self._get_metric_key(metric)
            if metric_key in self.last_alert_level:
                del self.last_alert_level[metric_key]
            return None

        metric_key = self._get_metric_key(metric)

        if not self._should_alert(metric_key, level):
            logger.debug(f"Skipping alert for {metric_key} (cooldown)")
            return None

        # Format and send alert
        message = format_alert_message(metric, level, threshold_value)

        if self.notifier.send_message(message):
            self._record_alert(metric_key, level)
            logger.info(f"Alert sent: {level} for {metric_key} ({metric.value:.1f}%)")

            # Save alert to database
            try:
                db = get_db()
                db.save_alert(
                    metric_name=metric_key,
                    level=level,
                    value=metric.value,
                    message=f"{level}: {metric_key} at {metric.value:.1f}%"
                )
            except Exception as e:
                logger.error(f"Failed to save alert to database: {e}")

            return level
        else:
            logger.error(f"Failed to send alert for {metric_key}")
            return None

    def test_connection(self) -> bool:
        return self.notifier.test_connection()

    def send_test_alert(self) -> bool:
        message = """🧪 <b>Test Alert</b>

━━━━━━━━━━━━━━━━━━━━━

✅ <b>Connection Successful!</b>

System Alert Manager is now
monitoring your server.

━━━━━━━━━━━━━━━━━━━━━

🤖 <i>Powered by AlertManager</i>"""
        return self.notifier.send_message(message)
