/** alerts.js - alert rule management */

const alertsTbody = document.getElementById("alerts-tbody");
const alertPersonSelect = document.getElementById("alert-person-select");
const alertLabelInput = document.getElementById("alert-label");
const alertCooldownInput = document.getElementById("alert-cooldown");

async function loadAlerts() {
  alertsTbody.innerHTML = `<tr><td colspan="5" style="text-align:center; color:var(--text-muted); padding:20px;">Loading...</td></tr>`;
  try {
    const [persons, rules] = await Promise.all([
      FaceAPI.getPersons(),
      FaceAPI.getAlertRules(),
    ]);

    alertPersonSelect.innerHTML = persons.length
      ? persons.map((p) => `<option value="${p.id}">${escapeHtml(p.name)}</option>`).join("")
      : `<option value="">No enrolled persons</option>`;

    document.getElementById("btn-create-alert").disabled = persons.length === 0;

    if (rules.length === 0) {
      alertsTbody.innerHTML = `
        <tr><td colspan="5">
          <div class="empty-state">
            <span class="empty-icon">!</span>
            <h3>No alert rules</h3>
            <p>Create a rule for a person you want to be notified about.</p>
          </div>
        </td></tr>`;
      return;
    }

    alertsTbody.innerHTML = rules
      .map(
        (rule) => `
      <tr>
        <td style="font-weight:600;">${escapeHtml(rule.label || "Alert")}</td>
        <td>${escapeHtml(rule.person_name)}</td>
        <td>${rule.cooldown_seconds}s</td>
        <td><span class="badge ${rule.enabled ? "badge-success" : "badge-warning"}">${rule.enabled ? "Enabled" : "Paused"}</span></td>
        <td class="table-actions">
          <button class="btn btn-primary btn-sm" onclick="armNextAlert(${rule.id})" ${rule.enabled ? "" : "disabled"}>
            Alert Next Detection
          </button>
          <button class="btn btn-secondary btn-sm" onclick="toggleAlertRule(${rule.id}, ${!rule.enabled})">
            ${rule.enabled ? "Pause" : "Enable"}
          </button>
          <button class="btn btn-danger btn-sm" onclick="deleteAlertRule(${rule.id})">Delete</button>
        </td>
      </tr>`
      )
      .join("");
  } catch (err) {
    showToast("Alert Load Failed", err.message, "error");
  }
}

window.loadAlerts = loadAlerts;

window.toggleAlertRule = async (id, enabled) => {
  try {
    await FaceAPI.toggleAlertRule(id, enabled);
    await loadAlerts();
  } catch (err) {
    showToast("Alert Update Failed", err.message, "error");
  }
};

window.armNextAlert = async (id) => {
  try {
    await FaceAPI.resetAlertCooldown(id);
    showToast("Alert Armed", "This rule can fire on the next matching detection.", "success");
  } catch (err) {
    showToast("Arm Failed", err.message, "error");
  }
};

window.deleteAlertRule = async (id) => {
  if (!confirm("Delete this alert rule?")) return;
  try {
    await FaceAPI.deleteAlertRule(id);
    showToast("Alert Deleted", "The rule has been removed.", "info");
    await loadAlerts();
  } catch (err) {
    showToast("Delete Failed", err.message, "error");
  }
};

document.getElementById("btn-refresh-alerts").addEventListener("click", loadAlerts);

document.getElementById("btn-create-alert").addEventListener("click", async () => {
  const personId = Number(alertPersonSelect.value);
  if (!personId) return;

  try {
    await FaceAPI.createAlertRule({
      person_id: personId,
      label: alertLabelInput.value.trim() || null,
      cooldown_seconds: Number(alertCooldownInput.value || 300),
      enabled: true,
    });
    alertLabelInput.value = "";
    showToast("Alert Created", "The rule is active.", "success");
    await loadAlerts();
  } catch (err) {
    showToast("Create Failed", err.message, "error");
  }
});

function escapeHtml(str) {
  return String(str ?? "").replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/'/g, "&#39;");
}
