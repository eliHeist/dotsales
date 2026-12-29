// Keep the WebAuthn ceremony and credential validation in django-allauth.
const keyButton = document.querySelector(
  "#passkey_login, #mfa_webauthn_add, #mfa_webauthn_authenticate, #mfa_webauthn_reauthenticate",
);
if (keyButton) {
  const statusBox = document.getElementById("key-status");
  keyButton.after(statusBox);
  const showError = (message) => {
    statusBox.hidden = false;
    statusBox.textContent = message;
  };
  const passwordless = document.getElementById("id_passwordless");
  if (passwordless) {
    passwordless.addEventListener("change", () => {
      keyButton.textContent = passwordless.checked ? "Create passkey" : "Add security key";
    });
    keyButton.form.addEventListener("submit", (event) => {
      event.preventDefault();
      keyButton.click();
    });
  }
  document.addEventListener("DOMContentLoaded", () => {
    if (!window.isSecureContext || !window.PublicKeyCredential || !navigator.credentials ||
        !window.allauth?.webauthn || !window.webauthnJSON) {
      keyButton.disabled = true;
      showError("Passkeys are unavailable here. Open DotSales in a supported browser over HTTPS or use another sign-in method.");
      return;
    }
    keyButton.disabled = false;
    keyButton.addEventListener("click", () => {
      keyButton.disabled = true;
      keyButton.setAttribute("aria-busy", "true");
      statusBox.hidden = true;
    });
    document.addEventListener("allauth.error", (event) => {
      if (!event.detail.tags.includes("webauthn")) return;
      event.preventDefault();
      keyButton.disabled = false;
      keyButton.removeAttribute("aria-busy");
      const name = event.detail.exception?.name;
      if (name === "SecurityError" && location.hostname === "127.0.0.1") {
        showError("For local passkeys, open DotSales at localhost instead of the IP address.");
      } else if (name === "InvalidStateError") {
        showError("This key is already registered. Try a different device or key.");
      } else if (name === "NotAllowedError" || name === "AbortError") {
        showError("The prompt was cancelled or timed out. Try again or use another sign-in method.");
      } else {
        showError("Couldn’t use this key. Check your connection and use the same site and device you registered with.");
      }
    });
    window.addEventListener("pageshow", (event) => {
      if (event.persisted) {
        keyButton.disabled = false;
        keyButton.removeAttribute("aria-busy");
      }
    });
  });
}

for (const input of document.querySelectorAll('input[type="password"]')) {
  const wrapper = document.createElement("span");
  wrapper.className = "password-input";
  const button = document.createElement("button");
  button.type = "button";
  button.textContent = "Show";
  button.setAttribute("aria-controls", input.id);
  button.setAttribute("aria-label", "Show password");
  input.before(wrapper);
  wrapper.append(input, button);
  button.addEventListener("click", () => {
    const show = input.type === "password";
    input.type = show ? "text" : "password";
    button.textContent = show ? "Hide" : "Show";
    button.setAttribute("aria-label", button.textContent + " password");
  });
}
for (const button of document.querySelectorAll("[data-confirm]")) {
  button.addEventListener("click", (event) => {
    if (!confirm(button.dataset.confirm)) event.preventDefault();
  });
}
