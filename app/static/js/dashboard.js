
document.addEventListener("DOMContentLoaded", () => {

    // --------------------------------
    // ELEMENT REFERENCES
    // --------------------------------

    const totalRounds = document.getElementById("totalRounds");
    const averageMultiplier = document.getElementById("averageMultiplier");
    const highestMultiplier = document.getElementById("highestMultiplier");

    const chartRoundCount = document.getElementById("chartRoundCount");
    const chartAverage = document.getElementById("chartAverage");

    const historyTable = document.getElementById("historyTable");
    const chartArea = document.getElementById("chartArea");

    const multiplierForm = document.getElementById("multiplierForm");
    const multiplierInput = document.getElementById("multiplierInput");
    const formMessage = document.getElementById("formMessage");

    const lastObservation = document.getElementById("lastObservation");

    const menuButton = document.getElementById("menuButton");
    const closeSidebar = document.getElementById("closeSidebar");
    const sidebar = document.getElementById("sidebar");
    const sidebarOverlay = document.getElementById("sidebarOverlay");

    const manualEntryButton = document.getElementById("manualEntryButton");
    const clearHistoryButton = document.getElementById("clearHistoryButton");

    // --------------------------------
    // DATA STORAGE
    // --------------------------------

    const STORAGE_KEY = "avi_bot_observations";

    let observations = [];

    try {
        const savedData = JSON.parse(
            localStorage.getItem(STORAGE_KEY) || "[]"
        );

        if (Array.isArray(savedData)) {
            observations = savedData.filter(item =>
                item &&
                Number.isFinite(Number(item.multiplier)) &&
                Number(item.multiplier) >= 1 &&
                Number(item.multiplier) <= 1000000 &&
                typeof item.time === "string"
            );
        }
    } catch (error) {
        console.error("Could not load saved observations:", error);
        observations = [];
    }

    function saveObservations() {
        try {
            localStorage.setItem(
                STORAGE_KEY,
                JSON.stringify(observations)
            );
        } catch (error) {
            console.error("Could not save observations:", error);
            formMessage.textContent = "Storage unavailable. Changes may not persist.";
        }
    }

    // --------------------------------
    // DATE
    // --------------------------------

    function updateDate() {
        const dateElement = document.getElementById("currentDate");

        dateElement.textContent = new Intl.DateTimeFormat(
            "en-KE",
            {
                weekday: "long",
                day: "numeric",
                month: "long",
                year: "numeric"
            }
        ).format(new Date());
    }

    // --------------------------------
    // CLASSIFICATION
    // --------------------------------

    function classifyMultiplier(value) {

        if (value < 2) {
            return "Low";
        }

        if (value < 10) {
            return "Medium";
        }

        return "High";
    }

    // These are descriptive categories,
    // not predictions of future outcomes.

    // --------------------------------
    // STATISTICS
    // --------------------------------

    function calculateStatistics() {

        if (observations.length === 0) {
            return {
                total: 0,
                average: 0,
                highest: 0
            };
        }

        const values = observations.map(
            item => Number(item.multiplier)
        );

        const total = values.length;

        const sum = values.reduce(
            (accumulator, value) => accumulator + value,
            0
        );

        return {
            total,
            average: sum / total,
            highest: Math.max(...values)
        };
    }

    // --------------------------------
    // DASHBOARD METRICS
    // --------------------------------

    function updateMetrics() {

        const stats = calculateStatistics();

        totalRounds.textContent = stats.total;

        averageMultiplier.textContent =
            stats.total ? stats.average.toFixed(2) + "x" : "—";

        highestMultiplier.textContent =
            stats.total ? stats.highest.toFixed(2) + "x" : "—";

        chartRoundCount.textContent = stats.total;

        chartAverage.textContent =
            stats.total ? stats.average.toFixed(2) + "x" : "—";

        if (observations.length > 0) {
            lastObservation.textContent =
                observations[observations.length - 1].time;
        } else {
            lastObservation.textContent = "None";
        }
    }

    // --------------------------------
    // HISTORY TABLE
    // --------------------------------

    function renderHistory() {

        historyTable.innerHTML = "";

        if (observations.length === 0) {

            const row = document.createElement("tr");
            const cell = document.createElement("td");

            cell.colSpan = 4;
            cell.className = "empty-row";
            cell.textContent = "No game results recorded yet.";

            row.appendChild(cell);
            historyTable.appendChild(row);

            return;
        }

        const recent = observations.slice(-15).reverse();

        recent.forEach((item, index) => {

            const row = document.createElement("tr");

            const roundCell = document.createElement("td");
            const multiplierCell = document.createElement("td");
            const classificationCell = document.createElement("td");
            const timeCell = document.createElement("td");

            const originalIndex =
                observations.length - 1 -
                observations.slice().reverse().indexOf(item);

            roundCell.textContent = "#" + (originalIndex + 1);

            multiplierCell.textContent =
                Number(item.multiplier).toFixed(2) + "x";

            multiplierCell.className = "multiplier-value";

            const tag = document.createElement("span");

            tag.className = "classification";
            tag.textContent = classifyMultiplier(
                Number(item.multiplier)
            );

            classificationCell.appendChild(tag);

            timeCell.textContent = item.time;

            row.append(
                roundCell,
                multiplierCell,
                classificationCell,
                timeCell
            );

            historyTable.appendChild(row);

        });
    }

    // --------------------------------
    // CHART
    // --------------------------------

    function renderChart() {

        chartArea.innerHTML = "";

        if (observations.length === 0) {

            const empty = document.createElement("div");

            empty.className = "empty-chart";
            empty.innerHTML = `
                <span>▥</span>
                <strong>No observations yet</strong>
                <small>Record multipliers to generate your chart.</small>
            `;

            chartArea.appendChild(empty);

            return;
        }

        const recent = observations.slice(-20);

        const maxValue = Math.max(
            2,
            ...recent.map(item => Number(item.multiplier))
        );

        recent.forEach(item => {

            const value = Number(item.multiplier);

            const bar = document.createElement("div");

            bar.className = "chart-bar";

            const height = Math.max(
                5,
                (value / maxValue) * 100
            );

            bar.style.height = height + "%";

            bar.title = value.toFixed(2) + "x";

            chartArea.appendChild(bar);

        });
    }

    // --------------------------------
    // FULL DASHBOARD UPDATE
    // --------------------------------

    function updateDashboard() {

        updateMetrics();
        renderHistory();
        renderChart();

    }

    // --------------------------------
    // ADD OBSERVATION
    // --------------------------------

    multiplierForm.addEventListener("submit", event => {

        event.preventDefault();

        const value = Number(multiplierInput.value);

        if (
            !Number.isFinite(value) ||
            value < 1 ||
            value > 1000000
        ) {

            formMessage.textContent =
                "Enter a valid multiplier of at least 1.00x.";

            return;
        }

        const observation = {

            multiplier: Number(value.toFixed(2)),

            time: new Date().toLocaleTimeString(
                "en-KE",
                {
                    hour: "2-digit",
                    minute: "2-digit",
                    second: "2-digit",
                    hour12: true
                }
            )

        };

        observations.push(observation);

        saveObservations();

        updateDashboard();

        multiplierInput.value = "";

        formMessage.textContent =
            "Observation recorded successfully.";

    });

    // --------------------------------
    // QUICK ENTRY BUTTON
    // --------------------------------

    manualEntryButton.addEventListener("click", () => {

        multiplierInput.focus();

        document.querySelector(".entry-panel").scrollIntoView({
            behavior: "smooth",
            block: "center"
        });

    });


// LOAD SIMULATED DEMO DATA
const loadDemoButton = document.getElementById("loadDemoButton");

if (loadDemoButton) {

    loadDemoButton.addEventListener("click", () => {

        const STORAGE_KEY = "avi_bot_observations";
        const BACKUP_KEY = "avi_bot_observations_backup";

        const existingData = localStorage.getItem(STORAGE_KEY);
        const currentMode = localStorage.getItem("avi_bot_data_mode");

        // Preserve existing real observations before loading demo data
        if (
            existingData &&
            existingData !== "[]" &&
            currentMode !== "demo"
        ) {
            localStorage.setItem(BACKUP_KEY, existingData);
        }

        // Fictional sample multipliers for testing
        const demoMultipliers = [
            1.20, 2.40, 1.05, 3.80, 1.75,
            12.50, 1.30, 2.10, 1.45, 5.60,
            1.10, 2.85, 1.90, 15.20, 1.25,
            3.40, 1.65, 7.80, 1.08, 2.20,
            4.50, 1.35, 22.60, 1.80, 2.75,
            1.15, 6.30, 1.55, 3.10, 11.40
        ];

        const now = Date.now();

        const demoObservations = demoMultipliers.map(
            (multiplier, index) => ({
                multiplier: multiplier,
                time: new Date(
                    now - (demoMultipliers.length - index) * 60000
                ).toLocaleString()
            })
        );

        localStorage.setItem(
            STORAGE_KEY,
            JSON.stringify(demoObservations)
        );

        localStorage.setItem("avi_bot_data_mode", "demo");

        alert("30 simulated demo rounds loaded successfully!");

        window.location.reload();

    });

}


    // --------------------------------
    // CLEAR HISTORY
    // --------------------------------

    clearHistoryButton.addEventListener("click", () => {

        if (observations.length === 0) {
            return;
        }

        const confirmed = confirm(
            "Are you sure you want to clear all recorded observations?"
        );

        if (!confirmed) {
            return;
        }

        observations = [];

        saveObservations();

        updateDashboard();

        formMessage.textContent =
            "Historical observations cleared.";

    });

    // --------------------------------
    // MOBILE SIDEBAR
    // --------------------------------

    function openSidebar() {

        sidebar.classList.add("open");
        sidebarOverlay.classList.add("visible");

    }

    function hideSidebar() {

        sidebar.classList.remove("open");
        sidebarOverlay.classList.remove("visible");

    }

    menuButton.addEventListener("click", openSidebar);

    closeSidebar.addEventListener("click", hideSidebar);

    sidebarOverlay.addEventListener("click", hideSidebar);

    document.querySelectorAll(".nav-link").forEach(link => {

        link.addEventListener("click", () => {

            document.querySelectorAll(".nav-link").forEach(item => {
                item.classList.remove("active");
            });

            link.classList.add("active");

            hideSidebar();

        });

    });

    // --------------------------------
    // INITIALIZE
    // --------------------------------

    updateDate();

    updateDashboard();

});
