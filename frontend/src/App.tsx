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

export default function App() {
  const { token } = useAuth();

  if (!token) {
    return (
      <Routes>
        <Route path="/login" element={<Login />} />
        <Route path="*" element={<Navigate to="/login" replace />} />
      </Routes>
    );
  }

  return (
    <Routes>
      <Route path="/login" element={<Navigate to="/" replace />} />
      <Route element={<Layout />}>
        <Route path="/" element={<Dashboard />} />
        <Route path="/transcript" element={<Transcript />} />
        <Route path="/summary" element={<Summary />} />
        <Route path="/qna" element={<QnA />} />
        <Route path="/lab-report" element={<LabReport />} />
        <Route path="/appointments" element={<Appointments />} />
        <Route path="/medications" element={<MedicationTracker />} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Route>
    </Routes>
  );
}
