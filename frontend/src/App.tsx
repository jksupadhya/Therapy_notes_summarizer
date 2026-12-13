import { Navigate, Route, Routes } from "react-router-dom";
import { useAuth } from "./auth";
import Layout from "./components/Layout";
import Login from "./pages/Login";
import Dashboard from "./pages/Dashboard";
import Transcript from "./pages/Transcript";
import Summary from "./pages/Summary";
import QnA from "./pages/QnA";
import LabReport from "./pages/LabReport";
import Appointments from "./pages/Appointments";
import MedicationTracker from "./pages/MedicationTracker";
import LiveVoiceChat from "./pages/LiveVoiceChat";
import DoctorMessages from "./pages/DoctorMessages";
import BillingTransactions from "./pages/BillingTransactions";

// Patient portal pages
import PatientHome from "./pages/patient/PatientHome";
import PatientAppointments from "./pages/patient/PatientAppointments";
import PatientCheckin from "./pages/patient/PatientCheckin";
import PatientGoals from "./pages/patient/PatientGoals";
import PatientMedications from "./pages/patient/PatientMedications";
import PatientChat from "./pages/patient/PatientChat";
import PatientBilling from "./pages/patient/PatientBilling";
import PatientProfile from "./pages/patient/PatientProfile";
import DoctorProfilePage from "./pages/DoctorProfile";

export default function App() {
  const { token, role } = useAuth();

  if (!token) {
    return (
      <Routes>
        <Route path="/login" element={<Login />} />
        <Route path="*" element={<Navigate to="/login" replace />} />
      </Routes>
    );
  }

  const isPatient = role === "patient";

  return (
    <Routes>
      <Route path="/login" element={<Navigate to={isPatient ? "/patient" : "/"} replace />} />
      <Route element={<Layout />}>
        {isPatient ? (
          <>
            <Route path="/" element={<Navigate to="/patient" replace />} />
            <Route path="/patient" element={<PatientHome />} />
            <Route path="/patient/messages" element={<PatientChat />} />
            <Route path="/patient/appointments" element={<PatientAppointments />} />
            <Route path="/patient/checkin" element={<PatientCheckin />} />
            <Route path="/patient/goals" element={<PatientGoals />} />
            <Route path="/patient/medications" element={<PatientMedications />} />
            <Route path="/patient/billing" element={<PatientBilling />} />
            <Route path="/patient/profile" element={<PatientProfile />} />
            <Route path="*" element={<Navigate to="/patient" replace />} />
          </>
        ) : (
          <>
            <Route path="/" element={<Dashboard />} />
            <Route path="/messages" element={<DoctorMessages />} />
            <Route path="/live-chat" element={<LiveVoiceChat />} />
            <Route path="/transcript" element={<Transcript />} />
            <Route path="/summary" element={<Summary />} />
            <Route path="/qna" element={<QnA />} />
            <Route path="/lab-report" element={<LabReport />} />
            <Route path="/appointments" element={<Appointments />} />
            <Route path="/medications" element={<MedicationTracker />} />
            <Route path="/billing" element={<BillingTransactions />} />
            <Route path="/profile" element={<DoctorProfilePage />} />
            <Route path="*" element={<Navigate to="/" replace />} />
          </>
        )}
      </Route>
    </Routes>
  );
}
