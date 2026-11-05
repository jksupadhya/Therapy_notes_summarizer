import { useState, useEffect } from "react";
import { api, type Transaction } from "../../api";
import { useAuth } from "../../auth";
import Header from "../../components/Header";
import ReceiptModal from "../../components/ReceiptModal";

export default function PatientBilling() {
  const { username } = useAuth();
  const [transactions, setTransactions] = useState<Transaction[]>([]);
  const [loading, setLoading] = useState(true);
  const [selectedTxForReceipt, setSelectedTxForReceipt] = useState<Transaction | null>(null);

  // Pay Modal State
  const [payingTx, setPayingTx] = useState<Transaction | null>(null);
  const [payMethod, setPayMethod] = useState("Credit Card");
  const [processingPay, setProcessingPay] = useState(false);

  async function loadData() {
    try {
      setLoading(true);
      const res = await api.getTransactions(username);
      setTransactions(res.transactions || []);
    } catch (e) {
      console.error("Failed to load patient transactions", e);
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    loadData();
  }, [username]);

  async function handlePayInvoice(e: React.FormEvent) {
    e.preventDefault();
    if (!payingTx) return;

    setProcessingPay(true);
    try {
      const updated = await api.updateTransaction(payingTx.id, {
        payment_status: "paid",
        payment_method: payMethod,
      });

      setTransactions((prev) => prev.map((t) => (t.id === payingTx.id ? updated : t)));
      setPayingTx(null);
      setSelectedTxForReceipt(updated);
    } catch (err) {
      alert("Payment processing failed: " + (err instanceof Error ? err.message : String(err)));
    } finally {
      setProcessingPay(false);
    }
  }

  // Summary figures
  const totalPaid = transactions
    .filter((t) => t.payment_status === "paid")
    .reduce((sum, t) => sum + t.amount, 0);
  const totalPending = transactions
    .filter((t) => t.payment_status === "pending")
    .reduce((sum, t) => sum + t.amount, 0);

  return (
    <>
      <Header
        title="My Billing, Statements & Receipts"
        subtitle="Review your consultation statements, settle copays, and print official receipts for insurance reimbursement."
      />

      {/* Financial Overview Cards */}
      <div className="grid grid-3">
        <div className="metric">
          <div className="label">Total Settled (Paid)</div>
          <div className="value" style={{ color: "#16a34a" }}>${totalPaid.toFixed(2)}</div>
        </div>
        <div className="metric">
          <div className="label">Pending Balance</div>
          <div className="value" style={{ color: totalPending > 0 ? "#d97706" : "var(--text)" }}>
            ${totalPending.toFixed(2)}
          </div>
        </div>
        <div className="metric">
          <div className="label">Total Statements</div>
          <div className="value">{transactions.length}</div>
        </div>
      </div>

      {totalPending > 0 && (
        <div
          className="alert"
          style={{
            marginTop: "1.25rem",
            background: "#fffbeb",
            border: "1px solid #fde68a",
            color: "#92400e",
            display: "flex",
            justifyContent: "space-between",
            alignItems: "center",
            padding: "0.85rem 1.25rem",
          }}
        >
          <div>
            <strong>Notice:</strong> You have an outstanding balance of{" "}
            <strong>${totalPending.toFixed(2)}</strong> for your recent therapy sessions.
          </div>
        </div>
      )}

      {/* Statements List */}
      <div className="card" style={{ marginTop: "1.5rem", padding: 0, overflow: "hidden" }}>
        <div style={{ padding: "1rem 1.25rem", borderBottom: "1px solid var(--border)", display: "flex", justifyContent: "space-between", alignItems: "center" }}>
          <h3 style={{ margin: 0, fontSize: "1.05rem" }}>Billing History & Invoices</h3>
          <span className="badge" style={{ background: "#e0f2fe", color: "#0369a1" }}>
            {transactions.length} Records
          </span>
        </div>

        {loading ? (
          <div style={{ padding: "2.5rem", textAlign: "center", color: "var(--muted)" }}>
            Loading your statements...
          </div>
        ) : transactions.length === 0 ? (
          <div style={{ padding: "3rem", textAlign: "center", color: "var(--muted)" }}>
            <div style={{ fontSize: "2.5rem", marginBottom: "0.5rem" }}>🧾</div>
            <h4>No billing statements on file</h4>
            <p style={{ maxWidth: 360, margin: "0.3rem auto 0", fontSize: "0.85rem" }}>
              Statements will appear here after consultations, sessions, or medication reviews.
            </p>
          </div>
        ) : (
          <div style={{ overflowX: "auto" }}>
            <table style={{ width: "100%", borderCollapse: "collapse", textAlign: "left" }}>
              <thead>
                <tr style={{ background: "#f8fafc", borderBottom: "2px solid var(--border)" }}>
                  <th style={{ padding: "0.75rem 1rem", fontSize: "0.85rem" }}>Invoice #</th>
                  <th style={{ padding: "0.75rem 1rem", fontSize: "0.85rem" }}>Service & Provider</th>
                  <th style={{ padding: "0.75rem 1rem", fontSize: "0.85rem" }}>Date</th>
                  <th style={{ padding: "0.75rem 1rem", fontSize: "0.85rem" }}>Amount</th>
                  <th style={{ padding: "0.75rem 1rem", fontSize: "0.85rem" }}>Status</th>
                  <th style={{ padding: "0.75rem 1rem", fontSize: "0.85rem", textAlign: "right" }}>Receipt</th>
                </tr>
              </thead>
              <tbody>
                {transactions.map((t) => {
                  const isPaid = t.payment_status === "paid";
                  return (
                    <tr key={t.id} style={{ borderBottom: "1px solid var(--border)" }}>
                      <td style={{ padding: "0.85rem 1rem", fontWeight: 700 }}>
                        <code>{t.invoice_number}</code>
                      </td>
                      <td style={{ padding: "0.85rem 1rem" }}>
                        <div style={{ fontWeight: 600, color: "var(--text)" }}>{t.service_description}</div>
                        <div style={{ fontSize: "0.78rem", color: "var(--muted)" }}>Provider: {t.doctor_name}</div>
                      </td>
                      <td style={{ padding: "0.85rem 1rem", fontSize: "0.82rem", color: "var(--muted)" }}>
                        {new Date(t.created_at).toLocaleDateString()}
                      </td>
                      <td style={{ padding: "0.85rem 1rem", fontWeight: 800, fontSize: "0.95rem" }}>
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
                      <td style={{ padding: "0.85rem 1rem", textAlign: "right" }}>
                        <div style={{ display: "flex", gap: "0.5rem", justifyContent: "flex-end" }}>
                          {!isPaid ? (
                            <button
                              className="btn btn-primary btn-sm"
                              onClick={() => setPayingTx(t)}
                              style={{ fontSize: "0.78rem", padding: "0.25rem 0.7rem", background: "#16a34a", borderColor: "#16a34a" }}
                            >
                              💳 Pay Now
                            </button>
                          ) : (
                            <button
                              className="btn btn-secondary btn-sm"
                              onClick={() => setSelectedTxForReceipt(t)}
                              title="Download official receipt"
                              style={{ fontSize: "0.78rem", padding: "0.25rem 0.7rem" }}
                            >
                              🧾 View Receipt
                            </button>
                          )}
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

      {/* Pay Modal */}
      {payingTx && (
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
          onClick={() => setPayingTx(null)}
        >
          <div
            className="card"
            style={{ maxWidth: "480px", width: "100%", borderTop: "4px solid #16a34a" }}
            onClick={(e) => e.stopPropagation()}
          >
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: "1rem" }}>
              <h3 style={{ margin: 0, fontSize: "1.1rem" }}>💳 Settle Consultation Payment</h3>
              <button className="btn btn-secondary btn-sm" onClick={() => setPayingTx(null)}>✕</button>
            </div>

            <div style={{ background: "#f8fafc", padding: "1rem", borderRadius: "8px", border: "1px solid #e2e8f0", marginBottom: "1rem" }}>
              <div style={{ fontSize: "0.85rem", color: "var(--muted)" }}>Statement: <code>{payingTx.invoice_number}</code></div>
              <div style={{ fontWeight: 700, fontSize: "1rem", marginTop: "0.2rem" }}>{payingTx.service_description}</div>
              <div style={{ fontSize: "1.3rem", fontWeight: 800, color: "#16a34a", marginTop: "0.4rem" }}>
                Total Due: ${payingTx.amount.toFixed(2)} USD
              </div>
            </div>

            <form onSubmit={handlePayInvoice}>
              <div style={{ marginBottom: "1rem" }}>
                <label style={{ display: "block", fontSize: "0.82rem", fontWeight: 700, marginBottom: "0.3rem" }}>
                  Select Payment Method:
                </label>
                <select
                  value={payMethod}
                  onChange={(e) => setPayMethod(e.target.value)}
                  style={{ width: "100%", padding: "0.5rem", fontSize: "0.9rem" }}
                >
                  <option value="Credit Card">Credit Card (Visa / Mastercard / Amex)</option>
                  <option value="Debit Card">Debit Card</option>
                  <option value="Insurance Co-pay">Insurance Health Co-pay</option>
                  <option value="UPI / Online">UPI / Instant Digital Payment</option>
                  <option value="Net Banking">Net Banking</option>
                </select>
              </div>

              <div style={{ display: "flex", justifyContent: "flex-end", gap: "0.75rem" }}>
                <button type="button" className="btn btn-secondary" onClick={() => setPayingTx(null)}>
                  Cancel
                </button>
                <button type="submit" className="btn btn-primary" disabled={processingPay} style={{ background: "#16a34a", borderColor: "#16a34a" }}>
                  {processingPay ? "Processing..." : `✓ Pay $${payingTx.amount.toFixed(2)} & Get Receipt`}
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
      />
    </>
  );
}
