
document.addEventListener("DOMContentLoaded", () => {

    const STORAGE_KEY = "avi_bot_observations";
    const DATA_MODE_KEY = "avi_bot_data_mode";

    // PAGE ELEMENTS
    const predictionTotal = document.getElementById("predictionTotal");
    const modelStatus = document.getElementById("modelStatus");
    const validationStatus = document.getElementById("validationStatus");

    const prediction2x = document.getElementById("prediction2x");
    const prediction5x = document.getElementById("prediction5x");
    const prediction10x = document.getElementById("prediction10x");

    const modelEvaluation = document.getElementById("modelEvaluation");

    // HISTORICAL DATA FROM FLASK
    const historicalBaseline = window.aviBotHistoricalBaseline;
    const statisticalFeatures = window.aviBotStatisticalFeatures;


    // LOAD RECORDED OBSERVATIONS AS FALLBACK
    function loadObservations() {

        try {
            const storedData = localStorage.getItem(STORAGE_KEY);

            if (!storedData) {
                return [];
            }

            const observations = JSON.parse(storedData);

            if (!Array.isArray(observations)) {
                return [];
            }

            return observations.filter(item => {

                return item &&
                    typeof item.multiplier === "number" &&
                    Number.isFinite(item.multiplier) &&
                    item.multiplier >= 1 &&
                    item.multiplier <= 1000000;

            });

        } catch (error) {

            console.error("Could not load observations:", error);
            return [];

        }
    }


    // DISPLAY FREQUENCY
    function displayFrequency(element, percentage) {

        if (!element) {
            return;
        }

        if (percentage === null || !Number.isFinite(percentage)) {
            element.textContent = "—";
            return;
        }

        element.textContent = percentage.toFixed(2) + "%";
    }


    // UPDATE MODEL STATUS
    function updateModelStatus() {

        if (modelStatus) {
            modelStatus.textContent = "Baseline only";
            modelStatus.classList.add("status-pending");
        }

        if (validationStatus) {
            validationStatus.textContent = "Not tested";
        }
    }


// UPDATE MODEL EVALUATION MESSAGE AND STATUS
function updateEvaluation(totalRounds, source, firstRecord, lastRecord) {

    if (!modelEvaluation) {
        return;
    }

    const evaluationIndicator = document.querySelector(
        ".evaluation-indicator"
    );

    function updateStatus(label) {
        if (evaluationIndicator) {
            evaluationIndicator.innerHTML =
                '<span class="evaluation-dot"></span>' + label;
        }
    }

    if (totalRounds === 0) {

        updateStatus("Evaluation pending");

        modelEvaluation.textContent =
            "No historical observations are available. Record or import game results " +
            "before the engine can calculate historical frequencies.";

        return;
    }

    if (source === "database") {

        updateStatus("Historical baseline established");

        let message =
            "AVI BOT has analysed " +
            totalRounds.toLocaleString() +
            " historical rounds from the imported SQLite dataset. " +
            "These statistics establish a historical baseline, not a prediction " +
            "of the next round. Out-of-sample machine-learning validation " +
            "has not yet been performed.";

        if (firstRecord && lastRecord) {
            message +=
                " Dataset coverage: " + firstRecord +
                " to " + lastRecord + ".";
        }

        modelEvaluation.textContent = message;
        return;
    }

    const dataMode = localStorage.getItem(DATA_MODE_KEY);

    if (dataMode === "demo") {

        updateStatus("Demonstration mode");

        modelEvaluation.textContent =
            "AVI BOT is analysing simulated demonstration data. " +
            "These results help verify statistical calculations but do not " +
            "represent real Aviator outcomes. Out-of-sample validation " +
            "has not been performed.";

        return;
    }

    updateStatus("Local baseline established");

    modelEvaluation.textContent =
        "AVI BOT has calculated historical frequencies from " +
        totalRounds.toLocaleString() +
        " locally recorded observations. These figures establish a statistical " +
        "baseline only. The model has not yet been validated against unseen rounds.";
}


    // USE THE HISTORICAL SQLITE DATABASE
    function runDatabaseBaseline() {

        if (
            !historicalBaseline ||
            historicalBaseline.available !== true ||
            !historicalBaseline.thresholds
        ) {
            return false;
        }

        const totalRounds = Number(historicalBaseline.total);

        if (!Number.isFinite(totalRounds) || totalRounds <= 0) {
            return false;
        }

        if (predictionTotal) {
            predictionTotal.textContent = totalRounds.toLocaleString();
        }

        const thresholds = historicalBaseline.thresholds;

        displayFrequency(
            prediction2x,
            Number(thresholds["2x"]?.percentage)
        );

        displayFrequency(
            prediction5x,
            Number(thresholds["5x"]?.percentage)
        );

        displayFrequency(
            prediction10x,
            Number(thresholds["10x"]?.percentage)
        );

        updateModelStatus();

        updateEvaluation(
            totalRounds,
            "database",
            historicalBaseline.first_record,
            historicalBaseline.last_record
        );

        return true;
    }


    // FALLBACK TO LOCAL OBSERVATIONS
    function runLocalBaseline() {

        const observations = loadObservations();
        const totalRounds = observations.length;

        if (predictionTotal) {
            predictionTotal.textContent = totalRounds.toLocaleString();
        }

        if (totalRounds === 0) {

            displayFrequency(prediction2x, null);
            displayFrequency(prediction5x, null);
            displayFrequency(prediction10x, null);

            updateModelStatus();
            updateEvaluation(0, "local");

            return;
        }

        const frequency2x =
            observations.filter(item => item.multiplier >= 2).length /
            totalRounds * 100;

        const frequency5x =
            observations.filter(item => item.multiplier >= 5).length /
            totalRounds * 100;

        const frequency10x =
            observations.filter(item => item.multiplier >= 10).length /
            totalRounds * 100;

        displayFrequency(prediction2x, frequency2x);
        displayFrequency(prediction5x, frequency5x);
        displayFrequency(prediction10x, frequency10x);

        updateModelStatus();
        updateEvaluation(totalRounds, "local");
    }


    // SHARED CHART STYLING
    const chartColors = [
        "#C5A46D",
        "#4FA783",
        "#7194B8",
        "#A89CC8"
    ];

    function getChartOptions(yAxisTitle, percentageAxis = false) {

        return {
            responsive: true,
            maintainAspectRatio: false,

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
                        padding: 20,
                        font: {
                            size: 11
                        }
                    }
                },

                tooltip: {
                    backgroundColor: "#11251F",
                    titleColor: "#E4CC9B",
                    bodyColor: "#F5EAD7",
                    borderColor: "rgba(197,164,109,0.5)",
                    borderWidth: 1,
                    padding: 12
                }
            },

            scales: {
                x: {
                    grid: {
                        color: "rgba(245,234,215,0.06)"
                    },
                    ticks: {
                        color: "#C9C1AD"
                    }
                },

                y: {
                    beginAtZero: true,
                    grid: {
                        color: "rgba(245,234,215,0.08)"
                    },
                    ticks: {
                        color: "#C9C1AD",
                        callback: percentageAxis
                            ? value => value + "%"
                            : undefined
                    },
                    title: {
                        display: true,
                        text: yAxisTitle,
                        color: "#C9C1AD"
                    }
                }
            }
        };
    }


    // CHART 01: PLATFORM THRESHOLD COMPARISON
    function renderPlatformThresholdChart(platforms) {

        const canvas = document.getElementById("platformThresholdChart");

        if (!canvas) {
            return;
        }

        const names = Object.keys(platforms);

        const datasets = [
            {
                label: "2x or higher",
                key: "2x",
                color: "#C5A46D"
            },
            {
                label: "5x or higher",
                key: "5x",
                color: "#4FA783"
            },
            {
                label: "10x or higher",
                key: "10x",
                color: "#7194B8"
            }
        ].map(item => ({
            label: item.label,

            data: names.map(name =>
                Number(platforms[name].thresholds[item.key])
            ),

            backgroundColor: item.color,
            borderColor: item.color,
            borderWidth: 1,
            borderRadius: 5
        }));

        new Chart(canvas, {
            type: "bar",

            data: {
                labels: names,
                datasets: datasets
            },

            options: {
                ...getChartOptions("Historical frequency", true),

                scales: {
                    ...getChartOptions("Historical frequency", true).scales,

                    y: {
                        ...getChartOptions("Historical frequency", true).scales.y,
                        max: 100
                    }
                }
            }
        });
    }


    // CHART 02: MULTIPLIER DISTRIBUTION
    function renderMultiplierDistributionChart(platforms) {

        const canvas = document.getElementById("multiplierDistributionChart");

        if (!canvas) {
            return;
        }

        const percentileLabels = [
            "25th percentile",
            "Median",
            "75th percentile",
            "90th percentile",
            "99th percentile"
        ];

        const percentileKeys = [
            "25",
            "50",
            "75",
            "90",
            "99"
        ];

        const names = Object.keys(platforms);

        const datasets = names.map((name, index) => {

            const stats = platforms[name];

            return {
                label: name,

                data: [
                    stats.percentiles["25"],
                    stats.median,
                    stats.percentiles["75"],
                    stats.percentiles["90"],
                    stats.percentiles["99"]
                ].map(value => {
                    const number = Number(value);
                    return Number.isFinite(number) && number > 0
                        ? number
                        : null;
                }),

                borderColor: chartColors[index % chartColors.length],
                backgroundColor: chartColors[index % chartColors.length],
                borderWidth: 2,
                tension: 0.3,
                pointRadius: 4,
                pointHoverRadius: 7,
                spanGaps: false
            };
        });

        new Chart(canvas, {
            type: "line",

            data: {
                labels: percentileLabels,
                datasets: datasets
            },

            options: {
                ...getChartOptions("Multiplier value (x)"),

                scales: {
                    ...getChartOptions("Multiplier value (x)").scales,

                    y: {
                        type: "logarithmic",
                        min: 1,
                        grid: {
                            color: "rgba(245,234,215,0.08)"
                        },
                        ticks: {
                            color: "#C9C1AD"
                        },
                        title: {
                            display: true,
                            text: "Multiplier value (x) — logarithmic scale",
                            color: "#C9C1AD"
                        }
                    }
                }
            }
        });
    }


    // CHART 03: RECENT 2X+ FREQUENCY
    function renderRecentFrequencyChart(platforms) {

        const canvas = document.getElementById("recentFrequencyChart");

        if (!canvas) {
            return;
        }

        const names = Object.keys(platforms);

        const datasets = [
            {
                label: "Overall history",
                key: "thresholds",
                color: "#C5A46D"
            },
            {
                label: "Recent 500 rounds",
                key: "recent_500",
                color: "#4FA783"
            },
            {
                label: "Recent 100 rounds",
                key: "recent_100",
                color: "#7194B8"
            }
        ].map(item => ({
            label: item.label,

            data: names.map(name =>
                Number(platforms[name][item.key]["2x"])
            ),

            backgroundColor: item.color,
            borderColor: item.color,
            borderWidth: 1,
            borderRadius: 5
        }));

        new Chart(canvas, {
            type: "bar",

            data: {
                labels: names,
                datasets: datasets
            },

            options: {
                ...getChartOptions("Rounds reaching 2x or higher", true),

                scales: {
                    ...getChartOptions("Rounds reaching 2x or higher", true).scales,

                    y: {
                        ...getChartOptions("Rounds reaching 2x or higher", true).scales.y,
                        max: 100
                    }
                }
            }
        });
    }


    // INITIALISE ALL THREE HISTORICAL CHARTS
    function renderHistoricalCharts() {

        if (
            !statisticalFeatures ||
            statisticalFeatures.available !== true ||
            !statisticalFeatures.platforms
        ) {
            console.warn("Historical chart data is unavailable.");
            return;
        }

        if (typeof Chart === "undefined") {
            console.error("Chart.js has not loaded.");
            return;
        }

        const platforms = statisticalFeatures.platforms;

        renderPlatformThresholdChart(platforms);
        renderMultiplierDistributionChart(platforms);
        renderRecentFrequencyChart(platforms);
    }


    // INITIALISE PREDICTION ENGINE
    function runPredictionEngine() {

        const databaseLoaded = runDatabaseBaseline();

        if (!databaseLoaded) {
            runLocalBaseline();
        }

        renderHistoricalCharts();
    }

    runPredictionEngine();

});


/* =========================================
   HISTORICAL MULTIPLIER DISTRIBUTION CHART
========================================= */

function renderHistoricalMultiplierDistributionChart() {

    const canvas = document.getElementById(
        "historicalMultiplierDistributionChart"
    );

    const distribution = window.aviBotMultiplierDistribution;

    if (!canvas || !distribution || !distribution.ranges) {
        return;
    }

    if (typeof Chart === "undefined") {
        console.error("Chart.js is not available.");
        return;
    }

    const historicalData = distribution;


    if (!historicalData || !historicalData.ranges) {
        console.error("Historical distribution data is unavailable.");
        return;
    }

    const labels = historicalData.ranges.map(item => item.label);
    const percentages = historicalData.ranges.map(
        item => Number(item.percentage)
    );
    const counts = historicalData.ranges.map(
        item => Number(item.count)
    );

    new Chart(canvas, {
        type: "bar",

        data: {
            labels: labels,

            datasets: [{
                label: "Historical frequency",
                data: percentages,

                backgroundColor: [
                    "#C5A46D",
                    "#B99A68",
                    "#A98A58",
                    "#D6BD8C",
                    "#C5A46D",
                    "#B99A68",
                    "#A98A58",
                    "#D6BD8C",
                    "#E4CC9B"
                ],

                borderColor: "#E4CC9B",
                borderWidth: 1,
                borderRadius: 5,
                barThickness: 22
            }]
        },

        options: {
            indexAxis: "y",
            responsive: true,
            maintainAspectRatio: false,

            interaction: {
                intersect: false,
                mode: "index"
            },

            plugins: {
                legend: {
                    display: false
                },

                tooltip: {
                    backgroundColor: "#0B1915",
                    titleColor: "#E4CC9B",
                    bodyColor: "#F5EAD7",
                    borderColor: "#C5A46D",
                    borderWidth: 1,

                    callbacks: {
                        label: function(context) {
                            const index = context.dataIndex;

                            return [
                                "Historical frequency: " +
                                    percentages[index] + "%",

                                "Recorded rounds: " +
                                    counts[index].toLocaleString()
                            ];
                        }
                    }
                }
            },

            scales: {
                x: {
                    beginAtZero: true,

                    title: {
                        display: true,
                        text: "Historical frequency (%)",
                        color: "#B7B8AF"
                    },

                    ticks: {
                        color: "#F5EAD7"
                    },

                    grid: {
                        color: "rgba(255,255,255,0.07)"
                    }
                },

                y: {
                    ticks: {
                        color: "#F5EAD7"
                    },

                    grid: {
                        display: false
                    }
                }
            }
        }
    });
}

document.addEventListener("DOMContentLoaded", function() {
    renderHistoricalMultiplierDistributionChart();
});
