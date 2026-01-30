// System Alert Manager - Frontend JavaScript

class AlertManagerApp {
    constructor() {
        this.refreshInterval = 5000; // 5 seconds
        this.intervalId = null;
        this.currentSection = 'dashboard';
        this.historyHours = 1;
        this.charts = {};

        this.init();
    }

    init() {
        this.setupNavigation();
        this.setupTabs();
        this.setupButtons();
        this.setupTimeRange();
        this.loadData();
        this.startAutoRefresh();
    }

    // Navigation
    setupNavigation() {
        document.querySelectorAll('.nav-item').forEach(item => {
            item.addEventListener('click', (e) => {
                e.preventDefault();
                const section = item.dataset.section;
                this.switchSection(section);
            });
        });
    }

    switchSection(section) {
        // Update nav
        document.querySelectorAll('.nav-item').forEach(item => {
            item.classList.toggle('active', item.dataset.section === section);
        });

        // Update sections
        document.querySelectorAll('.section').forEach(sec => {
            sec.classList.toggle('hidden', !sec.id.includes(section));
        });

        // Update header
        const titles = {
            'dashboard': 'System Dashboard',
            'processes': 'Process Monitor',
            'history': 'History & Analytics',
            'config': 'Configuration',
            'alerts': 'Alert Management'
        };
        document.querySelector('.header-title h1').textContent = titles[section] || 'Dashboard';

        this.currentSection = section;

        // Load section-specific data
        if (section === 'config') {
            this.loadConfig();
        } else if (section === 'history') {
            this.loadHistory();
        }
    }

    // Tabs
    setupTabs() {
        document.querySelectorAll('.tab').forEach(tab => {
            tab.addEventListener('click', () => {
                const tabId = tab.dataset.tab;

                // Update tabs
                tab.parentElement.querySelectorAll('.tab').forEach(t => {
                    t.classList.toggle('active', t === tab);
                });

                // Update content
                document.querySelectorAll('.tab-content').forEach(content => {
                    content.classList.toggle('active', content.id === tabId);
                });
            });
        });
    }

    // Buttons
    setupButtons() {
        document.getElementById('refresh-btn').addEventListener('click', () => {
            this.loadData();
        });

        document.getElementById('test-alert-btn').addEventListener('click', () => {
            this.sendTestAlert();
        });
    }

    // Auto Refresh
    startAutoRefresh() {
        this.intervalId = setInterval(() => {
            this.loadData();
        }, this.refreshInterval);
    }

    stopAutoRefresh() {
        if (this.intervalId) {
            clearInterval(this.intervalId);
        }
    }

    // Load all data
    async loadData() {
        try {
            await Promise.all([
                this.loadHealth(),
                this.loadMetrics()
            ]);
            this.updateLastUpdate();
        } catch (error) {
            console.error('Error loading data:', error);
        }
    }

    // Load health status
    async loadHealth() {
        try {
            const response = await fetch('/health');
            const data = await response.json();

            const statusDot = document.querySelector('.status-dot');
            const statusText = document.querySelector('.status-text');
            const telegramStatus = document.getElementById('telegram-status');

            if (data.status === 'healthy') {
                statusDot.className = 'status-dot connected';
                statusText.textContent = 'Connected';
                telegramStatus.className = 'status-badge connected';
                telegramStatus.textContent = 'Connected';
            } else {
                statusDot.className = 'status-dot degraded';
                statusText.textContent = 'Degraded';
                telegramStatus.className = 'status-badge disconnected';
                telegramStatus.textContent = 'Disconnected';
            }
        } catch (error) {
            const statusDot = document.querySelector('.status-dot');
            const statusText = document.querySelector('.status-text');
            statusDot.className = 'status-dot error';
            statusText.textContent = 'Error';
        }
    }

    // Load metrics
    async loadMetrics() {
        try {
            const response = await fetch('/metrics');
            const metrics = await response.json();

            let cpuProcesses = [];
            let memoryProcesses = [];

            metrics.forEach(metric => {
                if (metric.name === 'cpu') {
                    this.updateMetricCard('cpu', metric);
                    cpuProcesses = metric.top_processes || [];
                } else if (metric.name === 'memory') {
                    this.updateMetricCard('memory', metric);
                    memoryProcesses = metric.top_processes || [];
                } else if (metric.name === 'swap') {
                    this.updateMetricCard('swap', metric);
                } else if (metric.name === 'network') {
                    this.updateNetworkCard(metric);
                } else if (metric.name.startsWith('disk:')) {
                    // Collect disk metrics
                }
            });

            // Update process tables
            this.updateProcessTable('cpu-process-list', cpuProcesses, 'cpu');
            this.updateProcessTable('memory-process-list', memoryProcesses, 'memory');

            // Load disk separately
            await this.loadDiskMetrics();

        } catch (error) {
            console.error('Error loading metrics:', error);
        }
    }

    // Update metric card
    updateMetricCard(type, metric) {
        const valueEl = document.getElementById(`${type}-value`);
        const progressEl = document.getElementById(`${type}-progress`);
        const statusEl = document.getElementById(`${type}-status`);
        const detailsEl = document.getElementById(`${type}-details`);

        if (valueEl) {
            valueEl.textContent = `${metric.value.toFixed(1)}%`;
        }

        if (progressEl) {
            progressEl.style.width = `${Math.min(metric.value, 100)}%`;
            progressEl.className = 'progress-fill';
            if (metric.status === 'warning') {
                progressEl.classList.add('warning');
            } else if (metric.status === 'critical') {
                progressEl.classList.add('critical');
            }
        }

        if (statusEl) {
            statusEl.textContent = metric.status.toUpperCase();
            statusEl.className = `card-status ${metric.status}`;
        }

        if (detailsEl) {
            let details = '';
            if (metric.total && metric.available) {
                const used = metric.total - metric.available;
                details = `
                    <span>Used: ${this.formatBytes(used)} / ${this.formatBytes(metric.total)}</span>
                    <span>Available: ${this.formatBytes(metric.available)}</span>
                `;
            } else if (metric.extra) {
                if (metric.extra.cores) {
                    details = `<span>Cores: ${metric.extra.cores}</span>`;
                }
                if (metric.extra.load_avg) {
                    details += `<span>Load: ${metric.extra.load_avg.join(', ')}</span>`;
                }
            }
            detailsEl.innerHTML = details;
        }
    }

    // Update network card
    updateNetworkCard(metric) {
        const sentEl = document.getElementById('network-sent');
        const recvEl = document.getElementById('network-recv');

        if (metric.extra) {
            if (sentEl) {
                sentEl.textContent = this.formatBytes(metric.extra.bytes_sent);
            }
            if (recvEl) {
                recvEl.textContent = this.formatBytes(metric.extra.bytes_recv);
            }
        }
    }

    // Load disk metrics
    async loadDiskMetrics() {
        try {
            const response = await fetch('/metrics/disk');
            const disks = await response.json();

            const diskList = document.getElementById('disk-list');

            if (disks.length === 0) {
                diskList.innerHTML = '<div class="loading">No disk data available</div>';
                return;
            }

            diskList.innerHTML = disks.map(disk => {
                const mountpoint = disk.name.replace('disk:', '');
                const progressClass = disk.status === 'critical' ? 'critical' :
                                     disk.status === 'warning' ? 'warning' : '';

                return `
                    <div class="disk-item">
                        <div class="disk-name">${mountpoint}</div>
                        <div class="disk-size">${disk.total ? this.formatBytes(disk.total) : '--'}</div>
                        <div class="disk-progress">
                            <div class="disk-progress-fill ${progressClass}"
                                 style="width: ${Math.min(disk.value, 100)}%"></div>
                        </div>
                        <div class="disk-percent">${disk.value.toFixed(1)}%</div>
                    </div>
                `;
            }).join('');

        } catch (error) {
            console.error('Error loading disk metrics:', error);
        }
    }

    // Update process table
    updateProcessTable(tableId, processes, type) {
        const tbody = document.getElementById(tableId);

        if (!processes || processes.length === 0) {
            tbody.innerHTML = '<tr><td colspan="4" class="loading">No process data</td></tr>';
            return;
        }

        tbody.innerHTML = processes.map((proc, index) => {
            const percent = proc.percent.toFixed(1);
            const value = type === 'cpu' ? `${percent}%` : this.formatBytes(proc.value);
            const barWidth = Math.min(proc.percent * 2, 100);

            return `
                <tr>
                    <td>${proc.pid}</td>
                    <td class="process-name">${proc.name}</td>
                    <td>${value}</td>
                    <td>
                        <div class="process-usage">
                            <div class="process-bar">
                                <div class="process-bar-fill" style="width: ${barWidth}%"></div>
                            </div>
                            <span class="process-percent">${percent}%</span>
                        </div>
                    </td>
                </tr>
            `;
        }).join('');
    }

    // Load configuration
    async loadConfig() {
        try {
            const response = await fetch('/config');
            const config = await response.json();

            // Update info
            document.getElementById('check-interval').textContent = `${config.check_interval} seconds`;
            document.getElementById('alert-cooldown').textContent = `${config.alert_cooldown} seconds`;
            document.getElementById('top-processes').textContent = config.top_processes;

            // Update thresholds
            const configGrid = document.getElementById('config-grid');
            configGrid.innerHTML = Object.entries(config.thresholds).map(([name, threshold]) => `
                <div class="config-item">
                    <div class="config-item-title">${name}</div>
                    <div class="config-field">
                        <span class="config-label">Warning</span>
                        <input type="number" class="config-input"
                               data-metric="${name}" data-type="warning"
                               value="${threshold.warning}" min="0" max="100">
                    </div>
                    <div class="config-field">
                        <span class="config-label">Critical</span>
                        <input type="number" class="config-input"
                               data-metric="${name}" data-type="critical"
                               value="${threshold.critical}" min="0" max="100">
                    </div>
                </div>
            `).join('');

            // Add change listeners
            configGrid.querySelectorAll('.config-input').forEach(input => {
                input.addEventListener('change', (e) => {
                    this.updateThreshold(
                        e.target.dataset.metric,
                        e.target.dataset.type,
                        parseInt(e.target.value)
                    );
                });
            });

        } catch (error) {
            console.error('Error loading config:', error);
        }
    }

    // Update threshold
    async updateThreshold(metric, type, value) {
        try {
            const body = {};
            body[type] = value;

            const response = await fetch(`/config/thresholds/${metric}`, {
                method: 'PATCH',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify(body)
            });

            const result = await response.json();

            if (result.success) {
                console.log(`Updated ${metric} ${type} to ${value}`);
            }
        } catch (error) {
            console.error('Error updating threshold:', error);
        }
    }

    // Send test alert
    async sendTestAlert() {
        const btn = document.getElementById('test-alert-btn');
        const resultEl = document.getElementById('alert-result');

        btn.disabled = true;
        btn.innerHTML = '<span class="btn-icon">⏳</span> Sending...';
        resultEl.classList.add('hidden');

        try {
            const response = await fetch('/alerts/test', { method: 'POST' });
            const result = await response.json();

            resultEl.classList.remove('hidden', 'success', 'error');
            resultEl.classList.add(result.success ? 'success' : 'error');
            resultEl.textContent = result.message;

        } catch (error) {
            resultEl.classList.remove('hidden', 'success');
            resultEl.classList.add('error');
            resultEl.textContent = 'Failed to send test alert';
        } finally {
            btn.disabled = false;
            btn.innerHTML = '<span class="btn-icon">🧪</span> Send Test Alert';
        }
    }

    // Update last update time
    updateLastUpdate() {
        const now = new Date();
        const time = now.toLocaleTimeString();
        document.getElementById('last-update').textContent = `Last update: ${time}`;
    }

    // Format bytes to human readable
    formatBytes(bytes) {
        if (bytes === 0 || bytes === null || bytes === undefined) return '0 B';

        const k = 1024;
        const sizes = ['B', 'KB', 'MB', 'GB', 'TB'];
        const i = Math.floor(Math.log(bytes) / Math.log(k));

        return `${parseFloat((bytes / Math.pow(k, i)).toFixed(1))} ${sizes[i]}`;
    }

    // Setup time range buttons
    setupTimeRange() {
        document.querySelectorAll('.time-btn').forEach(btn => {
            btn.addEventListener('click', () => {
                document.querySelectorAll('.time-btn').forEach(b => b.classList.remove('active'));
                btn.classList.add('active');
                this.historyHours = parseInt(btn.dataset.hours);
                this.loadHistory();
            });
        });
    }

    // Load history data
    async loadHistory() {
        try {
            await Promise.all([
                this.loadStats(),
                this.loadHistoryCharts(),
                this.loadAlertsHistory()
            ]);
        } catch (error) {
            console.error('Error loading history:', error);
        }
    }

    // Load stats
    async loadStats() {
        try {
            const response = await fetch(`/stats?hours=${this.historyHours}`);
            const stats = await response.json();

            document.getElementById('stat-metrics').textContent = stats.metrics_count.toLocaleString();
            document.getElementById('stat-alerts').textContent = stats.alerts_count.toLocaleString();

            if (stats.peaks.cpu) {
                document.getElementById('stat-cpu-peak').textContent = `${stats.peaks.cpu.peak}%`;
            }
            if (stats.peaks.memory) {
                document.getElementById('stat-memory-peak').textContent = `${stats.peaks.memory.peak}%`;
            }
        } catch (error) {
            console.error('Error loading stats:', error);
        }
    }

    // Load and render history charts
    async loadHistoryCharts() {
        try {
            const response = await fetch(`/history?hours=${this.historyHours}`);
            const data = await response.json();

            // CPU Chart
            if (data.cpu) {
                this.renderChart('cpu-chart', 'CPU Usage', data.cpu, '#6366f1');
            }

            // Memory Chart
            if (data.memory) {
                this.renderChart('memory-chart', 'Memory Usage', data.memory, '#8b5cf6');
            }
        } catch (error) {
            console.error('Error loading history charts:', error);
        }
    }

    // Render chart
    renderChart(canvasId, label, data, color) {
        const ctx = document.getElementById(canvasId);
        if (!ctx) return;

        // Destroy existing chart
        if (this.charts[canvasId]) {
            this.charts[canvasId].destroy();
        }

        const chartData = data.map(d => ({
            x: new Date(d.timestamp),
            y: d.value
        }));

        this.charts[canvasId] = new Chart(ctx, {
            type: 'line',
            data: {
                datasets: [{
                    label: label,
                    data: chartData,
                    borderColor: color,
                    backgroundColor: color + '20',
                    fill: true,
                    tension: 0.3,
                    pointRadius: 0,
                    pointHoverRadius: 4,
                    borderWidth: 2
                }]
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                interaction: {
                    intersect: false,
                    mode: 'index'
                },
                plugins: {
                    legend: {
                        display: false
                    },
                    tooltip: {
                        backgroundColor: '#1a1a2e',
                        titleColor: '#e4e4e7',
                        bodyColor: '#a1a1aa',
                        borderColor: '#27272a',
                        borderWidth: 1,
                        padding: 12,
                        displayColors: false,
                        callbacks: {
                            title: (items) => {
                                const date = new Date(items[0].parsed.x);
                                return date.toLocaleString();
                            },
                            label: (item) => {
                                return `${label}: ${item.parsed.y.toFixed(1)}%`;
                            }
                        }
                    }
                },
                scales: {
                    x: {
                        type: 'time',
                        time: {
                            displayFormats: {
                                minute: 'HH:mm',
                                hour: 'HH:mm',
                                day: 'MMM d'
                            }
                        },
                        grid: {
                            color: '#27272a'
                        },
                        ticks: {
                            color: '#71717a',
                            maxTicksLimit: 8
                        }
                    },
                    y: {
                        min: 0,
                        max: 100,
                        grid: {
                            color: '#27272a'
                        },
                        ticks: {
                            color: '#71717a',
                            callback: (value) => value + '%'
                        }
                    }
                }
            }
        });
    }

    // Load alerts history
    async loadAlertsHistory() {
        try {
            const response = await fetch(`/history/alerts?hours=${this.historyHours}`);
            const alerts = await response.json();

            const alertsList = document.getElementById('alerts-history-list');

            if (alerts.length === 0) {
                alertsList.innerHTML = '<div class="no-alerts">No alerts in this time period</div>';
                return;
            }

            alertsList.innerHTML = alerts.map(alert => {
                const date = new Date(alert.timestamp);
                const timeStr = date.toLocaleString();

                return `
                    <div class="alert-item">
                        <span class="alert-time">${timeStr}</span>
                        <span class="alert-level ${alert.level.toLowerCase()}">${alert.level}</span>
                        <span class="alert-metric">${alert.metric_name}</span>
                        <span class="alert-value">${alert.value.toFixed(1)}%</span>
                    </div>
                `;
            }).join('');

        } catch (error) {
            console.error('Error loading alerts history:', error);
            document.getElementById('alerts-history-list').innerHTML =
                '<div class="no-alerts">Error loading alerts</div>';
        }
    }
}

// Initialize app when DOM is ready
document.addEventListener('DOMContentLoaded', () => {
    window.app = new AlertManagerApp();
});
