document.addEventListener("DOMContentLoaded", () => {
    const dialog = document.getElementById("chart-dialog");
    const dialogImage = document.getElementById("dialog-image");
    const dialogTitle = document.getElementById("dialog-title");
    const closeButton = document.getElementById("dialog-close");

    if (!dialog || !dialogImage || !closeButton) {
        return;
    }

    document.querySelectorAll("[data-lightbox]").forEach((link) => {
        link.addEventListener("click", (event) => {
            event.preventDefault();

            dialogImage.src = link.href;
            dialogImage.alt = link.dataset.alt || "Увеличенный график";
            dialogTitle.textContent = link.dataset.alt || "Просмотр графика";

            dialog.showModal();
        });
    });

    closeButton.addEventListener("click", () => {
        dialog.close();
    });

    dialog.addEventListener("click", (event) => {
        if (event.target === dialog) {
            dialog.close();
        }
    });

    dialog.addEventListener("close", () => {
        dialogImage.src = "";
    });
});



/* ИНТЕРАКТИВНАЯ СТРУКТУРА БИОМАССЫ */

document.addEventListener("DOMContentLoaded", () => {
    const dataElement = document.getElementById("crop-chart-data");
    const donut = document.getElementById("crop-donut");
    const totalElement = document.getElementById("crop-chart-total");
    const chips = document.querySelectorAll(".crop-chip");

    if (!dataElement || !donut || !totalElement || !chips.length) {
        return;
    }

    let crops;

    try {
        crops = JSON.parse(dataElement.textContent);
    } catch (error) {
        console.error("Не удалось загрузить данные культур:", error);
        return;
    }

    const colors = {
        wheat: "#b28a50",
        sunflower: "#d5a846",
        soy: "#788367",
        rapeseed: "#a45e45"
    };

    const format = new Intl.NumberFormat("ru-RU", {
        minimumFractionDigits: 2,
        maximumFractionDigits: 2
    });

    const knownPotential = crops.reduce(
        (sum, crop) => sum + (crop.potential === null || crop.potential === undefined
            ? 0
            : Number(crop.potential)),
        0
    );

    totalElement.textContent = format.format(knownPotential);

    const segments = [];
    let position = 0;

    crops.forEach((crop) => {
        const value = crop.potential === null || crop.potential === undefined
            ? 0
            : Number(crop.potential);
        const share = knownPotential > 0
            ? value / knownPotential * 100
            : 0;

        const nextPosition = position + share;

        segments.push({
            code: crop.code,
            start: position,
            end: nextPosition,
            color: colors[crop.code] || "#788367"
        });

        position = nextPosition;
    });

    // Не поворачиваем диаграмму: выделяем выбранный сектор.
    function softenColor(hex, amount = 0.68) {
        const value = hex.replace("#", "");

        const channels = [
            parseInt(value.substring(0, 2), 16),
            parseInt(value.substring(2, 4), 16),
            parseInt(value.substring(4, 6), 16)
        ];

        const paper = [247, 246, 240];

        const mixed = channels.map((channel, index) =>
            Math.round(channel * (1 - amount) + paper[index] * amount)
        );

        return `rgb(${mixed.join(", ")})`;
    }

    function renderDonut(selectedIndex) {
        const parts = segments.map((segment, index) => {
            const color = index === selectedIndex
                ? segment.color
                : softenColor(segment.color);

            return `${color} ${segment.start}% ${segment.end}%`;
        });

        donut.style.background = `conic-gradient(${parts.join(", ")})`;

        donut.setAttribute(
            "aria-label",
            `Выбрана культура: ${crops[selectedIndex].name}`
        );
    }

    const elements = {
        name: document.getElementById("crop-detail-name"),
        status: document.getElementById("crop-detail-status"),
        potential: document.getElementById("crop-detail-potential"),
        share: document.getElementById("crop-detail-share"),
        removal: document.getElementById("crop-detail-removal"),
        removed: document.getElementById("crop-detail-removed"),
        retained: document.getElementById("crop-detail-retained")
    };

    function displayValue(value) {
        return value === null || value === undefined
            ? "—"
            : format.format(value);
    }

    let selectedIndex = 0;

    function selectCrop(index) {
        const crop = crops[index];

        if (!crop) return;

        selectedIndex = index;

        chips.forEach((chip, chipIndex) => {
            const active = chipIndex === index;
            const shareLabel = chip.querySelector("[data-crop-share]");
            const chipCrop = crops[chipIndex];
            const chipShare = chipCrop.potential === null || knownPotential <= 0
                ? null
                : Number(chipCrop.potential) / knownPotential * 100;

            chip.classList.toggle("is-active", active);
            chip.setAttribute("aria-pressed", String(active));
            if (shareLabel) {
                shareLabel.textContent = chipShare === null
                    ? "—"
                    : `${format.format(chipShare)}%`;
            }
        });

        const share = crop.potential === null || crop.potential === undefined || knownPotential <= 0
            ? null
            : Number(crop.potential) / knownPotential * 100;

        elements.name.textContent = crop.name;
        elements.potential.textContent = displayValue(crop.potential);
        elements.share.textContent = share === null
            ? "—"
            : `${displayValue(share)}%`;
        elements.removal.textContent = crop.removal_share_pct === null
            ? "Не установлено"
            : `${displayValue(crop.removal_share_pct)}%`;
        elements.removed.textContent = displayValue(crop.removed);
        elements.retained.textContent = displayValue(crop.retained);
        elements.status.textContent = crop.status_name || "";

        renderDonut(index);

        window.agroCropSelection = crop;
        window.dispatchEvent(new CustomEvent("agro:crop-selected", { detail: crop }));

        // Выбор меняет показатели на месте и не прокручивает страницу.
    }

    chips.forEach((chip) => {
        chip.addEventListener("click", () => {
            selectCrop(Number(chip.dataset.cropIndex));
        });
    });

    // Выбор сектора непосредственно на диаграмме.
    function selectDonutSector(event) {
        const rect = donut.getBoundingClientRect();
        const dx = event.clientX - (rect.left + rect.width / 2);
        const dy = event.clientY - (rect.top + rect.height / 2);
        const radius = Math.hypot(dx, dy);
        if (radius < rect.width * 0.24 || radius > rect.width * 0.52) return;

        const angle = (Math.atan2(dx, -dy) * 180 / Math.PI + 360) % 360;
        const segment = segments.find((item) =>
            angle >= item.start * 3.6 && angle < item.end * 3.6
        );
        if (segment) {
            const index = crops.findIndex((crop) => crop.code === segment.code);
            if (index >= 0) selectCrop(index);
        }
    }

    donut.addEventListener("click", selectDonutSector);
    donut.addEventListener("keydown", (event) => {
        if (event.key === "ArrowRight" || event.key === "ArrowDown") {
            event.preventDefault();
            selectCrop((selectedIndex + 1) % crops.length);
        } else if (event.key === "ArrowLeft" || event.key === "ArrowUp") {
            event.preventDefault();
            selectCrop((selectedIndex - 1 + crops.length) % crops.length);
        }
    });

    // Выбор первой культуры не перемещает страницу вниз.
    selectCrop(0);
});

/* ПЕРЕКЛЮЧЕНИЕ МАТЕРИАЛОВ КЛАСТЕРИЗАЦИИ */
document.addEventListener("DOMContentLoaded", () => {
    const tabs = Array.from(document.querySelectorAll("[data-cluster-tab]"));
    const panels = Array.from(document.querySelectorAll("[data-cluster-panel]"));
    if (!tabs.length || !panels.length) return;

    function activateClusterTab(key, focus = false) {
        tabs.forEach((tab) => {
            const active = tab.dataset.clusterTab === key;
            tab.classList.toggle("is-active", active);
            tab.setAttribute("aria-selected", String(active));
            tab.tabIndex = active ? 0 : -1;
            if (active && focus) tab.focus();
        });
        panels.forEach((panel) => {
            panel.hidden = panel.dataset.clusterPanel !== key;
            panel.classList.toggle("is-active", !panel.hidden);
        });
    }

    tabs.forEach((tab, index) => {
        tab.addEventListener("click", () => activateClusterTab(tab.dataset.clusterTab));
        tab.addEventListener("keydown", (event) => {
            if (!["ArrowRight", "ArrowLeft", "Home", "End"].includes(event.key)) return;
            event.preventDefault();
            let nextIndex = index;
            if (event.key === "ArrowRight") nextIndex = (index + 1) % tabs.length;
            if (event.key === "ArrowLeft") nextIndex = (index - 1 + tabs.length) % tabs.length;
            if (event.key === "Home") nextIndex = 0;
            if (event.key === "End") nextIndex = tabs.length - 1;
            activateClusterTab(tabs[nextIndex].dataset.clusterTab, true);
        });
    });
});
