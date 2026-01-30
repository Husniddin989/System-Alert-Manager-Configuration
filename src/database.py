import sqlite3
import json
import logging
from datetime import datetime, timedelta
from typing import List, Dict, Any, Optional
from pathlib import Path
from contextlib import contextmanager

logger = logging.getLogger(__name__)


class MetricsDB:
    def __init__(self, db_path: str = "/app/data/metrics.db"):
        self.db_path = db_path
        Path(db_path).parent.mkdir(parents=True, exist_ok=True)
        self._init_db()

    @contextmanager
    def _get_connection(self):
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        try:
            yield conn
        finally:
            conn.close()

    def _init_db(self):
        """Initialize database tables."""
        with self._get_connection() as conn:
            cursor = conn.cursor()

            # Metrics history table
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS metrics_history (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    timestamp DATETIME DEFAULT CURRENT_TIMESTAMP,
                    metric_name TEXT NOT NULL,
                    value REAL NOT NULL,
                    unit TEXT,
                    status TEXT,
                    total REAL,
                    available REAL,
                    extra TEXT
                )
            """)

            # Top processes history
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS processes_history (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    timestamp DATETIME DEFAULT CURRENT_TIMESTAMP,
                    metric_name TEXT NOT NULL,
                    pid INTEGER,
                    name TEXT,
                    value REAL,
                    percent REAL
                )
            """)

            # Alerts history
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS alerts_history (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    timestamp DATETIME DEFAULT CURRENT_TIMESTAMP,
                    metric_name TEXT NOT NULL,
                    level TEXT,
                    value REAL,
                    message TEXT
                )
            """)

            # Create indexes for faster queries
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_metrics_timestamp ON metrics_history(timestamp)")
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_metrics_name ON metrics_history(metric_name)")
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_processes_timestamp ON processes_history(timestamp)")
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_alerts_timestamp ON alerts_history(timestamp)")

            conn.commit()
            logger.info(f"Database initialized at {self.db_path}")

    def save_metric(self, metric_name: str, value: float, unit: str = "%",
                   status: str = "ok", total: float = None, available: float = None,
                   extra: Dict = None, top_processes: List[Dict] = None):
        """Save a metric snapshot to database."""
        timestamp = datetime.now()

        with self._get_connection() as conn:
            cursor = conn.cursor()

            # Save metric
            cursor.execute("""
                INSERT INTO metrics_history (timestamp, metric_name, value, unit, status, total, available, extra)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                timestamp,
                metric_name,
                value,
                unit,
                status,
                total,
                available,
                json.dumps(extra) if extra else None
            ))

            # Save top processes
            if top_processes:
                for proc in top_processes:
                    cursor.execute("""
                        INSERT INTO processes_history (timestamp, metric_name, pid, name, value, percent)
                        VALUES (?, ?, ?, ?, ?, ?)
                    """, (
                        timestamp,
                        metric_name,
                        proc.get('pid'),
                        proc.get('name'),
                        proc.get('value'),
                        proc.get('percent')
                    ))

            conn.commit()

    def save_alert(self, metric_name: str, level: str, value: float, message: str):
        """Save alert to history."""
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                INSERT INTO alerts_history (metric_name, level, value, message)
                VALUES (?, ?, ?, ?)
            """, (metric_name, level, value, message))
            conn.commit()

    def get_metric_history(self, metric_name: str, hours: int = 24,
                          limit: int = 1000) -> List[Dict[str, Any]]:
        """Get metric history for specified time range."""
        since = datetime.now() - timedelta(hours=hours)

        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                SELECT timestamp, value, status, total, available, extra
                FROM metrics_history
                WHERE metric_name = ? AND timestamp >= ?
                ORDER BY timestamp ASC
                LIMIT ?
            """, (metric_name, since, limit))

            results = []
            for row in cursor.fetchall():
                results.append({
                    'timestamp': row['timestamp'],
                    'value': row['value'],
                    'status': row['status'],
                    'total': row['total'],
                    'available': row['available'],
                    'extra': json.loads(row['extra']) if row['extra'] else None
                })
            return results

    def get_all_metrics_history(self, hours: int = 24) -> Dict[str, List[Dict]]:
        """Get history for all metrics."""
        since = datetime.now() - timedelta(hours=hours)

        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                SELECT DISTINCT metric_name FROM metrics_history
                WHERE timestamp >= ?
            """, (since,))

            metrics = {}
            for row in cursor.fetchall():
                metric_name = row['metric_name']
                metrics[metric_name] = self.get_metric_history(metric_name, hours)

            return metrics

    def get_processes_at_time(self, metric_name: str, timestamp: str,
                             tolerance_minutes: int = 5) -> List[Dict]:
        """Get top processes at a specific time."""
        target_time = datetime.fromisoformat(timestamp)
        time_start = target_time - timedelta(minutes=tolerance_minutes)
        time_end = target_time + timedelta(minutes=tolerance_minutes)

        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                SELECT pid, name, value, percent, timestamp
                FROM processes_history
                WHERE metric_name = ? AND timestamp BETWEEN ? AND ?
                ORDER BY ABS(strftime('%s', timestamp) - strftime('%s', ?))
                LIMIT 10
            """, (metric_name, time_start, time_end, target_time))

            return [dict(row) for row in cursor.fetchall()]

    def get_alerts_history(self, hours: int = 24, limit: int = 100) -> List[Dict]:
        """Get alerts history."""
        since = datetime.now() - timedelta(hours=hours)

        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                SELECT timestamp, metric_name, level, value, message
                FROM alerts_history
                WHERE timestamp >= ?
                ORDER BY timestamp DESC
                LIMIT ?
            """, (since, limit))

            return [dict(row) for row in cursor.fetchall()]

    def get_stats(self, hours: int = 24) -> Dict[str, Any]:
        """Get database statistics."""
        since = datetime.now() - timedelta(hours=hours)

        with self._get_connection() as conn:
            cursor = conn.cursor()

            # Count metrics
            cursor.execute("""
                SELECT COUNT(*) as count FROM metrics_history WHERE timestamp >= ?
            """, (since,))
            metrics_count = cursor.fetchone()['count']

            # Count alerts
            cursor.execute("""
                SELECT COUNT(*) as count FROM alerts_history WHERE timestamp >= ?
            """, (since,))
            alerts_count = cursor.fetchone()['count']

            # Get peak values
            cursor.execute("""
                SELECT metric_name, MAX(value) as peak, AVG(value) as avg
                FROM metrics_history
                WHERE timestamp >= ? AND unit = '%'
                GROUP BY metric_name
            """, (since,))

            peaks = {}
            for row in cursor.fetchall():
                peaks[row['metric_name']] = {
                    'peak': round(row['peak'], 1),
                    'average': round(row['avg'], 1)
                }

            return {
                'metrics_count': metrics_count,
                'alerts_count': alerts_count,
                'peaks': peaks,
                'since': since.isoformat()
            }

    def cleanup_old_data(self, days: int = 7):
        """Remove data older than specified days."""
        cutoff = datetime.now() - timedelta(days=days)

        with self._get_connection() as conn:
            cursor = conn.cursor()

            cursor.execute("DELETE FROM metrics_history WHERE timestamp < ?", (cutoff,))
            metrics_deleted = cursor.rowcount

            cursor.execute("DELETE FROM processes_history WHERE timestamp < ?", (cutoff,))
            processes_deleted = cursor.rowcount

            cursor.execute("DELETE FROM alerts_history WHERE timestamp < ?", (cutoff,))
            alerts_deleted = cursor.rowcount

            conn.commit()

            logger.info(f"Cleanup: deleted {metrics_deleted} metrics, "
                       f"{processes_deleted} processes, {alerts_deleted} alerts")

            # Vacuum to reclaim space
            cursor.execute("VACUUM")


# Global instance
_db: Optional[MetricsDB] = None


def get_db() -> MetricsDB:
    global _db
    if _db is None:
        _db = MetricsDB()
    return _db


def init_db(db_path: str = "/app/data/metrics.db") -> MetricsDB:
    global _db
    _db = MetricsDB(db_path)
    return _db
