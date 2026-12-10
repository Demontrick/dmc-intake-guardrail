const intakeForm = document.getElementById("intake-form");
const intakeResult = document.getElementById("intake-result");
const queueList = document.getElementById("queue-list");
const refreshBtn = document.getElementById("refresh-btn");

function safeParse(raw, fallback) {
  if (!raw) return fallback;
  if (typeof raw === "object") return raw;
  try {
    return JSON.parse(raw);
  } catch {
    return fallback;
  }
}

function escapeHtml(value) {
  return String(value ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;");
}

async function loadQueue() {
  queueList.innerHTML = "<p>Loading queue...</p>";
  const res = await fetch("/queue");
  const rows = await res.json();

  if (!Array.isArray(rows) || rows.length === 0) {
    queueList.innerHTML = "<p>No inquiries staged yet.</p>";
    return;
  }

  queueList.innerHTML = "";
  for (const row of rows) {
    const flags = safeParse(row.flags_json, []);
    const extracted = safeParse(row.extracted_json, {});
    const isBlocked = row.guardrail_status === "BLOCKED_SECURITY";
    const canReveal = !isBlocked && row.review_decision === "APPROVED" && Number(row.has_sealed_pii) === 1;

    const card = document.createElement("div");
    card.className = "queue-item";
    card.innerHTML = `
      <div class="meta">
        <strong>${escapeHtml(row.inquiry_id)}</strong>
        <span class="badge">${escapeHtml(row.guardrail_status)}</span>
        <span>Channel: ${escapeHtml(row.channel)}</span>
        <span>Review: <strong>${escapeHtml(row.review_decision)}</strong></span>
      </div>
      <div>${escapeHtml(row.scrubbed_text || "")}</div>
      <div class="meta">
        <span>Pax: ${escapeHtml(extracted.pax ?? "-")}</span>
        <span>Nights: ${escapeHtml(extracted.nights ?? "-")}</span>
        <span>Budget: ${escapeHtml(extracted.budget_eur ?? "-")}</span>
        <span>Regions: ${Array.isArray(extracted.regions) && extracted.regions.length ? escapeHtml(extracted.regions.join(", ")) : "-"}</span>
        <span>Flags: ${flags.length ? escapeHtml(flags.join(", ")) : "none"}</span>
      </div>
      <div class="actions">
        <button type="button" data-id="${escapeHtml(row.inquiry_id)}" data-decision="APPROVED" ${isBlocked ? "disabled" : ""}>Approve</button>
        <button type="button" class="secondary" data-id="${escapeHtml(row.inquiry_id)}" data-decision="NEEDS_CLIENT_REPLY">Needs Reply</button>
        <button type="button" class="secondary" data-id="${escapeHtml(row.inquiry_id)}" data-decision="REJECTED">Reject</button>
        ${canReveal ? `<button type="button" data-reveal-id="${escapeHtml(row.inquiry_id)}">Reveal Contact (Booker)</button>` : ""}
      </div>
      <div class="revealed-box" id="reveal-${escapeHtml(row.inquiry_id)}"></div>
    `;

    card.querySelectorAll("button[data-decision]").forEach((btn) => {
      btn.addEventListener("click", async () => {
        await submitReview(btn.dataset.id, btn.dataset.decision);
      });
    });

    const revealBtn = card.querySelector("button[data-reveal-id]");
    if (revealBtn) {
      revealBtn.addEventListener("click", async () => {
        await revealContact(revealBtn.dataset.revealId);
      });
    }

    queueList.appendChild(card);
  }
}

async function submitReview(inquiryId, decision) {
  const res = await fetch(`/queue/${encodeURIComponent(inquiryId)}/review`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      decision,
      note: `Updated via UI (${decision})`,
    }),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: "Review update failed" }));
    alert(err.detail || "Review update failed");
    return;
  }
  await loadQueue();
}

async function revealContact(inquiryId) {
  const bookerKey = window.prompt("Enter Booker Access Key (X-Booker-Key):");
  if (!bookerKey) return;

  const box = document.getElementById(`reveal-${inquiryId}`);
  const res = await fetch(`/queue/${encodeURIComponent(inquiryId)}/reveal`, {
    method: "POST",
    headers: { "X-Booker-Key": bookerKey.trim() },
  });
  const data = await res.json().catch(() => ({ detail: "Reveal failed" }));

  if (!res.ok) {
    box.textContent = `Access denied: ${data.detail || "Unauthorized"}`;
    return;
  }

  const entries = Object.entries(data.pii || {});
  box.textContent = entries.length
    ? `Unsealed for Booker: ${entries.map(([k, v]) => `${k} = ${v}`).join(" | ")}`
    : "No sealed tokens stored for this inquiry.";
}

intakeForm.addEventListener("submit", async (e) => {
  e.preventDefault();
  const payload = {
    inquiry_id: document.getElementById("inquiry-id").value.trim(),
    channel: document.getElementById("channel").value,
    raw_text: document.getElementById("raw-text").value.trim(),
  };

  intakeResult.textContent = "Processing...";
  const res = await fetch("/intake", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  const data = await res.json();
  intakeResult.textContent = JSON.stringify(data, null, 2);
  await loadQueue();
});

refreshBtn.addEventListener("click", loadQueue);
loadQueue();