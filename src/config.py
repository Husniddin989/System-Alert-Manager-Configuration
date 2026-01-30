import os
import yaml
from dataclasses import dataclass, field
from typing import Dict, Optional


@dataclass
class TelegramConfig:
    bot_token: str
    chat_id: str


@dataclass
class ThresholdConfig:
    warning: int
    critical: int


@dataclass
class Config:
    telegram: TelegramConfig
    thresholds: Dict[str, ThresholdConfig]
    check_interval: int = 30
    alert_cooldown: int = 300
    top_processes: int = 5

    @classmethod
    def load(cls, config_path: Optional[str] = None) -> 'Config':
        if config_path is None:
            config_path = os.environ.get(
                'ALERTMANAGER_CONFIG',
                os.path.join(os.path.dirname(os.path.dirname(__file__)), 'config.yaml')
            )

        with open(config_path, 'r') as f:
            data = yaml.safe_load(f)

        telegram = TelegramConfig(
            bot_token=os.environ.get('TELEGRAM_BOT_TOKEN', data['telegram']['bot_token']),
            chat_id=os.environ.get('TELEGRAM_CHAT_ID', data['telegram']['chat_id'])
        )

        thresholds = {}
        for name, values in data.get('thresholds', {}).items():
            thresholds[name] = ThresholdConfig(
                warning=values.get('warning', 70),
                critical=values.get('critical', 90)
            )

        return cls(
            telegram=telegram,
            thresholds=thresholds,
            check_interval=data.get('check_interval', 30),
            alert_cooldown=data.get('alert_cooldown', 300),
            top_processes=data.get('top_processes', 5)
        )

    def get_threshold(self, metric: str) -> ThresholdConfig:
        return self.thresholds.get(metric, ThresholdConfig(warning=70, critical=90))
