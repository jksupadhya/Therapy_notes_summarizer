import { useState, useEffect } from "react";
import { api, type Transaction, type PatientSummary } from "../api";
import { useAuth } from "../auth";
import Header from "../components/Header";
import ReceiptModal from "../components/ReceiptModal";

const COMMON_SERVICES = [
  { desc: "CBT Psychotherapy Session (50 min)", amount: 150 },
  { desc: "Initial Comprehensive Psychiatric Assessment", amount: 200 },
  { desc: "Prescription & Medication Refill Consultation", amount: 45 },
  { desc: "Follow-up Mindfulness & Behavioral Session", amount: 120 },
  { desc: "Lab Report Clinical Review & Consultation", amount: 65 },
];

export default function BillingTransactions() {
  const { name: docName } = useAuth();
  const [transactions, setTransactions] = useState<Transaction[]>([]);
  const [patients, setPatients] = useState<PatientSummary[]>([]);
  const [loading, setLoading] = useState(true);
  const [filterPatient, setFilterPatient] = useState("all");
  const [filterStatus, setFilterStatus] = useState("all");
  const [searchQuery, setSearchQuery] = useState("");

  // Modal states
  const [showCreateModal, setShowCreateModal] = useState(false);
  const [selectedTxForReceipt, setSelectedTxForReceipt] = useState<Transaction | null>(null);

  // New Invoice Form state
  const [formPatient, setFormPatient] = useState("");
  const [formService, setFormService] = useState("CBT Psychotherapy Session (50 min)");
  const [formAmount, setFormAmount] = useState<number>(150);
  const [formPaymentStatus, setFormPaymentStatus] = useState<"paid" | "pending">("paid");
  const [formPaymentMethod, setFormPaymentMethod] = useState("Credit Card");
  const [formNotes, setFormNotes] = useState("");
  const [saving, setSaving] = useState(false);

  async function loadData() {
    try {
      setLoading(true);
      const [txRes, patRes] = await Promise.all([
        api.getTransactions(),
        api.getAdminPatients(),
      ]);
      setTransactions(txRes.transactions || []);
      setPatients(patRes.patients || []);
      if (patRes.patients?.length > 0 && !formPatient) {
        setFormPatient(patRes.patients[0].username);
      }
    } catch (err) {
      console.error("Failed to load billing data", err);
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    loadData();
  }, []);

  async function handleCreateInvoice(e: React.FormEvent) {
    e.preventDefault();
    if (!formPatient || !formService.trim() || formAmount <= 0) {
      alert("Please choose a patient and provide valid service and amount.");
      return;
    }

    const patientObj = patients.find((p) => p.username === formPatient);
    const patientName = patientObj?.name || formPatient;

    setSaving(true);
    try {
      const created = await api.createTransaction({
        patient_username: formPatient,
        patient_name: patientName,
        doctor_name: docName || "Dr. Alex Admin",
        service_description: formService.trim(),
        amount: Number(formAmount),
        currency: "USD",
        payment_status: formPaymentStatus,
        payment_method: formPaymentMethod,
        notes: formNotes.trim(),
      });

      setTransactions((prev) => [created, ...prev]);
      setShowCreateModal(false);
      setFormNotes("");
      setSelectedTxForReceipt(created);
    } catch (err) {
      alert("Failed to create invoice: " + (err instanceof Error ? err.message : String(err)));
    } finally {
      setSaving(false);
    }
  }

  async function handleMarkPaid(txId: string) {
    try {
      const updated = await api.updateTransaction(txId, {
        payment_status: "paid",
        payment_method: "Credit Card (Settled)",
      });
      setTransactions((prev) => prev.map((t) => (t.id === txId ? updated : t)));
      if (selectedTxForReceipt?.id === txId) {
        setSelectedTxForReceipt(updated);
      }
    } catch (err) {
      alert("Failed to mark paid: " + (err instanceof Error ? err.message : String(err)));
    }
  }

  async function handleDeleteTransaction(txId: string) {
    if (!confirm("Are you sure you want to void / delete this billing transaction?")) return;
    try {
      await api.deleteTransaction(txId);
      setTransactions((prev) => prev.filter((t) => t.id !== txId));
      if (selectedTxForReceipt?.id === txId) {
        setSelectedTxForReceipt(null);
      }
    } catch (err) {
      alert("Failed to delete transaction: " + (err instanceof Error ? err.message : String(err)));
    }
  }

  // Summary Metrics
  const totalBilled = transactions.reduce((sum, t) => sum + t.amount, 0);
  const totalCollected = transactions
    .filter((t) => t.payment_status === "paid")
    .reduce((sum, t) => sum + t.amount, 0);
  const totalPending = transactions
    .filter((t) => t.payment_status === "pending")
    .reduce((sum, t) => sum + t.amount, 0);

  // Filtered transactions
  const filtered = transactions.filter((t) => {
    const matchPatient = filterPatient === "all" || t.patient_username === filterPatient;
    const matchStatus = filterStatus === "all" || t.payment_status === filterStatus;
    const q = searchQuery.toLowerCase();
    const matchQuery =
      !q ||
      t.invoice_number.toLowerCase().includes(q) ||
      t.patient_name.toLowerCase().includes(q) ||
      t.service_description.toLowerCase().includes(q) ||
      t.payment_method.toLowerCase().includes(q);
    return matchPatient && matchStatus && matchQuery;
  });

  return (
    <>
      <Header
        title="Billing, Invoices & Receipts"
        subtitle="Clinical financial management: issue patient bills, log transactions, track collections, and print official receipts."
      />

      {/* Top Financial Metrics */}
      <div className="grid grid-4" style={{ gridTemplateColumns: "repeat(auto-fit, minmax(200px, 1fr))" }}>
        <div className="metric">
          <div className="label">Total Billed</div>
          <div className="value">${totalBilled.toFixed(2)}</div>
        </div>
        <div className="metric">
          <div className="label">Collected (Paid)</div>
          <div className="value" style={{ color: "#16a34a" }}>${totalCollected.toFixed(2)}</div>
        </div>
        <div className="metric">
          <div className="label">Outstanding (Pending)</div>
          <div className="value" style={{ color: "#d97706" }}>${totalPending.toFixed(2)}</div>
        </div>
        <div className="metric">
          <div className="label">Total Invoices</div>
          <div className="value">{transactions.length}</div>
        </div>
      </div>

      {/* Action and Filter Bar */}
      <div
        className="card"
        style={{
          marginTop: "1.5rem",
          padding: "1rem 1.25rem",
          display: "flex",
          justifyContent: "space-between",
          alignItems: "center",
          flexWrap: "wrap",
          gap: "1rem",
        }}
      >
        <div style={{ display: "flex", gap: "0.75rem", flexWrap: "wrap", alignItems: "center" }}>
          <button
            className="btn btn-primary"
            onClick={() => setShowCreateModal(true)}
            style={{ display: "flex", alignItems: "center", gap: "0.4rem" }}
          >
            ➕ Issue New Invoice / Charge
          </button>

          <input
            type="text"
            placeholder="🔍 Search invoice, patient, service..."
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            style={{ width: "240px", padding: "0.45rem 0.65rem", fontSize: "0.85rem" }}
          />
        </div>

        <div style={{ display: "flex", gap: "0.75rem", alignItems: "center", flexWrap: "wrap" }}>
          <div>
            <span style={{ fontSize: "0.82rem", color: "var(--muted)", marginRight: "0.3rem" }}>Patient:</span>
            <select
              value={filterPatient}
              onChange={(e) => setFilterPatient(e.target.value)}
              style={{ padding: "0.4rem 0.6rem", fontSize: "0.85rem" }}
            >
              <option value="all">All Patients</option>
              {patients.map((p) => (
                <option key={p.username} value={p.username}>
                  {p.name} ({p.username})
                </option>
              ))}
            </select>
          </div>

          <div>
            <span style={{ fontSize: "0.82rem", color: "var(--muted)", marginRight: "0.3rem" }}>Status:</span>
            <select
              value={filterStatus}
              onChange={(e) => setFilterStatus(e.target.value)}
              style={{ padding: "0.4rem 0.6rem", fontSize: "0.85rem" }}
            >
              <option value="all">All Statuses</option>
              <option value="paid">✓ Paid in Full</option>
              <option value="pending">⏳ Pending Payment</option>
            </select>
          </div>
        </div>
      </div>

      {/* Transactions & Invoices Table */}
      <div className="card" style={{ marginTop: "1rem", padding: 0, overflow: "hidden" }}>
        {loading ? (
          <div style={{ padding: "2.5rem", textAlign: "center", color: "var(--muted)" }}>
            Loading billing records...
          </div>
        ) : filtered.length === 0 ? (
          <div style={{ padding: "3rem", textAlign: "center", color: "var(--muted)" }}>
            <div style={{ fontSize: "2.5rem", marginBottom: "0.5rem" }}>🧾</div>
            <h4>No transactions match your search or filter</h4>
            <p style={{ maxWidth: 400, margin: "0.3rem auto 1rem", fontSize: "0.85rem" }}>
              Click <strong>"Issue New Invoice / Charge"</strong> to generate a bill and official receipt for a patient.
            </p>
            <button className="btn btn-primary btn-sm" onClick={() => setShowCreateModal(true)}>
              ➕ Issue Invoice Now
            </button>
          </div>
        ) : (
          <div style={{ overflowX: "auto" }}>
            <table style={{ width: "100%", borderCollapse: "collapse", textAlign: "left" }}>
              <thead>
                <tr style={{ background: "#f8fafc", borderBottom: "2px solid var(--border)" }}>
                  <th style={{ padding: "0.75rem 1rem", fontSize: "0.85rem" }}>Invoice #</th>
                  <th style={{ padding: "0.75rem 1rem", fontSize: "0.85rem" }}>Patient</th>
                  <th style={{ padding: "0.75rem 1rem", fontSize: "0.85rem" }}>Service Description</th>
                  <th style={{ padding: "0.75rem 1rem", fontSize: "0.85rem" }}>Date</th>
                  <th style={{ padding: "0.75rem 1rem", fontSize: "0.85rem" }}>Amount</th>
                  <th style={{ padding: "0.75rem 1rem", fontSize: "0.85rem" }}>Payment Status</th>
                  <th style={{ padding: "0.75rem 1rem", fontSize: "0.85rem" }}>Method</th>
                  <th style={{ padding: "0.75rem 1rem", fontSize: "0.85rem", textAlign: "right" }}>Actions</th>
                </tr>
              </thead>
              <tbody>
                {filtered.map((t) => {
                  const isPaid = t.payment_status === "paid";
                  return (
                    <tr key={t.id} style={{ borderBottom: "1px solid var(--border)" }}>
                      <td style={{ padding: "0.85rem 1rem", fontWeight: 700, fontSize: "0.88rem" }}>
                        <code>{t.invoice_number}</code>
                      </td>
                      <td style={{ padding: "0.85rem 1rem" }}>
                        <div style={{ fontWeight: 600, color: "var(--text)" }}>{t.patient_name}</div>
                        <div style={{ fontSize: "0.78rem", color: "var(--muted)" }}>@{t.patient_username}</div>
                      </td>
                      <td style={{ padding: "0.85rem 1rem" }}>
                        <div style={{ fontSize: "0.9rem", color: "var(--text)" }}>{t.service_description}</div>
                        {t.notes && <div style={{ fontSize: "0.76rem", color: "var(--muted)", marginTop: "0.15rem" }}>{t.notes}</div>}
                      </td>
                      <td style={{ padding: "0.85rem 1rem", fontSize: "0.82rem", color: "var(--muted)", whiteSpace: "nowrap" }}>
                        {new Date(t.created_at).toLocaleDateString()}
                      </td>
                      <td style={{ padding: "0.85rem 1rem", fontWeight: 800, fontSize: "0.95rem", color: "var(--text)" }}>
                        ${t.amount.toFixed(2)}
                      </td>
                      <td style={{ padding: "0.85rem 1rem" }}>
                        <span
                          style={{
                            display: "inline-block",
                            padding: "0.2rem 0.55rem",
                            borderRadius: "999px",
                            fontSize: "0.75rem",
                            fontWeight: 700,
                            background: isPaid ? "#dcfce7" : "#fef3c7",
                            color: isPaid ? "#15803d" : "#b45309",
                            border: `1px solid ${isPaid ? "#86efac" : "#fde68a"}`,
                          }}
                        >
                          {isPaid ? "✓ Paid" : "⏳ Pending"}
                        </span>
                      </td>
                      <td style={{ padding: "0.85rem 1rem", fontSize: "0.82rem", color: "#475569" }}>
                        {t.payment_method}
                      </td>
                      <td style={{ padding: "0.85rem 1rem", textAlign: "right" }}>
                        <div style={{ display: "flex", gap: "0.4rem", justifyContent: "flex-end", flexWrap: "wrap" }}>
                          <button
                            className="btn btn-secondary btn-sm"
                            onClick={() => setSelectedTxForReceipt(t)}
                            title="View and print official medical receipt"
                            style={{ fontSize: "0.78rem", padding: "0.25rem 0.6rem" }}
                          >
                            🧾 Receipt
                          </button>
                          {!isPaid && (
                            <button
                              className="btn btn-primary btn-sm"
                              onClick={() => handleMarkPaid(t.id)}
                              title="Mark as paid in full"
                              style={{ fontSize: "0.78rem", padding: "0.25rem 0.6rem", background: "#16a34a", borderColor: "#16a34a" }}
                            >
                              ✓ Paid
                            </button>
                          )}
                          <button
                            className="btn btn-danger btn-sm"
                            onClick={() => handleDeleteTransaction(t.id)}
                            title="Void this transaction"
                            style={{ fontSize: "0.78rem", padding: "0.25rem 0.5rem" }}
                          >
                            🗑️
                          </button>
                        </div>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {/* ── CREATE INVOICE MODAL ── */}
      {showCreateModal && (
        <div
          style={{
            position: "fixed",
            top: 0,
            left: 0,
            right: 0,
            bottom: 0,
            background: "rgba(15, 23, 42, 0.6)",
            display: "flex",
            alignItems: "center",
            justifyContent: "center",
            zIndex: 1000,
            padding: "1rem",
          }}
          onClick={() => setShowCreateModal(false)}
        >
          <div
            className="card"
            style={{
              maxWidth: "560px",
              width: "100%",
              maxHeight: "90vh",
              overflowY: "auto",
              borderTop: "5px solid var(--primary, #0284c7)",
            }}
            onClick={(e) => e.stopPropagation()}
          >
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: "1rem", borderBottom: "1px solid var(--border)", paddingBottom: "0.5rem" }}>
              <h3 style={{ margin: 0, fontSize: "1.15rem" }}>🧾 Generate Patient Invoice & Receipt</h3>
              <button className="btn btn-secondary btn-sm" onClick={() => setShowCreateModal(false)}>
                ✕ Close
              </button>
            </div>

            <form onSubmit={handleCreateInvoice}>
              <div style={{ marginBottom: "0.85rem" }}>
                <label style={{ display: "block", fontSize: "0.82rem", fontWeight: 700, marginBottom: "0.25rem" }}>
                  Select Patient:
                </label>
                <select
                  value={formPatient}
                  onChange={(e) => setFormPatient(e.target.value)}
                  style={{ width: "100%", padding: "0.5rem", fontSize: "0.9rem" }}
                  required
                >
                  {patients.map((p) => (
                    <option key={p.username} value={p.username}>
                      {p.name} ({p.username})
                    </option>
                  ))}
                </select>
              </div>

              {/* Service description */}
              <div style={{ marginBottom: "0.85rem" }}>
                <label style={{ display: "block", fontSize: "0.82rem", fontWeight: 700, marginBottom: "0.25rem" }}>
                  Service / Procedure Description:
                </label>
                <input
                  type="text"
                  value={formService}
                  onChange={(e) => setFormService(e.target.value)}
                  placeholder="e.g. CBT Psychotherapy Session (50 min)"
                  style={{ width: "100%", padding: "0.5rem", fontSize: "0.9rem" }}
                  required
                />
                {/* Quick Service Presets */}
                <div style={{ display: "flex", flexWrap: "wrap", gap: "0.3rem", marginTop: "0.4rem" }}>
                  {COMMON_SERVICES.map((s, idx) => (
                    <button
                      key={idx}
                      type="button"
                      onClick={() => {
                        setFormService(s.desc);
                        setFormAmount(s.amount);
                      }}
                      style={{
                        background: "#f1f5f9",
                        border: "1px solid #cbd5e1",
                        borderRadius: "999px",
                        padding: "0.15rem 0.5rem",
                        fontSize: "0.72rem",
                        color: "#334155",
                        cursor: "pointer",
                      }}
                    >
                      + {s.desc} (${s.amount})
                    </button>
                  ))}
                </div>
              </div>

              {/* Amount & Currency */}
              <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: "1rem", marginBottom: "0.85rem" }}>
                <div>
                  <label style={{ display: "block", fontSize: "0.82rem", fontWeight: 700, marginBottom: "0.25rem" }}>
                    Amount ($ USD):
                  </label>
                  <input
                    type="number"
                    step="0.01"
                    min="1"
                    value={formAmount}
                    onChange={(e) => setFormAmount(parseFloat(e.target.value) || 0)}
                    style={{ width: "100%", padding: "0.5rem", fontSize: "0.9rem" }}
                    required
                  />
                </div>

                <div>
                  <label style={{ display: "block", fontSize: "0.82rem", fontWeight: 700, marginBottom: "0.25rem" }}>
                    Payment Status:
                  </label>
                  <select
                    value={formPaymentStatus}
                    onChange={(e) => setFormPaymentStatus(e.target.value as "paid" | "pending")}
                    style={{ width: "100%", padding: "0.5rem", fontSize: "0.9rem" }}
                  >
                    <option value="paid">✓ Paid in Full</option>
                    <option value="pending">⏳ Pending Payment</option>
                  </select>
                </div>
              </div>

              {/* Payment Method */}
              <div style={{ marginBottom: "0.85rem" }}>
                <label style={{ display: "block", fontSize: "0.82rem", fontWeight: 700, marginBottom: "0.25rem" }}>
                  Payment Method:
                </label>
                <select
                  value={formPaymentMethod}
                  onChange={(e) => setFormPaymentMethod(e.target.value)}
                  style={{ width: "100%", padding: "0.5rem", fontSize: "0.9rem" }}
                >
                  <option value="Credit Card">Credit Card (Visa / Mastercard)</option>
                  <option value="Insurance Co-pay">Insurance Co-pay</option>
                  <option value="UPI / Online">UPI / Instant Online</option>
                  <option value="Debit Card">Debit Card</option>
                  <option value="Cash">Cash at Clinic</option>
                  <option value="Net Banking">Net Banking / Wire</option>
                </select>
              </div>

              {/* Notes */}
              <div style={{ marginBottom: "1.25rem" }}>
                <label style={{ display: "block", fontSize: "0.82rem", fontWeight: 700, marginBottom: "0.25rem" }}>
                  Clinical Billing Notes / Reference:
                </label>
                <textarea
                  rows={2}
                  value={formNotes}
                  onChange={(e) => setFormNotes(e.target.value)}
                  placeholder="e.g. Standard bi-weekly session. Covered under policy #9924."
                  style={{ width: "100%", padding: "0.5rem", fontSize: "0.88rem" }}
                />
              </div>

              <div style={{ display: "flex", justifyContent: "flex-end", gap: "0.75rem" }}>
                <button
                  type="button"
                  className="btn btn-secondary"
                  onClick={() => setShowCreateModal(false)}
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  className="btn btn-primary"
                  disabled={saving}
                >
                  {saving ? "Generating..." : "🧾 Generate Invoice & Receipt"}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* Official Printable Receipt Modal */}
      <ReceiptModal
        transaction={selectedTxForReceipt}
        onClose={() => setSelectedTxForReceipt(null)}
        onMarkPaid={handleMarkPaid}
      />
    </>
  );
}
