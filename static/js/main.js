const urlInput = document.getElementById("urlInput");
const shortenBtn = document.getElementById("shortenBtn");
const resultBox = document.getElementById("resultBox");
const resultUrl = document.getElementById("resultUrl");
const errorMsg = document.getElementById("errorMsg");
const copyBtn = document.getElementById("copyBtn");

shortenBtn.addEventListener("click", async () => {
    const urlValue = urlInput.value.trim();

    // Reset tampilan sebelumnya
    errorMsg.classList.add("hidden");
    resultBox.classList.add("hidden");

    if (!urlValue) {
        errorMsg.textContent = "URL tidak boleh kosong.";
        errorMsg.classList.remove("hidden");
        return;
    }

    try {
        const response = await fetch("/api/shorten", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ url: urlValue })
        });

        const responseText = await response.text();
        let data = {};
        if (responseText) {
            try {
                data = JSON.parse(responseText);
            } catch {
                data = { error: responseText };
            }
        }

        if (!response.ok) {
            errorMsg.textContent = data.error || "Terjadi kesalahan.";
            errorMsg.classList.remove("hidden");
            return;
        }

        resultUrl.value = data.short_url;
        resultBox.classList.remove("hidden");

    } catch (err) {
        errorMsg.textContent = "Gagal terhubung ke server.";
        errorMsg.classList.remove("hidden");
    }
});

copyBtn.addEventListener("click", () => {
    resultUrl.select();
    navigator.clipboard.writeText(resultUrl.value);
    copyBtn.textContent = "Tersalin!";
    setTimeout(() => (copyBtn.textContent = "Salin"), 1500);
});