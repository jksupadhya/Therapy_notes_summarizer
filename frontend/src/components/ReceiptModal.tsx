import { type Transaction } from "../api";

interface ReceiptModalProps {
  transaction: Transaction | null;
  onClose: () => void;
  onMarkPaid?: (txId: string) => void;
}

export default function ReceiptModal({ transaction, onClose, onMarkPaid }: ReceiptModalProps) {
  if (!transaction) return null;

  const isPaid = transaction.payment_status === "paid";

  function handlePrint() {
    window.print();
  }

  return (
    <div
      style={{
        position: "fixed",
        top: 0,
        left: 0,
        right: 0,
        bottom: 0,
        background: "rgba(15, 23, 42, 0.65)",
        backdropFilter: "blur(2px)",
        display: "flex",
        alignItems: "center",
        justifyContent: "center",
        zIndex: 2000,
        padding: "1rem",
        overflowY: "auto",
      }}
      onClick={onClose}
    >
      <style>{`
        @media print {
          body * {
            visibility: hidden;
          }
          #printable-receipt, #printable-receipt * {
            visibility: visible;
          }
          #printable-receipt {
            position: absolute;
            left: 0;
            top: 0;
            width: 100%;
            box-shadow: none !important;
            border: none !important;
            padding: 0 !important;
          }
          .no-print {
            display: none !important;
          }
        }
      `}</style>

      <div
        id="printable-receipt"
        style={{
          background: "#ffffff",
          color: "#0f172a",
          maxWidth: "680px",
          width: "100%",
          borderRadius: "12px",
          boxShadow: "0 25px 50px -12px rgba(0, 0, 0, 0.25)",
          padding: "2rem 2.25rem",
          position: "relative",
          border: "1px solid #cbd5e1",
          fontFamily: "system-ui, -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif",
        }}
        onClick={(e) => e.stopPropagation()}
      >
        {/* Top Control Bar (Hidden on print) */}
        <div
          className="no-print"
          style={{
            display: "flex",
            justifyContent: "space-between",
            alignItems: "center",
            borderBottom: "1px solid #e2e8f0",
            paddingBottom: "1rem",
            marginBottom: "1.5rem",
          }}
        >
          <span style={{ fontSize: "0.85rem", fontWeight: 700, color: "#64748b", textTransform: "uppercase", letterSpacing: "0.05em" }}>
            Official Medical Receipt
          </span>
          <div style={{ display: "flex", gap: "0.5rem" }}>
            {!isPaid && onMarkPaid && (
              <button
                type="button"
                className="btn btn-primary btn-sm"
                onClick={() => onMarkPaid(transaction.id)}
                style={{ background: "#16a34a", borderColor: "#16a34a", fontSize: "0.8rem" }}
              >
                ✓ Mark Paid
              </button>
            )}
            <button
              type="button"
              className="btn btn-secondary btn-sm"
              onClick={handlePrint}
              style={{ fontSize: "0.8rem", display: "flex", alignItems: "center", gap: "0.3rem" }}
            >
              🖨️ Print / Save PDF
            </button>
            <button
              type="button"
              className="btn btn-secondary btn-sm"
              onClick={onClose}
              style={{ fontSize: "0.8rem" }}
            >
              ✕ Close
            </button>
          </div>
        </div>

        {/* Clinic Letterhead */}
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", borderBottom: "2px solid #0284c7", paddingBottom: "1.25rem", marginBottom: "1.5rem" }}>
          <div>
            <div style={{ display: "flex", alignItems: "center", gap: "0.5rem", marginBottom: "0.25rem" }}>
              <span style={{ fontSize: "1.8rem" }}>🩺</span>
              <h2 style={{ margin: 0, fontSize: "1.35rem", color: "#0369a1", fontWeight: 800 }}>
                MindWell Therapy & Health
              </h2>
            </div>
            <div style={{ fontSize: "0.82rem", color: "#64748b", lineHeight: "1.4" }}>
              Psychiatry, Psychotherapy & Clinical Diagnostics<br />
              742 Evergreen Medical Pavilion, Suite 400 • Phone: (555) 839-2041<br />
              Clinical Practice License: <strong>#MD-PSY-2026-994</strong>
            </div>
          </div>

          <div style={{ textAlign: "right" }}>
            <div
              style={{
                display: "inline-block",
                padding: "0.35rem 0.85rem",
                borderRadius: "6px",
                fontWeight: 800,
                fontSize: "0.88rem",
                letterSpacing: "0.08em",
                textTransform: "uppercase",
                border: isPaid ? "2px solid #16a34a" : "2px solid #f59e0b",
                color: isPaid ? "#16a34a" : "#d97706",
                background: isPaid ? "#f0fdf4" : "#fffbeb",
                marginBottom: "0.5rem",
              }}
            >
              {isPaid ? "✓ PAID IN FULL" : "⏳ PAYMENT PENDING"}
            </div>
            <div style={{ fontSize: "0.85rem", fontWeight: 700, color: "#1e293b" }}>
              Invoice #: <code>{transaction.invoice_number}</code>
            </div>
            <div style={{ fontSize: "0.78rem", color: "#64748b" }}>
              Date: {new Date(transaction.created_at).toLocaleDateString([], { year: "numeric", month: "long", day: "numeric" })}
            </div>
          </div>
        </div>

        {/* Patient & Provider Details */}
        <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: "1.5rem", marginBottom: "1.5rem" }}>
          <div style={{ background: "#f8fafc", padding: "0.85rem 1rem", borderRadius: "8px", border: "1px solid #e2e8f0" }}>
            <span style={{ fontSize: "0.72rem", color: "#64748b", textTransform: "uppercase", fontWeight: 700 }}>
              Billed To (Patient)
            </span>
            <div style={{ fontSize: "1rem", fontWeight: 700, color: "#0f172a", marginTop: "0.2rem" }}>
              {transaction.patient_name}
            </div>
            <div style={{ fontSize: "0.82rem", color: "#475569", marginTop: "0.15rem" }}>
              Patient ID: <code>{transaction.patient_username}</code>
            </div>
            <div style={{ fontSize: "0.82rem", color: "#64748b" }}>
              {transaction.patient_email || "Direct Care Account"}
            </div>
          </div>

          <div style={{ background: "#f8fafc", padding: "0.85rem 1rem", borderRadius: "8px", border: "1px solid #e2e8f0" }}>
            <span style={{ fontSize: "0.72rem", color: "#64748b", textTransform: "uppercase", fontWeight: 700 }}>
              Attending Healthcare Provider
            </span>
            <div style={{ fontSize: "1rem", fontWeight: 700, color: "#0f172a", marginTop: "0.2rem" }}>
              {transaction.doctor_name || "Dr. Alex Admin"}
            </div>
            <div style={{ fontSize: "0.82rem", color: "#475569", marginTop: "0.15rem" }}>
              Clinical Psychology & Behavioral Medicine
            </div>
            <div style={{ fontSize: "0.82rem", color: "#64748b" }}>
              Department of Mental Health Services
            </div>
          </div>
        </div>

        {/* Itemized Services Table */}
        <table style={{ width: "100%", borderCollapse: "collapse", marginBottom: "1.5rem" }}>
          <thead>
            <tr style={{ background: "#0f172a", color: "#ffffff", textAlign: "left" }}>
              <th style={{ padding: "0.6rem 0.85rem", fontSize: "0.82rem", borderRadius: "6px 0 0 6px" }}>Description of Service</th>
              <th style={{ padding: "0.6rem 0.85rem", fontSize: "0.82rem", textAlign: "right" }}>Rate</th>
              <th style={{ padding: "0.6rem 0.85rem", fontSize: "0.82rem", textAlign: "right", borderRadius: "0 6px 6px 0" }}>Amount</th>
            </tr>
          </thead>
          <tbody>
            <tr style={{ borderBottom: "1px solid #e2e8f0" }}>
              <td style={{ padding: "0.85rem" }}>
                <div style={{ fontWeight: 700, fontSize: "0.92rem", color: "#0f172a" }}>
                  {transaction.service_description}
                </div>
                {transaction.notes && (
                  <div style={{ fontSize: "0.8rem", color: "#64748b", marginTop: "0.2rem" }}>
                    Notes: {transaction.notes}
                  </div>
                )}
              </td>
              <td style={{ padding: "0.85rem", textAlign: "right", fontSize: "0.92rem", color: "#475569" }}>
                ${transaction.amount.toFixed(2)}
              </td>
              <td style={{ padding: "0.85rem", textAlign: "right", fontSize: "0.95rem", fontWeight: 700, color: "#0f172a" }}>
                ${transaction.amount.toFixed(2)}
              </td>
            </tr>
          </tbody>
        </table>

        {/* Summary Totals & Payment Details */}
        <div style={{ display: "grid", gridTemplateColumns: "1.2fr 1fr", gap: "1.5rem", marginBottom: "1.5rem" }}>
          <div style={{ background: "#f8fafc", padding: "0.85rem 1rem", borderRadius: "8px", border: "1px solid #e2e8f0" }}>
            <span style={{ fontSize: "0.72rem", color: "#64748b", textTransform: "uppercase", fontWeight: 700 }}>
              Payment Information
            </span>
            <div style={{ fontSize: "0.85rem", marginTop: "0.4rem" }}>
              Method: <strong>{transaction.payment_method}</strong>
            </div>
            <div style={{ fontSize: "0.82rem", color: "#475569", marginTop: "0.2rem" }}>
              Ref / Auth Code: <code>{transaction.transaction_reference || "N/A"}</code>
            </div>
            {transaction.paid_at && (
              <div style={{ fontSize: "0.78rem", color: "#16a34a", fontWeight: 600, marginTop: "0.2rem" }}>
                Authorized On: {new Date(transaction.paid_at).toLocaleString()}
              </div>
            )}
          </div>

          <div style={{ display: "flex", flexDirection: "column", gap: "0.35rem", justifyContent: "center" }}>
            <div style={{ display: "flex", justifyContent: "space-between", fontSize: "0.88rem", color: "#475569" }}>
              <span>Subtotal:</span>
              <span>${transaction.amount.toFixed(2)}</span>
            </div>
            <div style={{ display: "flex", justifyContent: "space-between", fontSize: "0.82rem", color: "#64748b" }}>
              <span>Tax (Medical Exemption):</span>
              <span>$0.00</span>
            </div>
            <div
              style={{
                display: "flex",
                justifyContent: "space-between",
                fontSize: "1.15rem",
                fontWeight: 800,
                color: "#0369a1",
                borderTop: "2px solid #0f172a",
                paddingTop: "0.5rem",
                marginTop: "0.25rem",
              }}
            >
              <span>Total Paid:</span>
              <span>${transaction.amount.toFixed(2)} {transaction.currency}</span>
            </div>
          </div>
        </div>

        {/* Footer Disclaimer */}
        <div style={{ borderTop: "1px dashed #cbd5e1", paddingTop: "1rem", textAlign: "center" }}>
          <p style={{ margin: 0, fontSize: "0.75rem", color: "#94a3b8", lineHeight: "1.4" }}>
            Thank you for choosing MindWell Therapy & Health Services. This receipt serves as an official clinical billing document suitable for healthcare insurance claims and flexible spending (HSA/FSA) reimbursement.
          </p>
        </div>
      </div>
    </div>
  );
}
