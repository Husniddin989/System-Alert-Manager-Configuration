import socket
from datetime import datetime
from typing import List
from ..collectors.base import MetricResult, ProcessInfo


def format_bytes(bytes_value: float) -> str:
    for unit in ['B', 'KB', 'MB', 'GB', 'TB']:
        if abs(bytes_value) < 1024.0:
            return f"{bytes_value:.1f} {unit}"
        bytes_value /= 1024.0
    return f"{bytes_value:.1f} PB"


def get_level_header(level: str, metric_name: str, value: float) -> str:
    if level == 'CRITICAL':
        return f"🚨 <b>CRITICAL ALERT</b> 🚨\n\n🔴 <b>{metric_name}</b> — <code>{value:.1f}%</code>"
    else:
        return f"⚠️ <b>WARNING</b>\n\n🟡 <b>{metric_name}</b> — <code>{value:.1f}%</code>"


def create_progress_bar(percent: float, width: int = 10) -> str:
    filled = int(percent / 100 * width)
    empty = width - filled
    bar = "█" * filled + "░" * empty
    return f"<code>[{bar}]</code>"


def format_process_list(processes: List[ProcessInfo], metric_type: str = 'memory') -> str:
    if not processes:
        return ""

    lines = []
    for i, proc in enumerate(processes, 1):
        if metric_type == 'memory':
            value_str = format_bytes(proc.value)
            lines.append(f"  <code>{i:2}.</code> {proc.name}\n       └─ {value_str} ({proc.percent:.1f}%)")
        else:
            lines.append(f"  <code>{i:2}.</code> {proc.name}\n       └─ <b>{proc.percent:.1f}%</b> CPU")

    return "\n".join(lines)


def format_alert_message(
    metric: MetricResult,
    level: str,
    threshold: float
) -> str:
    hostname = socket.gethostname()
    timestamp = datetime.now().strftime('%Y-%m-%d %H:%M:%S')

    # Metric name formatting
    metric_name = metric.name.upper()
    if metric.name.startswith('disk:'):
        path = metric.name.split(':')[1]
        metric_name = f"DISK ({path})"

    # Header with level
    message = get_level_header(level, metric_name, metric.value)
    message += "\n"
    message += create_progress_bar(metric.value)
    message += "\n\n"

    # Divider
    message += "━━━━━━━━━━━━━━━━━━━━━\n\n"

    # Stats section
    message += "📊 <b>Statistics</b>\n\n"

    if metric.total and metric.available:
        used = metric.total - metric.available
        message += f"  • Used:      <code>{format_bytes(used)}</code>\n"
        message += f"  • Total:     <code>{format_bytes(metric.total)}</code>\n"
        message += f"  • Available: <code>{format_bytes(metric.available)}</code>\n"
    else:
        message += f"  • Current:   <code>{metric.value:.1f}%</code>\n"
        message += f"  • Threshold: <code>{threshold:.1f}%</code>\n"

    # Extra info for CPU
    if metric.extra:
        if 'load_1m' in metric.extra:
            message += f"\n  • Load Avg:  <code>{metric.extra['load_1m']:.2f}</code> / "
            message += f"<code>{metric.extra['load_5m']:.2f}</code> / "
            message += f"<code>{metric.extra['load_15m']:.2f}</code>\n"
        if 'cores' in metric.extra:
            message += f"  • CPU Cores: <code>{metric.extra['cores']}</code>\n"

    # Top processes
    if metric.top_processes:
        metric_type = 'cpu' if metric.name == 'cpu' else 'memory'
        proc_list = format_process_list(metric.top_processes, metric_type)
        if proc_list:
            message += "\n━━━━━━━━━━━━━━━━━━━━━\n\n"
            message += f"📋 <b>Top {len(metric.top_processes)} Processes</b>\n\n"
            message += proc_list
            message += "\n"

    # Footer
    message += "\n━━━━━━━━━━━━━━━━━━━━━\n\n"
    message += f"🖥 <code>{hostname}</code>\n"
    message += f"🕐 <code>{timestamp}</code>"

    return message
