
document.addEventListener("DOMContentLoaded", function () {

    // =================================
    // DELETE CONFIRMATION POPUP
    // =================================

    const deleteModal = document.getElementById("deleteModal");
    const cancelButton = document.getElementById("cancelDelete");
    const confirmButton = document.getElementById("confirmDelete");
    const sidebarAiLink = document.getElementById("sidebarAiLink");

if (sidebarAiLink) {
    sidebarAiLink.addEventListener("click", function(event) {
        event.preventDefault();
        aiChatWindow.classList.add("show");
        aiMessageInput.focus();
    });
}
    // Open popup when Delete is clicked
    document.querySelectorAll(".delete-link").forEach(function (link) {

        link.addEventListener("click", function (event) {

            event.preventDefault();

            const deleteUrl = this.getAttribute("data-delete-url");

            confirmButton.setAttribute("href", deleteUrl);

            deleteModal.classList.add("show");

        });

    });

    // Close popup when Cancel is clicked
    cancelButton.addEventListener("click", function () {

        deleteModal.classList.remove("show");

    });

    // Close popup when clicking outside
    deleteModal.addEventListener("click", function (event) {

        if (event.target === deleteModal) {
            deleteModal.classList.remove("show");
        }

    });

    // =================================
    // FINWISE AI CHAT ASSISTANT
    // =================================

    const aiToggle = document.getElementById("aiToggle");
    const aiChatWindow = document.getElementById("aiChatWindow");
    const aiClose = document.getElementById("aiClose");

    const aiChatForm = document.getElementById("aiChatForm");
    const aiMessageInput = document.getElementById("aiMessageInput");
    const aiMessages = document.getElementById("aiMessages");
    const aiSendButton = document.getElementById("aiSendButton");

    // Open AI chat
    aiToggle.addEventListener("click", function () {

        aiChatWindow.classList.add("show");
        aiMessageInput.focus();

    });

    // Close AI chat
    aiClose.addEventListener("click", function () {

        aiChatWindow.classList.remove("show");

    });

    // Add message to chat
    function addMessage(message, className) {

        const messageDiv = document.createElement("div");

        messageDiv.className = "ai-message " + className;

        // Use textContent to safely display messages
        messageDiv.textContent = message;

        aiMessages.appendChild(messageDiv);

        aiMessages.scrollTop = aiMessages.scrollHeight;

        return messageDiv;

    }

    // Send message to Flask AI API
    aiChatForm.addEventListener("submit", async function (event) {

        event.preventDefault();

        const message = aiMessageInput.value.trim();

        if (message === "") {
            return;
        }

        // Display user's message
        addMessage(message, "ai-user-message");

        // Clear input
        aiMessageInput.value = "";

        // Disable send button
        aiSendButton.disabled = true;

        // Show loading message
        const loadingMessage = addMessage(
            "Finwise AI is thinking...",
            "ai-bot-message"
        );

        try {

            const response = await fetch("/api/chat", {

                method: "POST",

                headers: {
                    "Content-Type": "application/json"
                },

                body: JSON.stringify({
                    message: message
                })

            });

            const data = await response.json();

            // Remove loading message
            loadingMessage.remove();

            if (!response.ok) {
                throw new Error(data.error || "Something went wrong.");
            }

            // Display AI response
            addMessage(data.reply, "ai-bot-message");

        } catch (error) {

            loadingMessage.remove();

            addMessage(
                "Sorry! " + error.message,
                "ai-bot-message"
            );

        } finally {

            aiSendButton.disabled = false;

            aiMessageInput.focus();

        }

    });

    // Close delete popup and AI chat with Escape key
    document.addEventListener("keydown", function (event) {

        if (event.key === "Escape") {

            deleteModal.classList.remove("show");

            aiChatWindow.classList.remove("show");

        }

    });

});
