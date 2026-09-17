(() => {
  const state = { mode: "login" };
  const $ = (id) => document.getElementById(id);

  function openAuth(mode = "login") {
    state.mode = mode;
    $("authModal").hidden = false;
    $("authTitle").textContent = mode === "login" ? "Welcome back" : "Create your account";
    $("authDescription").textContent = mode === "login" ? "Sign in to access your private document workspace." : "Create a private workspace for your documents and conversion history.";
    $("authSubmit").textContent = mode === "login" ? "Sign in" : "Create account";
    $("authSwitch").textContent = mode === "login" ? "Create an account" : "I already have an account";
    $("authError").textContent = "";
    $("password").value = "";
    setTimeout(() => $("email").focus(), 0);
  }

  function closeAuth() { $("authModal").hidden = true; }

  async function request(path, options = {}) {
    const response = await fetch(path, { credentials: "same-origin", ...options, headers: { "Content-Type": "application/json", ...(options.headers || {}) } });
    const data = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(data.detail || "Request failed.");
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

  async function submitAuth(event) {
    event.preventDefault();
    const button = $("authSubmit");
    const error = $("authError");
    button.disabled = true;
    error.textContent = "";
    try {
      const endpoint = state.mode === "login" ? "/api/auth/login" : "/api/auth/register";
      await request(endpoint, { method: "POST", body: JSON.stringify({ email: $("email").value.trim(), password: $("password").value }) });
      closeAuth();
      await refreshAuth();
      if (state.mode === "login") window.location.href = "/static/dashboard.html";
    } catch (err) {
      error.textContent = err.message;
    } finally { button.disabled = false; }
  }

  async function logout() {
    try { await request("/api/auth/logout", { method: "POST", body: "{}" }); } catch (_) {}
    $("authGuest").hidden = false;
    $("authUser").hidden = true;
    $("workspaceBtn").hidden = true;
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
  });
})();