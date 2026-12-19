import React, { useEffect, useState } from "react";
import { apiFetch } from "./api";

type Tab = "overview" | "users" | "subscriptions" | "integrations" | "security";

export default function App() {
  const [token, setToken] = useState(localStorage.getItem("rb_admin_token") || "");
  const [tab, setTab] = useState<Tab>("overview");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [overview, setOverview] = useState<any>(null);
  const [users, setUsers] = useState<any[]>([]);
  const [sessions, setSessions] = useState<any[]>([]);
  const [activeCodes, setActiveCodes] = useState<any[]>([]);
  const [subs, setSubs] = useState<any[]>([]);
  const [payments, setPayments] = useState<any[]>([]);
  const [security, setSecurity] = useState<any>(null);

  // Razorpay & UPI state
  const [gwConfig, setGwConfig] = useState<any>({});
  const [keyId, setKeyId] = useState("");
  const [keySecret, setKeySecret] = useState("");
  const [webhookSecret, setWebhookSecret] = useState("");
  const [upiId, setUpiId] = useState("");
  const [merchantName, setMerchantName] = useState("Remote Bhi");
  const [isLiveMode, setIsLiveMode] = useState(false);

  // External APIs state (SMS, SMTP, FCM, STUN/TURN, Malware Scan)
  const [extCfg, setExtCfg] = useState<any>({});
  const [smsProvider, setSmsProvider] = useState("MSG91");
  const [smsApiKey, setSmsApiKey] = useState("");
  const [smsSenderId, setSmsSenderId] = useState("RMTBHI");
  const [smsTemplateId, setSmsTemplateId] = useState("");
  const [smtpHost, setSmtpHost] = useState("");
  const [smtpPort, setSmtpPort] = useState("587");
  const [smtpUsername, setSmtpUsername] = useState("");
  const [smtpPassword, setSmtpPassword] = useState("");
  const [smtpFromEmail, setSmtpFromEmail] = useState("noreply@remotebhi.in");
  const [fcmProjectId, setFcmProjectId] = useState("");
  const [fcmServerKey, setFcmServerKey] = useState("");
  const [stunUrl, setStunUrl] = useState("stun:stun.l.google.com:19302");
  const [turnUrl, setTurnUrl] = useState("turn:turn.remotebhi.in:3478");
  const [turnSecret, setTurnSecret] = useState("");
  const [scanProvider, setScanProvider] = useState("LOCAL_SIGNATURE");
  const [scanApiKey, setScanApiKey] = useState("");

  const [saveMsg, setSaveMsg] = useState("");
  const [error, setError] = useState("");

  async function loadDashboard(authToken: string) {
    try {
      const [ov, usr, sess, subData, payCfg, intCfg, secData, codesData] = await Promise.all([
        apiFetch<any>("/admin-api/overview/", authToken),
        apiFetch<any>("/admin-api/users/", authToken),
        apiFetch<any>("/admin-api/sessions/", authToken),
        apiFetch<any>("/admin-api/subscriptions/", authToken),
        apiFetch<any>("/admin-api/payment-config/", authToken),
        apiFetch<any>("/admin-api/integrations/", authToken),
        apiFetch<any>("/admin-api/security/", authToken),
        apiFetch<any>("/admin-api/active-codes/", authToken),
      ]);
      setOverview(ov);
      setUsers(usr.results || []);
      setSessions(sess.results || []);
      setSubs(subData.subscriptions || []);
      setPayments(subData.payments || []);
      setSecurity(secData);
      setActiveCodes(codesData.active_codes || []);

      setGwConfig(payCfg);
      setKeyId(payCfg.razorpay_key_id || "");
      setUpiId(payCfg.merchant_upi_id || "");
      setMerchantName(payCfg.merchant_display_name || "Remote Bhi");
      setIsLiveMode(Boolean(payCfg.is_live_mode));

      setExtCfg(intCfg);
      setSmsProvider(intCfg.sms_provider || "MSG91");
      setSmsSenderId(intCfg.sms_sender_id || "RMTBHI");
      setSmsTemplateId(intCfg.sms_template_id || "");
      setSmtpHost(intCfg.smtp_host || "");
      setSmtpPort(String(intCfg.smtp_port || 587));
      setSmtpUsername(intCfg.smtp_username || "");
      setSmtpFromEmail(intCfg.smtp_from_email || "noreply@remotebhi.in");
      setFcmProjectId(intCfg.fcm_project_id || "");
      setStunUrl(intCfg.stun_url || "stun:stun.l.google.com:19302");
      setTurnUrl(intCfg.turn_url || "turn:turn.remotebhi.in:3478");
      setScanProvider(intCfg.malware_scan_provider || "LOCAL_SIGNATURE");
      setError("");
    } catch (e: any) {
      setError(e.message);
    }
  }

  useEffect(() => {
    if (token) loadDashboard(token);
  }, [token]);

  async function handleLogin(e: React.FormEvent) {
    e.preventDefault();
    try {
      const data = await apiFetch<{ tokens: { access: string } }>("/auth/login/", "", {
        method: "POST",
        body: JSON.stringify({ identifier: email, password }),
      });
      localStorage.setItem("rb_admin_token", data.tokens.access);
      setToken(data.tokens.access);
    } catch (e: any) {
      setError(e.message);
    }
  }

  async function savePaymentConfig(e: React.FormEvent) {
    e.preventDefault();
    setSaveMsg("");
    try {
      const payload: Record<string, any> = {
        razorpay_key_id: keyId,
        merchant_upi_id: upiId,
        merchant_display_name: merchantName,
        is_live_mode: isLiveMode,
      };
      if (keySecret.trim()) payload.razorpay_key_secret = keySecret.trim();
      if (webhookSecret.trim()) payload.razorpay_webhook_secret = webhookSecret.trim();

      const updated = await apiFetch<any>("/admin-api/payment-config/", token, {
        method: "PUT",
        body: JSON.stringify(payload),
      });
      setGwConfig(updated);
      setKeySecret("");
      setWebhookSecret("");
      setSaveMsg("Razorpay & UPI settings saved securely.");
    } catch (e: any) {
      setError(e.message);
    }
  }

  async function saveIntegrations(e: React.FormEvent) {
    e.preventDefault();
    setSaveMsg("");
    try {
      const payload: Record<string, any> = {
        sms_provider: smsProvider,
        sms_sender_id: smsSenderId,
        sms_template_id: smsTemplateId,
        smtp_host: smtpHost,
        smtp_port: Number(smtpPort) || 587,
        smtp_username: smtpUsername,
        smtp_from_email: smtpFromEmail,
        fcm_project_id: fcmProjectId,
        stun_url: stunUrl,
        turn_url: turnUrl,
        malware_scan_provider: scanProvider,
      };
      if (smsApiKey.trim()) payload.sms_api_key = smsApiKey.trim();
      if (smtpPassword.trim()) payload.smtp_password = smtpPassword.trim();
      if (fcmServerKey.trim()) payload.fcm_server_key = fcmServerKey.trim();
      if (turnSecret.trim()) payload.turn_secret = turnSecret.trim();
      if (scanApiKey.trim()) payload.malware_scan_api_key = scanApiKey.trim();

      const updated = await apiFetch<any>("/admin-api/integrations/", token, {
        method: "PUT",
        body: JSON.stringify(payload),
      });
      setExtCfg(updated);
      setSmsApiKey("");
      setSmtpPassword("");
      setFcmServerKey("");
      setTurnSecret("");
      setScanApiKey("");
      setSaveMsg("All external API keys saved securely in database.");
    } catch (e: any) {
      setError(e.message);
    }
  }

  async function toggleBlock(userId: string, isBlocked: boolean) {
    const reason = window.prompt(`Reason to ${isBlocked ? "unblock" : "block"} user:`);
    if (!reason) return;
    await apiFetch(`/admin-api/users/${userId}/block/`, token, {
      method: "POST",
      body: JSON.stringify({ action: isBlocked ? "UNBLOCK" : "BLOCK", reason }),
    });
    loadDashboard(token);
  }

  async function terminateSession(sessionId: string) {
    const reason = window.prompt("Reason to terminate session:", "Policy violation");
    if (!reason) return;
    await apiFetch(`/admin-api/sessions/${sessionId}/terminate/`, token, {
      method: "POST",
      body: JSON.stringify({ reason }),
    });
    loadDashboard(token);
  }

  if (!token) {
    return (
      <div style={{ maxWidth: 400, margin: "80px auto", background: "#fff", padding: 28, borderRadius: 12, boxShadow: "0 4px 20px rgba(0,0,0,0.08)" }}>
        <h2 style={{ color: "#1d4ed8", marginTop: 0 }}>Remote Bhi Admin</h2>
        {error && <p style={{ color: "#dc2626" }}>{error}</p>}
        <form onSubmit={handleLogin} style={{ display: "grid", gap: 12 }}>
          <input placeholder="Admin Email" value={email} onChange={(e) => setEmail(e.target.value)} style={{ padding: 10 }} required />
          <input type="password" placeholder="Password" value={password} onChange={(e) => setPassword(e.target.value)} style={{ padding: 10 }} required />
          <button type="submit" style={{ background: "#1d4ed8", color: "#fff", border: 0, padding: 12, borderRadius: 8, cursor: "pointer" }}>
            Sign In
          </button>
        </form>
      </div>
    );
  }

  const cardStyle: React.CSSProperties = { background: "#fff", padding: 20, borderRadius: 10, border: "1px solid #e2e8f0", marginBottom: 20 };

  return (
    <div style={{ maxWidth: 1150, margin: "0 auto", padding: 24 }}>
      <header style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 16 }}>
        <h1 style={{ color: "#1d4ed8", margin: 0 }}>Remote Bhi — Admin Dashboard</h1>
        <button onClick={() => { localStorage.removeItem("rb_admin_token"); setToken(""); }} style={{ padding: "8px 14px" }}>Logout</button>
      </header>

      <nav style={{ display: "flex", gap: 8, flexWrap: "wrap", marginBottom: 20 }}>
        {(
          [
            ["overview", "Overview & Sessions"],
            ["users", "Users"],
            ["subscriptions", "Subscriptions & Razorpay/UPI"],
            ["integrations", "API & Integrations"],
            ["security", "Security & Audit Logs"],
          ] as [Tab, string][]
        ).map(([id, label]) => (
          <button
            key={id}
            onClick={() => { setTab(id); setSaveMsg(""); }}
            style={{
              padding: "9px 16px",
              borderRadius: 8,
              border: "1px solid #cbd5e1",
              background: tab === id ? "#1d4ed8" : "#fff",
              color: tab === id ? "#fff" : "#0f172a",
              cursor: "pointer",
              fontWeight: 600,
            }}
          >
            {label}
          </button>
        ))}
      </nav>

      {error && <p style={{ color: "#dc2626" }}>{error}</p>}
      {saveMsg && <p style={{ color: "#16a34a", fontWeight: 600 }}>{saveMsg}</p>}

      {tab === "overview" && (
        <>
          {overview && (
            <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(170px, 1fr))", gap: 12, marginBottom: 24 }}>
              {[
                ["Total Users", overview.total_users],
                ["Active Users", overview.active_users],
                ["Total Sessions", overview.total_sessions],
                ["Active Connections", overview.active_connections],
                ["Pending Requests", overview.pending_requests],
                ["Revenue (INR)", `₹${overview.total_revenue_inr}`],
              ].map(([label, val]) => (
                <div key={String(label)} style={cardStyle}>
                  <div style={{ fontSize: 12, color: "#64748b" }}>{label}</div>
                  <div style={{ fontSize: 22, fontWeight: 700 }}>{val}</div>
                </div>
              ))}
            </div>
          )}
          <div style={cardStyle}>
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 8 }}>
              <h3 style={{ margin: 0, color: "#1d4ed8" }}>Live 6-Digit Connection Codes (All Users)</h3>
              <button onClick={() => loadDashboard(token)} style={{ padding: "6px 12px" }}>Refresh Codes</button>
            </div>
            <table style={{ width: "100%", borderCollapse: "collapse" }}>
              <thead>
                <tr style={{ background: "#eff6ff", textAlign: "left" }}>
                  <th style={{ padding: 8 }}>Code</th><th style={{ padding: 8 }}>User</th><th style={{ padding: 8 }}>Device</th><th style={{ padding: 8 }}>Expires In</th>
                </tr>
              </thead>
              <tbody>
                {activeCodes.length === 0 ? (
                  <tr><td colSpan={4} style={{ padding: 10, color: "#64748b" }}>No active 6-digit codes right now.</td></tr>
                ) : activeCodes.map((c) => (
                  <tr key={c.id} style={{ borderTop: "1px solid #e2e8f0" }}>
                    <td style={{ padding: 8, fontWeight: 700, color: "#1d4ed8", letterSpacing: 2 }}>{c.code}</td>
                    <td style={{ padding: 8 }}>{c.owner_identifier}</td>
                    <td style={{ padding: 8 }}>{c.device_name} ({c.platform})</td>
                    <td style={{ padding: 8 }}>{c.seconds_remaining}s</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <div style={cardStyle}>
            <h3 style={{ marginTop: 0 }}>Support Sessions</h3>
            <table style={{ width: "100%", borderCollapse: "collapse" }}>
              <thead>
                <tr style={{ background: "#eff6ff", textAlign: "left" }}>
                  <th style={{ padding: 10 }}>Host Device</th><th style={{ padding: 10 }}>Helper</th><th style={{ padding: 10 }}>Status</th><th style={{ padding: 10 }}>Action</th>
                </tr>
              </thead>
              <tbody>
                {sessions.map((s) => (
                  <tr key={s.id} style={{ borderTop: "1px solid #e2e8f0" }}>
                    <td style={{ padding: 10 }}>{s.host_device_name}</td>
                    <td style={{ padding: 10 }}>{s.helper_email || s.helper_user}</td>
                    <td style={{ padding: 10 }}>{s.status}</td>
                    <td style={{ padding: 10 }}>
                      {["PENDING", "ACCEPTED", "ACTIVE", "PAUSED"].includes(s.status) && (
                        <button onClick={() => terminateSession(s.id)} style={{ color: "#dc2626" }}>Terminate</button>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}

      {tab === "users" && (
        <div style={cardStyle}>
          <h3 style={{ marginTop: 0 }}>Registered Users ({users.length})</h3>
          <table style={{ width: "100%", borderCollapse: "collapse" }}>
            <thead>
              <tr style={{ background: "#eff6ff", textAlign: "left" }}>
                <th style={{ padding: 10 }}>Identifier</th><th style={{ padding: 10 }}>Role</th><th style={{ padding: 10 }}>Status</th><th style={{ padding: 10 }}>Action</th>
              </tr>
            </thead>
            <tbody>
              {users.map((u) => (
                <tr key={u.id} style={{ borderTop: "1px solid #e2e8f0" }}>
                  <td style={{ padding: 10 }}>{u.email || u.phone_number}</td>
                  <td style={{ padding: 10 }}>{u.role}</td>
                  <td style={{ padding: 10 }}>{u.is_blocked ? "Blocked" : "Active"}</td>
                  <td style={{ padding: 10 }}>
                    <button onClick={() => toggleBlock(u.id, u.is_blocked)}>{u.is_blocked ? "Unblock" : "Block"}</button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {tab === "subscriptions" && (
        <div style={cardStyle}>
          <h3 style={{ marginTop: 0, color: "#1d4ed8" }}>Razorpay & Merchant UPI Settings</h3>
          <form onSubmit={savePaymentConfig} style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(240px, 1fr))", gap: 12, marginBottom: 24 }}>
            <label style={{ display: "grid", gap: 4 }}>
              <span>Merchant UPI ID (VPA)</span>
              <input placeholder="e.g. remotebhi@okaxis" value={upiId} onChange={(e) => setUpiId(e.target.value)} style={{ padding: 9 }} />
            </label>
            <label style={{ display: "grid", gap: 4 }}>
              <span>Merchant Display Name</span>
              <input value={merchantName} onChange={(e) => setMerchantName(e.target.value)} style={{ padding: 9 }} />
            </label>
            <label style={{ display: "grid", gap: 4 }}>
              <span>Razorpay Key ID</span>
              <input placeholder="rzp_live_... or rzp_test_..." value={keyId} onChange={(e) => setKeyId(e.target.value)} style={{ padding: 9 }} />
            </label>
            <label style={{ display: "grid", gap: 4 }}>
              <span>Razorpay Key Secret {gwConfig?.has_key_secret ? `(${gwConfig.razorpay_key_secret_masked})` : ""}</span>
              <input type="password" placeholder="Enter new Key Secret" value={keySecret} onChange={(e) => setKeySecret(e.target.value)} style={{ padding: 9 }} />
            </label>
            <label style={{ display: "grid", gap: 4 }}>
              <span>Razorpay Webhook Secret {gwConfig?.razorpay_webhook_secret_masked ? `(${gwConfig.razorpay_webhook_secret_masked})` : ""}</span>
              <input type="password" placeholder="Enter Webhook Secret" value={webhookSecret} onChange={(e) => setWebhookSecret(e.target.value)} style={{ padding: 9 }} />
            </label>
            <label style={{ display: "flex", alignItems: "center", gap: 8, paddingTop: 20 }}>
              <input type="checkbox" checked={isLiveMode} onChange={(e) => setIsLiveMode(e.target.checked)} />
              <span>Live Mode</span>
            </label>
            <div style={{ gridColumn: "1 / -1" }}>
              <button type="submit" style={{ background: "#1d4ed8", color: "#fff", border: 0, padding: "10px 18px", borderRadius: 8, cursor: "pointer" }}>
                Save Razorpay & UPI Settings
              </button>
            </div>
          </form>

          <h4>Subscriptions ({subs.length}) & Payments ({payments.length})</h4>
          <table style={{ width: "100%", borderCollapse: "collapse" }}>
            <thead>
              <tr style={{ background: "#eff6ff", textAlign: "left" }}>
                <th style={{ padding: 8 }}>User</th><th style={{ padding: 8 }}>Plan</th><th style={{ padding: 8 }}>Status</th><th style={{ padding: 8 }}>Expires</th>
              </tr>
            </thead>
            <tbody>
              {subs.map((s) => (
                <tr key={s.id} style={{ borderTop: "1px solid #e2e8f0" }}>
                  <td style={{ padding: 8 }}>{s.user_identifier}</td>
                  <td style={{ padding: 8 }}>{s.plan_name}</td>
                  <td style={{ padding: 8 }}>{s.status}</td>
                  <td style={{ padding: 8 }}>{new Date(s.expires_at).toLocaleDateString()}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {tab === "integrations" && (
        <div style={cardStyle}>
          <h3 style={{ marginTop: 0, color: "#1d4ed8" }}>External APIs & Credentials (No Code Edits Needed)</h3>
          <form onSubmit={saveIntegrations} style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(240px, 1fr))", gap: 12 }}>
            <label style={{ display: "grid", gap: 4 }}>
              <span>SMS OTP Provider (MSG91 / Twilio / Fast2SMS)</span>
              <input value={smsProvider} onChange={(e) => setSmsProvider(e.target.value)} style={{ padding: 9 }} />
            </label>
            <label style={{ display: "grid", gap: 4 }}>
              <span>SMS API Key {extCfg?.has_sms_api_key ? `(${extCfg.sms_api_key_masked})` : ""}</span>
              <input type="password" placeholder="Enter SMS API Key" value={smsApiKey} onChange={(e) => setSmsApiKey(e.target.value)} style={{ padding: 9 }} />
            </label>
            <label style={{ display: "grid", gap: 4 }}>
              <span>SMS Sender ID</span>
              <input value={smsSenderId} onChange={(e) => setSmsSenderId(e.target.value)} style={{ padding: 9 }} />
            </label>
            <label style={{ display: "grid", gap: 4 }}>
              <span>SMS DLT Template ID</span>
              <input value={smsTemplateId} onChange={(e) => setSmsTemplateId(e.target.value)} style={{ padding: 9 }} />
            </label>

            <label style={{ display: "grid", gap: 4 }}>
              <span>SMTP Host</span>
              <input placeholder="smtp.gmail.com" value={smtpHost} onChange={(e) => setSmtpHost(e.target.value)} style={{ padding: 9 }} />
            </label>
            <label style={{ display: "grid", gap: 4 }}>
              <span>SMTP Port</span>
              <input value={smtpPort} onChange={(e) => setSmtpPort(e.target.value)} style={{ padding: 9 }} />
            </label>
            <label style={{ display: "grid", gap: 4 }}>
              <span>SMTP Username</span>
              <input value={smtpUsername} onChange={(e) => setSmtpUsername(e.target.value)} style={{ padding: 9 }} />
            </label>
            <label style={{ display: "grid", gap: 4 }}>
              <span>SMTP Password {extCfg?.has_smtp_password ? `(${extCfg.smtp_password_masked})` : ""}</span>
              <input type="password" placeholder="Enter SMTP Password" value={smtpPassword} onChange={(e) => setSmtpPassword(e.target.value)} style={{ padding: 9 }} />
            </label>
            <label style={{ display: "grid", gap: 4 }}>
              <span>SMTP From Email</span>
              <input value={smtpFromEmail} onChange={(e) => setSmtpFromEmail(e.target.value)} style={{ padding: 9 }} />
            </label>

            <label style={{ display: "grid", gap: 4 }}>
              <span>Firebase (FCM) Project ID</span>
              <input value={fcmProjectId} onChange={(e) => setFcmProjectId(e.target.value)} style={{ padding: 9 }} />
            </label>
            <label style={{ display: "grid", gap: 4 }}>
              <span>FCM Server Key / Service Account {extCfg?.has_fcm_server_key ? `(${extCfg.fcm_server_key_masked})` : ""}</span>
              <input type="password" placeholder="Enter FCM Key" value={fcmServerKey} onChange={(e) => setFcmServerKey(e.target.value)} style={{ padding: 9 }} />
            </label>

            <label style={{ display: "grid", gap: 4 }}>
              <span>WebRTC STUN URL</span>
              <input value={stunUrl} onChange={(e) => setStunUrl(e.target.value)} style={{ padding: 9 }} />
            </label>
            <label style={{ display: "grid", gap: 4 }}>
              <span>WebRTC TURN URL</span>
              <input value={turnUrl} onChange={(e) => setTurnUrl(e.target.value)} style={{ padding: 9 }} />
            </label>
            <label style={{ display: "grid", gap: 4 }}>
              <span>Coturn TURN Secret {extCfg?.has_turn_secret ? `(${extCfg.turn_secret_masked})` : ""}</span>
              <input type="password" placeholder="Enter TURN Secret" value={turnSecret} onChange={(e) => setTurnSecret(e.target.value)} style={{ padding: 9 }} />
            </label>

            <label style={{ display: "grid", gap: 4 }}>
              <span>Malware Scan Provider</span>
              <input value={scanProvider} onChange={(e) => setScanProvider(e.target.value)} style={{ padding: 9 }} />
            </label>
            <label style={{ display: "grid", gap: 4 }}>
              <span>Malware Scan API Key {extCfg?.has_malware_scan_api_key ? `(${extCfg.malware_scan_api_key_masked})` : ""}</span>
              <input type="password" placeholder="Optional VirusTotal/ClamAV Key" value={scanApiKey} onChange={(e) => setScanApiKey(e.target.value)} style={{ padding: 9 }} />
            </label>

            <div style={{ gridColumn: "1 / -1" }}>
              <button type="submit" style={{ background: "#1d4ed8", color: "#fff", border: 0, padding: "10px 18px", borderRadius: 8, cursor: "pointer" }}>
                Save All API Keys
              </button>
            </div>
          </form>
        </div>
      )}

      {tab === "security" && security && (
        <div style={cardStyle}>
          <h3 style={{ marginTop: 0 }}>Admin Audit Logs ({security.audit_logs?.length || 0})</h3>
          <table style={{ width: "100%", borderCollapse: "collapse", marginBottom: 20 }}>
            <thead>
              <tr style={{ background: "#eff6ff", textAlign: "left" }}>
                <th style={{ padding: 8 }}>Admin</th><th style={{ padding: 8 }}>Action</th><th style={{ padding: 8 }}>Target</th><th style={{ padding: 8 }}>Reason</th>
              </tr>
            </thead>
            <tbody>
              {(security.audit_logs || []).map((log: any) => (
                <tr key={log.id} style={{ borderTop: "1px solid #e2e8f0" }}>
                  <td style={{ padding: 8 }}>{log.admin_email}</td>
                  <td style={{ padding: 8 }}>{log.action}</td>
                  <td style={{ padding: 8 }}>{log.target_type}</td>
                  <td style={{ padding: 8 }}>{log.reason}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
