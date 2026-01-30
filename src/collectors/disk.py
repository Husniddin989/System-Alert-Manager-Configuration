import psutil
from typing import List
from .base import BaseCollector, MetricResult

# Skip these mount point patterns
SKIP_PATTERNS = [
    '/snap/', '/boot/efi', '/docker/', '/volumes/', '/hostfs/',
    '/sys/', '/proc/', '/dev/', '/run/', '/mnt/machines/'
]

# Only include these filesystem types
VALID_FSTYPES = ['ext4', 'ext3', 'xfs', 'btrfs', 'zfs', 'apfs', 'hfs', 'ntfs', 'vfat']


class DiskCollector(BaseCollector):
    def collect(self, top_n: int = 5) -> List[MetricResult]:
        results = []
        seen_devices = set()

        for partition in psutil.disk_partitions(all=False):
            # Skip if already seen this device
            if partition.device in seen_devices:
                continue

            # Skip patterns
            if any(pattern in partition.mountpoint for pattern in SKIP_PATTERNS):
                continue

            # Skip if not a real filesystem
            if partition.fstype and partition.fstype.lower() not in VALID_FSTYPES:
                if partition.fstype not in ['', 'unknown']:
                    continue

            try:
                usage = psutil.disk_usage(partition.mountpoint)
                # Skip very small partitions (< 1GB)
                if usage.total < 1024 * 1024 * 1024:
                    continue

                seen_devices.add(partition.device)
                results.append(MetricResult(
                    name=f'disk:{partition.mountpoint}',
                    value=usage.percent,
                    total=usage.total,
                    available=usage.free,
                    unit='%',
                    extra={
                        'device': partition.device,
                        'fstype': partition.fstype,
                        'mountpoint': partition.mountpoint
                    }
                ))
            except (PermissionError, OSError):
                continue

        # If no valid partitions found, try root
        if not results:
            try:
                usage = psutil.disk_usage('/')
                results.append(MetricResult(
                    name='disk:/',
                    value=usage.percent,
                    total=usage.total,
                    available=usage.free,
                    unit='%',
                    extra={
                        'device': 'root',
                        'fstype': 'unknown',
                        'mountpoint': '/'
                    }
                ))
            except (PermissionError, OSError):
                pass

        # Disk I/O
        try:
            io = psutil.disk_io_counters()
            if io:
                results.append(MetricResult(
                    name='disk_io',
                    value=0,
                    unit='bytes',
                    extra={
                        'read_bytes': io.read_bytes,
                        'write_bytes': io.write_bytes,
                        'read_count': io.read_count,
                        'write_count': io.write_count
                    }
                ))
        except Exception:
            pass

        return results
