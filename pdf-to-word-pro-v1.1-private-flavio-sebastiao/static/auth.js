(() => {
  const state = { mode: "login", verificationEmail: "" };
  const $ = (id) => document.getElementById(id);

  function openAuth(mode = "login", email = "") {
    state.mode = mode;
    state.verificationEmail = email;
    $("authModal").hidden = false;
    $("authTitle").textContent = mode === "login" ? "Welcome back" : "Create your account";
    $("authDescription").textContent = mode === "login" ? "Sign in to access your private document workspace." : "Create a private workspace for your documents and conversion history.";
    $("authSubmit").textContent = mode === "login" ? "Sign in" : "Create account";
    $("authSwitch").textContent = mode === "login" ? "Create an account" : "I already have an account";
    $("authError").textContent = "";
    $("password").value = "";
    if (email) $("email").value = email;
    setTimeout(() => $("email").focus(), 0);
  }

  function closeAuth() { $("authModal").hidden = true; }

  async function request(path, options = {}) {
    const response = await fetch(path, { credentials: "same-origin", ...options, headers: { "Content-Type": "application/json", ...(options.headers || {}) } });
    const data = await response.json().catch(() => ({}));
    if (!response.ok) {
      const error = new Error(data.detail || "Request failed.");
      error.data = data;
      throw error;
    }
    return data;
  }

  async function refreshAuth() {
    try {
      const data = await request("/api/auth/me", { method: "GET", headers: {} });
      const user = data.user;
      $("authGuest").hidden = !!user;
      $("authUser").hidden = !user;
      $("authEmail").textContent = user ? user.email : "";
      if (user) $("workspaceBtn").hidden = false;
    } catch (_) {}
  }

  async function resendVerification(email) {
    const address = (email || $("email").value || "").trim();
    if (!address) return;
    try {
      const data = await request("/api/auth/resend-verification", { method: "POST", body: JSON.stringify({ email: address }) });
      $("authError").textContent = data.message || "A new verification email has been sent.";
    } catch (err) {
      $("authError").textContent = err.message;
    }
  }

  function showVerificationMessage(email) {
    state.verificationEmail = email || $("email").value.trim();
    $("authError").innerHTML = "Account created. Check your inbox to verify your email. <button type=\"button\" id=\"resendVerificationBtn\" style=\"margin-top:10px\">Resend verification email</button>";
    $("resendVerificationBtn").addEventListener("click", () => resendVerification(state.verificationEmail));
  }

  async function submitAuth(event) {
    event.preventDefault();
    const button = $("authSubmit");
    const error = $("authError");
    button.disabled = true;
    error.textContent = "";
    try {
      const endpoint = state.mode === "login" ? "/api/auth/login" : "/api/auth/register";
      const data = await request(endpoint, { method: "POST", body: JSON.stringify({ email: $("email").value.trim(), password: $("password").value }) });
      if (state.mode === "register" && data.verification_required) {
        state.verificationEmail = $("email").value.trim();
        $("password").value = "";
        showVerificationMessage(state.verificationEmail);
        return;
      }
      closeAuth();
      await refreshAuth();
      if (state.mode === "login") window.location.href = "/static/dashboard.html";
    } catch (err) {
      if (err.data && err.data.email_verification_required) {
        showVerificationMessage(err.data.email || $("email").value.trim());
      } else {
        error.textContent = err.message;
      }
    } finally { button.disabled = false; }
  }

  async function logout() {
    try { await request("/api/auth/logout", { method: "POST", body: "{}" }); } catch (_) {}
    $("authGuest").hidden = false;
    $("authUser").hidden = true;
    $("workspaceBtn").hidden = true;
  }

  function handleVerificationRedirect() {
    const params = new URLSearchParams(window.location.search);
    const verified = params.get("email_verified");
    if (!verified) return;
    openAuth("login");
    if (verified === "1") {
      $("authError").textContent = "Email verified successfully. You can now sign in.";
    } else {
      $("authError").textContent = "This verification link is invalid or has expired. Request a new verification email.";
    }
    window.history.replaceState({}, document.title, window.location.pathname);
  }

  document.addEventListener("DOMContentLoaded", () => {
    $("loginBtn").addEventListener("click", () => openAuth("login"));
    $("registerBtn").addEventListener("click", () => openAuth("register"));
    $("authClose").addEventListener("click", closeAuth);
    $("authSwitch").addEventListener("click", () => openAuth(state.mode === "login" ? "register" : "login"));
    $("authForm").addEventListener("submit", submitAuth);
    $("logoutBtn").addEventListener("click", logout);
    $("workspaceBtn").addEventListener("click", () => { window.location.href = "/static/dashboard.html"; });
    $("authModal").addEventListener("click", (event) => { if (event.target === $("authModal")) closeAuth(); });
    refreshAuth();
    handleVerificationRedirect();
  });
})();
