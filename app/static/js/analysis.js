
document.addEventListener("DOMContentLoaded", () => {

    const STORAGE_KEY = "avi_bot_observations";

    // Main statistics
    const totalElement = document.getElementById("analysisTotal");
    const averageElement = document.getElementById("analysisAverage");
    const medianElement = document.getElementById("analysisMedian");
    const highestElement = document.getElementById("analysisHighest");

    // Historical classifications
    const lowElement = document.getElementById("lowCount");
    const mediumElement = document.getElementById("mediumCount");
    const highElement = document.getElementById("highCount");

    const chartElement = document.getElementById("distributionChart");
    const insightElement = document.getElementById("analysisInsight");

    // Threshold frequency elements
    const thresholds = [
        { value: 1.5, percentage: "freq15", count: "freq15Count" },
        { value: 2, percentage: "freq2", count: "freq2Count" },
        { value: 5, percentage: "freq5", count: "freq5Count" },
        { value: 10, percentage: "freq10", count: "freq10Count" }
    ];

    const recentAverageElement =
        document.getElementById("recentAverage");

    const recentTwoXElement =
        document.getElementById("recentTwoX");

    function loadObservations() {
        try {
            const saved = JSON.parse(
                localStorage.getItem(STORAGE_KEY) || "[]"
            );

            if (!Array.isArray(saved)) return [];

            return saved.filter(item =>
                item &&
                typeof item.multiplier === "number" &&
                Number.isFinite(item.multiplier) &&
                item.multiplier >= 1
            );

        } catch (error) {
            console.error("Could not read observations:", error);
            return [];
        }
    }

    function calculateMedian(values) {
        if (!values.length) return null;

        const sorted = [...values].sort((a, b) => a - b);
        const middle = Math.floor(sorted.length / 2);

        return sorted.length % 2 === 0
            ? (sorted[middle - 1] + sorted[middle]) / 2
            : sorted[middle];
    }

    function display(id, value) {
        const element = document.getElementById(id);

        if (element) {
            element.textContent = value;
        }
    }

    function renderDistribution(low, medium, high, total) {

        if (!chartElement) return;

        const categories = [
            { name: "Below 2x", count: low },
            { name: "2x to 9.99x", count: medium },
            { name: "10x and above", count: high }
        ];

        chartElement.innerHTML = "";

        categories.forEach(category => {

            const percentage = (category.count / total) * 100;

            const row = document.createElement("div");
            row.className = "distribution-row";

            const heading = document.createElement("div");
            heading.className = "distribution-heading";

            const name = document.createElement("span");
            name.textContent = category.name;

            const count = document.createElement("strong");
            count.textContent =
                `${category.count} (${percentage.toFixed(1)}%)`;

            heading.append(name, count);

            const track = document.createElement("div");
            track.className = "distribution-track";

            const bar = document.createElement("div");
            bar.className = "distribution-bar";
            bar.style.width = percentage + "%";

            track.appendChild(bar);
            row.append(heading, track);

            chartElement.appendChild(row);
        });
    }

    // Calculate how frequently thresholds were reached
    function analyseThresholds(values) {

        const total = values.length;

        thresholds.forEach(threshold => {

            const reached = values.filter(
                multiplier => multiplier >= threshold.value
            ).length;

            const percentage = (reached / total) * 100;

            display(
                threshold.percentage,
                percentage.toFixed(1) + "%"
            );

            display(
                threshold.count,
                `${reached} of ${total} rounds`
            );
        });
    }

    // Compare the latest 20 observations with the full history
    function analyseRecentRounds(values) {

        const recent = values.slice(-20);

        if (!recent.length) {
            display("recentAverage", "—");
            display("recentTwoX", "—");
            return;
        }

        const average = recent.reduce(
            (sum, value) => sum + value, 0
        ) / recent.length;

        const reachedTwoX = recent.filter(
            value => value >= 2
        ).length;

        const percentage = (reachedTwoX / recent.length) * 100;

        display(
            "recentAverage",
            average.toFixed(2) + "x"
        );

        display(
            "recentTwoX",
            `${percentage.toFixed(1)}% (${reachedTwoX}/${recent.length})`
        );
    }

    function runAnalysis() {

        const observations = loadObservations();

        const values = observations.map(
            item => item.multiplier
        );

        const total = values.length;

        if (!total) {

            [
                "analysisTotal",
                "lowCount",
                "mediumCount",
                "highCount"
            ].forEach(id => display(id, "0"));

            [
                "analysisAverage",
                "analysisMedian",
                "analysisHighest",
                "recentAverage",
                "recentTwoX"
            ].forEach(id => display(id, "—"));

            thresholds.forEach(item => {
                display(item.percentage, "—");
                display(item.count, "0 rounds");
            });

            if (chartElement) {
                chartElement.textContent =
                    "No observations available yet.";
            }

            if (insightElement) {
                insightElement.textContent =
                    "Record more rounds to begin historical analysis.";
            }

            return;
        }

        // Core statistics
        const sum = values.reduce(
            (total, value) => total + value, 0
        );

        const average = sum / total;
        const median = calculateMedian(values);
        const highest = Math.max(...values);

        const low = values.filter(value => value < 2).length;

        const medium = values.filter(
            value => value >= 2 && value < 10
        ).length;

        const high = values.filter(value => value >= 10).length;

        display("analysisTotal", total);
        display("analysisAverage", average.toFixed(2) + "x");
        display("analysisMedian", median.toFixed(2) + "x");
        display("analysisHighest", highest.toFixed(2) + "x");

        display("lowCount", low);
        display("mediumCount", medium);
        display("highCount", high);

        renderDistribution(low, medium, high, total);

        analyseThresholds(values);
        analyseRecentRounds(values);

        const lowPercentage = (low / total) * 100;

        if (insightElement) {
            insightElement.textContent =
                `${total} rounds analysed. ` +
                `${lowPercentage.toFixed(1)}% ended below 2x. ` +
                `The latest ${Math.min(total, 20)} rounds are also compared ` +
                `with the complete recorded history. ` +
                "These are historical measurements, not future predictions.";
        }

        console.log("AVI BOT analysis completed:", {
            total,
            average,
            median,
            highest
        });
    }
    runAnalysis();

    // Historical database daily average chart

function renderHistoricalDailyChart() {

    const canvas = document.getElementById("historicalDailyChart");

    if (!canvas || typeof Chart === "undefined") {
        return;
    }

    const chartData = window.historicalDailyChartData;

    if (!chartData || !chartData.labels || !chartData.datasets) {
        return;
    }

    const platformColors = [
        "#C5A46D",
        "#4FA783",
        "#79AFC4",
        "#B39AD8"
    ];

    new Chart(canvas, {
        type: "line",

        data: {
            labels: chartData.labels,

            datasets: chartData.datasets.map((dataset, index) => ({
                label: dataset.label,
                data: dataset.data,
                borderColor: platformColors[index % platformColors.length],
                backgroundColor: platformColors[index % platformColors.length],
                borderWidth: 2.5,
                tension: 0.25,
                spanGaps: false,
                fill: false,
                pointRadius: 2,
                pointHoverRadius: 6,
                pointBackgroundColor: "#172923",
                pointBorderWidth: 2,
                pointHoverBorderWidth: 3
            }))
        },

        options: {
            responsive: true,
            maintainAspectRatio: false,
            animation: false,

            interaction: {
                intersect: false,
                mode: "index"
            },

            plugins: {
                legend: {
                    position: "bottom",
                    labels: {
                        color: "#F5EAD7",
                        usePointStyle: true,
                        pointStyle: "circle",
                        padding: 24,
                        font: {
                            family: "DM Sans",
                            size: 12,
                            weight: "600"
                        }
                    }
                },

                tooltip: {
                    backgroundColor: "#10221C",
                    titleColor: "#E4CC9B",
                    bodyColor: "#F5EAD7",
                    borderColor: "rgba(197,164,109,0.55)",
                    borderWidth: 1,
                    padding: 13,
                    cornerRadius: 8,

                    titleFont: {
                        family: "DM Sans",
                        weight: "700"
                    },

                    bodyFont: {
                        family: "DM Sans",
                        size: 12
                    },

                    callbacks: {
                        label: function(context) {
                            const value = context.parsed.y;

                            return context.dataset.label + ": " +
                                (value === null ? "No data" : value.toFixed(2) + "x");
                        }
                    }
                }
            },

            scales: {
                x: {
                    border: {
                        color: "rgba(197,164,109,0.25)"
                    },

                    ticks: {
                        color: "#B7B8AF",
                        maxTicksLimit: 12,
                        font: {
                            family: "DM Sans",
                            size: 10
                        }
                    },

                    grid: {
                        display: false
                    }
                },

                y: {
                    beginAtZero: true,

                    border: {
                        display: false
                    },

                    title: {
                        display: true,
                        text: "Average multiplier (x)",
                        color: "#C5A46D",
                        font: {
                            family: "DM Sans",
                            weight: "600",
                            size: 11
                        }
                    },

                    ticks: {
                        color: "#B7B8AF",
                        font: {
                            family: "DM Sans",
                            size: 10
                        }
                    },

                    grid: {
                        color: "rgba(245,234,215,0.07)"
                    }
                }
            }
        }
    });
}

    renderHistoricalDailyChart();

});
