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
